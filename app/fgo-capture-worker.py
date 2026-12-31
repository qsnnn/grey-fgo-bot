import base64
import argparse
from html import escape
import json
import os
from pathlib import Path
import re
import sys
import time
from astrbot_plugin_food_fgo.platform_paths import resources_root, exporter_source, font_path, launch_browser

from fgo_local_exporter.desktop_reports import DesktopReportBuilder, engine_source
from fgo_local_exporter.game_profile import load_profile
from fgo_local_exporter.sessions import LocalStore
from fgo_local_exporter.settings import LocalConfig


def emit(kind, data=''):
    if isinstance(data, bytes):
        data = base64.b64encode(data).decode('ascii')
    print(json.dumps({'kind': kind, 'data': data}), flush=True)


def capture_report(page):
    """Return one JPEG even when the report is taller than a browser tile."""
    page.evaluate("""async () => {
        await document.fonts.ready;
        await Promise.all([...document.images].map(img=>img.decode().catch(()=>{})));
    }""")
    width, height = page.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]")
    if height <= 15000:
        return page.screenshot(full_page=True, type='jpeg', quality=87)

    from io import BytesIO
    from PIL import Image
    # Use shared rounded boundaries so adjacent strips meet exactly after scaling.
    scale = min(1, 30000 / height)
    target = (round(width*scale), round(height*scale))
    with Image.new('RGB', target, 'white') as report:
        for top in range(0, height, 4096):
            bottom = min(height, top+4096)
            clip = {'x':0, 'y':top, 'width':width, 'height':bottom-top}
            raw = page.screenshot(full_page=True, clip=clip, type='png')
            y = round(top*scale)
            size = (target[0],round(bottom*scale)-y)
            with Image.open(BytesIO(raw)) as strip:
                if strip.size == size:
                    report.paste(strip,(0,y))
                else:
                    report.paste(strip.resize(size,Image.Resampling.LANCZOS),(0,y))
        for quality in (89, 82, 74):
            output = BytesIO()
            report.save(output, format='JPEG', quality=quality)
            if output.tell() <= 8*1024*1024:
                break
        return output.getvalue()


def wait_state(session, key, ready, failed, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = session.state()
        if state[key] in ready:
            return state
        if state[key] in failed:
            raise RuntimeError('session failed')
        time.sleep(0.4)
    raise TimeoutError('session expired')


CARD_STYLE = """<style>
.qs-team{margin:24px 0 34px;color:#204661}
.qs-title{display:flex;align-items:center;gap:16px;font-size:27px;font-weight:800;margin-bottom:12px}
.qs-title small{font-size:17px;color:#407893;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:65%}
.qs-grid{display:grid;gap:3px;background:linear-gradient(155deg,#e6f6fe,#fff 44%,#cfeafa);border:2px solid #b4a480;border-radius:18px;padding:10px 9px 14px;box-shadow:0 4px 10px #12365625}
.qs-slot{min-width:0;text-align:center;font-weight:700;line-height:1.22}
.qs-slot img.qs-class{width:44px;height:44px;object-fit:contain;margin:0 auto 5px;display:block}
.qs-card{border-radius:12px 12px 5px 5px;overflow:hidden;border:3px solid #e2be63;background:#172438;color:white}
.qs-card.qs-crown{border-color:#56d9fb;box-shadow:0 0 0 1px #2c7eb6}
.qs-face{position:relative;aspect-ratio:1/1.83}
.qs-card img{display:block;width:100%;height:100%;object-fit:cover;object-position:top}
.qs-lv,.qs-np{position:absolute;top:4px;padding:3px 5px;border-radius:5px;font-size:15px}
.qs-lv{left:3px;background:#0a1a30ce}.qs-np{right:3px;color:#30200a;background:#ffdf87}
.qs-sk{position:absolute;bottom:0;width:100%;background:linear-gradient(transparent,#081528ee 34%);font:700 18px/1.35 Arial;padding:20px 0 5px}
.qs-sk div{display:grid;grid-template-columns:repeat(5,1fr);font-size:15px;color:#acf0ff}
.qs-grid.qs-wide .qs-sk{font-size:15px}
.qs-grid.qs-wide .qs-sk div,.qs-grid.qs-wide .qs-stat{font-size:13px}
.qs-grid.qs-wide .qs-lv,.qs-grid.qs-wide .qs-np{font-size:13px;padding:3px}
.qs-equip{position:relative;aspect-ratio:150/68;border-top:1px solid #ffe6a6;font-size:15px;display:grid;place-items:center;overflow:hidden}
.qs-equip img{position:absolute;inset:0}.qs-mlb{position:absolute;right:2px;bottom:1px;color:#ffe85c;text-shadow:0 1px 3px black;font-size:19px}
.qs-stat{padding:4px 6px;background:linear-gradient(120deg,#ffd879,#fff1be);color:#432a10;font:700 16px/1.2 Arial}
.qs-crown .qs-stat{background:linear-gradient(120deg,#62dafa,#d5faff);color:#123559}
.qs-stat div{display:flex;justify-content:space-between;align-items:center}.qs-stat small{font:700 12px Arial}
.qs-blank{display:grid;place-items:center;height:calc(100% - 49px);background:#d9e8ef;border-radius:9px;font-size:16px;color:#557184}
.qs-alt{display:grid;place-items:center;height:100%;font-size:16px;overflow-wrap:anywhere}
</style>"""


def card_lineups(report, assets, demo=False):
    from fgo_stat_core.infrastructure.report_ui.builder import CLASS_IDS, LABELS, value

    def picture(prefix, fallback, ident, name):
        for key in (prefix, fallback):
            file = f'{key}-{ident}.png'
            if isinstance(ident, int) and (assets / file).is_file():
                return f'<img src="assets/{file}" alt="">'
        return f'<div class="qs-alt">{escape(name or "缺图")}</div>'

    def card(slot, equipment=None):
        if not slot or slot['state'] != 'ready':
            label = '空位' if slot and slot['state'] == 'empty' else '未提供'
            return f'<div class="qs-blank">{label}</div>'
        crown = ' qs-crown' if equipment is not None or slot.get('grand') else ''
        face = picture('narrow', 'status', slot['servant_id'], slot.get('name'))
        skills = ' / '.join(map(str, slot.get('skill_levels') or ['–'] * 3))
        append = {s['num']: s for s in value(slot, 'append_skills') or []}
        levels = ''
        for i in range(100, 105):
            skill = append.get(i, {})
            level = skill.get('level') or ('–' if skill.get('state') == 'locked' else '?')
            levels += f'<span>{level}</span>'
        stats = value(slot, 'parameters') or {}
        def number(n):
            return f'{n:,}' if n is not None else '–'
        html = (f'<div class="qs-card{crown}"><div class="qs-face">{face}'
                f'<div class="qs-lv">Lv.{number(slot.get("level"))}</div>'
                f'<div class="qs-np">宝{number(slot.get("np_level"))}</div>'
                f'<div class="qs-sk">{skills}<div>{levels}</div></div></div>')
        if equipment is None:
            equipment = [dict(state=slot.get('craft_essence_state'), craft_essence=slot.get('craft_essence'))]
        for entry in equipment:
            ce = entry.get('craft_essence')
            if ce:
                content = picture('equip', 'ce', ce['craft_essence_id'], ce.get('name'))
                if ce.get('limit_break_count') == 4:
                    content += '<span class="qs-mlb">★</span>'
            else:
                content = '未装备' if entry.get('state') == 'empty' else '未提供'
            html += f'<div class="qs-equip">{content}</div>'
        return (html + '<div class="qs-stat">'
                f'<div><small>HP</small>{number(stats.get("hp"))}</div>'
                f'<div><small>ATK</small>{number(stats.get("atk"))}</div></div></div>')

    blocks = [CARD_STYLE]
    def panel(title, subtitle, rows):
        columns = max(9, len(rows))
        wide = ' qs-wide' if columns > 9 else ''
        blocks.append(f'<div class="qs-team"><div class="qs-title">{title}<small>{escape(subtitle or "")}</small></div>'
                      f'<div class="qs-grid{wide}" style="grid-template-columns:repeat({columns},minmax(0,1fr))">')
        for pos, body in rows:
            blocks.append(f'<div class="qs-slot"><img class="qs-class" src="assets/class-{CLASS_IDS[pos]}.png" alt="{pos}">{body}</div>')
        blocks.append('</div></div>')

    groups = value(report, 'supports')
    if not groups:
        blocks.append('<p class="support-note">普通／活动助战未提供或未编组</p>')
    elif report['supports']['state'] == 'partial':
        blocks.append('<p class="support-note">普通／活动助战信息不完整，仅展示已知编组</p>')
    for group in sorted(groups or [], key=lambda g: (g['kind'] == 'event', g['index'])):
        slots = {s['position']: s for s in group['slots']}
        kind = '普通' if group['kind'] == 'normal' else '活动'
        panel(f'{kind}助战 · {group["index"]}', group.get('name'), [(p, card(slots.get(p))) for p in LABELS])
    grand = value(report, 'grand_supports')
    if grand:
        rows = []
        for entry in sorted(grand, key=lambda e: e['graph_id']):
            slot = entry['servant']
            ces = {ce['position']: ce for ce in entry['craft_essences']}
            pos = slot['position']
            if pos == 'extra' and slot.get('class_id'):
                from fgo_stat_core.infrastructure.report_master import _class_group
                group_key = _class_group(slot['class_id'])
                if group_key in ('extra1', 'extra2'):
                    pos = group_key
            rows.append((pos, card(slot, [ces.get(i, {}) for i in (1, 2, 3)])))
        note = '仅展示已知配置' if report['grand_supports']['state'] == 'partial' else '专用三礼装配置'
        panel('冠位助战', note, rows)
    else:
        blocks.append('<p class="support-note">冠位编成未提供或暂无记录</p>')
    blocks.append('<p class="support-note">技能下行为追加技能，– 表示未解锁，? 表示数据未知。礼装 ★ 表示满破。</p>')
    return ''.join(blocks)


class AccountReportBuilder(DesktopReportBuilder):
    captured_at = 0

    def master(self, region='CN'):
        from dataclasses import replace
        master = super().master(region)
        # CN banner 5004541 opened after the bundled CN release list was built.
        # Keep historical snapshots and the shared resource cache unchanged.
        lord = master.servants.get(106500)
        if region == 'CN' and self.captured_at >= 1798524000 and lord and not lord.released:
            return replace(master, servants={**master.servants, 106500: replace(lord, released=True)})
        return master


def enrich(stats, snapshot, server, stock_ids):
    from collections import Counter
    from datetime import datetime, timezone, timedelta
    import gzip
    cache = snapshot['cache']
    base, updated = cache.get('replaced', {}), cache.get('updated', {})
    def table(name, key):
        data = {}
        for part in (base, updated):
            for row in part.get(name, []):
                data.setdefault(str(row[key]), {}).update(row)
        return data

    zone = timezone(timedelta(hours=9 if server == 'jp' else 8))
    def local(stamp):
        return datetime.fromtimestamp(int(stamp), zone)
    now = int(cache.get('serverTime') or 0)
    game = next(iter(table('userGame', 'userId').values()), {})
    items = {int(k): int(v['num']) for k,v in table('userItem','itemId').items()}
    stone = game.get('stone')
    if stone is None and 'freeStone' in game and 'chargeStone' in game:
        stone = int(game['freeStone']) + int(game['chargeStone'])
    stats['wallet'] = [int(stone) if stone is not None else None,
                       items.get(4001,0) if 'userItem' in base else None,
                       items.get(16,0) if 'userItem' in base else None]
    data = json.loads(gzip.decompress((Path(__file__).resolve().parent/'sites/qsnnn-connect/strength/report-assets.json.gz').read_bytes()))
    icons = {6, 16, 4001, 5, 12, *stock_ids}
    cards = table('userSvtStorage','id')
    cards.update(table('userSvt','id'))
    append = table('userSvtAppendPassiveSkillLv','userSvtId')
    known = 'userSvtAppendPassiveSkillLv' in base
    spend = Counter()
    levels, np, three, eight = {}, {}, {}, {}
    active = {}
    bonds = []
    for ident,r in cards.items():
        sid = str(r['svtId'])
        if sid in data['bonds'] and r.get('createdAt'):
            bonds.append([local(r['createdAt']).strftime('%Y.%m.%d'),*data['bonds'][sid],int(sid)])
        if sid not in data['units'] or 'lv' not in r:
            continue
        rarity, asc, main, passive = data['units'][sid]
        lv = int(r['lv'])
        np[sid] = max(np.get(sid,0), int(r.get('treasureDeviceLv1') or 0))
        levels[sid] = max(levels.get(sid,0),lv)
        skills = [int(r.get('skillLv'+str(n)) or 0) for n in (1,2,3)]
        detail = append.get(ident,{})
        vals = dict(zip(map(int,detail.get('appendPassiveSkillNums',[])),
                        map(int,detail.get('appendPassiveSkillLvs',[]))))
        extra = [vals.get(n,0) for n in range(100,105)]
        # For each threshold a single copy must meet every requirement.
        if min(skills)>0:
            three[sid] = max(three.get(sid,0),min(skills))
            eight[sid] = max(eight.get(sid,0),min(skills+extra))
            active[sid] = max(active.get(sid, ()), (min(skills),sum(skills),lv,skills))
        def add(cost, steps):
            for i in steps:
                qp, mats = cost.get(str(i),(0,[]))
                spend[1] += qp
                for key,count in mats:
                    spend[key] += count
        add(asc, range(min(4,int(r.get('limitCount') or 0))))
        for n in skills:
            add(main, range(1,min(n,10)))
        for n in extra:
            add(passive, range(1,min(n,10)))

    if levels:
        stats['np5'] = [sum(n>=5 for n in np.values()),
                        sum(n>=5 and data['units'][k][0]==5 for k,n in np.items())]
        skills = Counter(n for row in active.values() for n in row[-1])
        stats['levels'] = [sum(n>=120 for n in levels.values()),sum(n>=100 for n in levels.values()),skills[10]]
        stats['skills'] = [skills[n] for n in range(1,11)]
        def breakdown(group):
            return [sum(v==10 for v in group.values()),sum(v==9 for v in group.values()),
                    sum(v<9 for v in group.values())]
        if three:
            stats['training'] = [breakdown(three),breakdown(eight) if known else None]
        stats['qpUsed'] = spend.pop(1,0)
        from astrbot_plugin_food_fgo.material_gap import load_master
        names = load_master()['items']
        stats['spent'] = [[names.get(str(i),str(i)),n,i] for i,n in spend.most_common(9)]
        icons.update(i for _,_,i in stats['spent'])
    if bonds:
        bonds.sort()
        stats['memories'] = [bonds[0],bonds[-1]]
    book = table('userSvtCollection','svtId')
    if book:
        stats['bond10'] = sum(int(v.get('friendshipRank') or 0)>=10 for k,v in book.items()
                              if k in data['units'] and int(v.get('status',0))==2)

    stats['icons'] = {str(i):data['icons'][str(i)] for i in icons if str(i) in data['icons']}
    draws = table('userGacha','gachaId')
    if not draws:
        return
    folder = resources_root()
    atlas = folder/json.loads((folder/'active.json').read_text())['directory']/('atlas-jp' if server=='jp' else 'atlas-cn')
    pools = {}
    for file in ('mstGacha.json','mstGachaCNExtra.json'):
        if (atlas/file).exists():
            for row in json.loads((atlas/file).read_bytes()):
                pools.setdefault(int(row['id']),row)
    friend = annual = paid = total = 0
    year = local(now).year if now else None
    for key,row in draws.items():
        gid,n = int(key),int(row['num'])
        if not n:
            continue
        meta = pools.get(gid,{})
        if gid<100 or meta.get('type')==3:
            friend += n
            continue
        total += n
        # Only count pulls we can place in this year (pool opened or first used).
        stamp = int(row.get('createdAt') or meta.get('openedAt') or 0)
        if year and 0<stamp<=now and local(stamp).year==year:
            annual += n
            paid += meta.get('type')==7
    stats.update(friend=friend,annual=annual if year else None,year=year,annualPaid=paid,total=total)


def report_metrics(snapshot, server):
    """Stock counts from this snapshot only. Material tiers follow Chaldea item backgrounds."""
    from astrbot_plugin_food_fgo.material_gap import capture_tables
    if not snapshot:
        return {}
    tables = capture_tables(snapshot)
    game = next(iter(tables.get('userGame', [])), {})
    extra = {'level': int(game.get('lv') or 0), 'qp': int(game['qp']) if 'qp' in game else None}
    from astrbot_plugin_food_fgo.material_gap import load_master
    master = load_master()
    tiers = [('金素材', [6507,6517,6506,6518,6519,6520,6521,6523,6525,6528,6529,6531,6539,6540,6542,6544,6546,6548,6558,6560,6562,6563,6565]),
             ('银素材', [6502,6508,6515,6509,6501,6510,6511,6514,6513,6524,6526,6532,6535,6537,6536,6538,6541,6543,6545,6547,6550,6553,6556,6557,6559,6561,6564]),
             ('铜素材', [6503,6516,6512,6505,6522,6527,6530,6533,6534,6549,6551,6552,6554,6555])]
    items = {int(r['itemId']):int(r['num']) for r in tables.get('userItem',[])}
    stock_ids = set()
    if items:
        names = master['items']
        extra['stock'] = []
        for name, ids in tiers:
            rows = [(names.get(str(k),str(k)),items[k],k) for k in ids if items.get(k,0)>0]
            top = sorted(rows,key=lambda v:-v[1])[:3]
            extra['stock'].append([name,sum(n for _,n,_ in rows),top])
            stock_ids.update(i for _,_,i in top)
    enrich(extra, snapshot, server, stock_ids)
    return extra


def account_details(snapshot, master):
    """Group by spirit origin. Keep per-copy training and cumulative pool counters separate."""
    from datetime import datetime, timedelta, timezone
    from collections import Counter, defaultdict
    from astrbot_plugin_food_fgo.bond_quartz import load_master
    cache = snapshot['cache']
    base = cache.get('replaced', {})
    zone = timezone(timedelta(hours=9 if master.region=='JP' else 8))
    now = int(cache.get('serverTime') or 0)
    def table(name, key):
        dest = {}
        for part in (base, cache.get('updated', {})):
            for row in part.get(name, []):
                dest.setdefault(int(row[key]), {}).update(row)
        return dest
    def year(stamp):
        return datetime.fromtimestamp(stamp,zone).year if 0<stamp<=now else 0
    created = int(next(iter(base.get('userGame', [])), {}).get('createdAt') or 0)
    first_year = year(created) or (2015 if master.region=='JP' else 2016)
    out = {}
    more = Path(__file__).resolve().parent / 'sites/qsnnn-connect/strength/report-faces.json.gz'
    if more.is_file():
        import gzip
        out['extraFaces'] = json.loads(gzip.decompress(more.read_bytes()))
    names = load_master()['servants']
    units = {i:s for i,s in master.servants.items() if s.playable and s.released}
    book = table('userSvtCollection','svtId')
    owned = {i:r for i,r in book.items() if i in units and int(r.get('status',0))==2}
    groups = ['saber','archer','lancer','rider','caster','assassin','berserker','extra1','extra2']
    classes = ['剑','弓','枪','骑','术','杀','狂','EX Ⅰ','EX Ⅱ']
    levels, bonds, nps, best, bonus = {}, {}, {}, {}, {}
    cards = table('userSvtStorage','id')
    cards.update(table('userSvt','id'))
    appends=table('userSvtAppendPassiveSkillLv','userSvtId')
    for uid,row in cards.items():
        sid=int(row['svtId'])
        if sid not in owned:continue
        np=int(row.get('treasureDeviceLv1') or 0)
        nps[sid]=max(nps.get(sid,0),np)
        lv=int(row.get('lv') or 0)
        levels[sid]=max(levels.get(sid,0),lv)
        skills=[int(row.get('skillLv'+str(j)) or 0) for j in (1,2,3)]
        ap=appends.get(uid,{})
        vals=dict(zip(map(int,ap.get('appendPassiveSkillNums',[])),map(int,ap.get('appendPassiveSkillLvs',[]))))
        aug=[vals.get(j,0) for j in range(100,105)]
        previous = best.get(sid,(0,[0]*5))
        best[sid]=(max(previous[0],min(skills+aug)),[max(x,y) for x,y in zip(previous[1],aug)])
        bonus[sid]=max(bonus.get(sid,0),min(int(row.get('adjustHp') or 0),int(row.get('adjustAtk') or 0)))
    bonds={sid:int(row.get('friendshipRank') or 0) for sid,row in owned.items()}
    def person(sid):
        s=units[sid]
        return [sid,names.get(str(sid),{}).get('name') or s.name, classes[groups.index(s.class_group)] if s.class_group in groups else '其他',
                nps.get(sid),levels.get(sid),bonds.get(sid)]
    def people(seq):
        return [person(i) for i in sorted(seq,key=lambda s:(-levels.get(s,0),-bonds[s],-nps.get(s,0),s))]
    if owned:
        panels=[]
        boards=table('userClassBoardSquare','classBoardBaseId')
        def progress(key):
            b=master.class_boards.get(key)
            if not b or 'userClassBoardSquare' not in base:return None
            squares=set(map(int,boards.get(key,{}).get('classBoardSquareIds',[])))
            return [len(squares & b.skill_square_ids),len(b.skill_square_ids)]
        for idx,group in enumerate(groups,1):
            pool=[sid for sid,s in units.items() if s.class_group==group]
            ids=[sid for sid in pool if sid in owned]
            gold=[i for i in pool if units[i].rarity==5]
            missing=[person(i) for i in sorted(gold) if i not in owned]
            panels.append(dict(cls=classes[idx-1],count=len(ids),total=len(pool),
                hundred=sum(levels.get(i,0)>=100 for i in ids),bond=sum(bonds[i]>=10 for i in ids),
                np=sum(nps.get(i)==5 for i in ids),score=progress(idx),grand=progress(idx+10000),
                five=people(i for i in gold if i in owned),missing=missing))
        out['gaps']=[[classes[j], [person(i)[1] for i in sorted(units) if i not in owned and units[i].class_group==g and units[i].rarity<5]] for j,g in enumerate(groups)]
        out.update(panels=panels,maxed=people(i for i,n in levels.items() if n>=120),
                   bond15=people(i for i,n in bonds.items() if n>=15),
                   perfect=people(i for i,p in best.items() if p[0]==10),
                   costumes=sum(len(v.get('costumeIds') or []) for v in owned.values()),
                   fou=sum(pair>=200 for pair in bonus.values()))
        if levels:
            out['distributions']=[
                [sum(n==i and units[sid].rarity==5 for sid,n in nps.items()) for i in range(1,6)],
                [sum(n==i and units[sid].rarity==4 for sid,n in nps.items()) for i in range(1,6)],
                [sum(n==i for n in bonds.values()) for i in range(10,16)],
                [sum(a<=n<=b for n in levels.values()) for a,b in [(1,69),(70,79),(80,89),(90,99),(100,119),(120,120)]]]
        if 'userSvtAppendPassiveSkillLv' in base:
            out['append']=[sum(row[-1][i]==10 for row in best.values()) for i in range(5)]
    if 'userEquip' in base:
        suits=table('userEquip','equipId')
        out['suits']=[sum(int(x.get('lv') or 0)>=10 for x in suits.values()),len(suits)]
    if 'userSvtCommandCard' in base:
        params=[list(map(int,v.get('commandCardParam') or [])) for v in table('userSvtCommandCard','svtId').values()]
        out['paws']=[sum(sum(v) for v in params)//20,sum(len(v)==5 and min(v)>=500 for v in params)]
    if 'userItem' in base:
        inventory=table('userItem','itemId')
        out['apples']=[int(inventory.get(i,{}).get('num',0)) for i in (100,101,102,104,103)]
    # A pool's entire counter belongs to its first-use cohort, not necessarily a calendar year.
    if 'userGacha' in base:
        years=defaultdict(Counter)
        sizes=Counter()
        for gid,row in table('userGacha','gachaId').items():
            p=master.gachas.get(gid)
            n=int(row.get('num') or 0)
            if n<=0 or gid<100 or (p and p.type==3):continue
            stamp=int(row.get('createdAt') or (p.opened_at if p else 0))
            y=year(stamp)
            if y<first_year:y=0
            years[y].update(pulls=n,pools=1,paid=int(bool(p and p.type==7)))
            sizes[next(t for t in [10,99,329,659,10**14] if n<=t)]+=1
        out['years']=[[k,d['pulls'],d['pools'],d['paid']] for k,d in sorted(years.items(),reverse=True)]
        out['depth']=[sizes[t] for t in (10,99,329,659,10**14)]
    return out




def render_archive(page, snapshot, server, master=None):
    script = Path(__file__).resolve().parent/'sites/qsnnn-connect/strength/report.js'
    if not script.exists():
        return
    try:
        metrics = report_metrics(snapshot, server)
    except (KeyError, OSError, TypeError, ValueError, IndexError, OverflowError):
        metrics = {}
    if master and snapshot:
        try:
            metrics.update(account_details(snapshot,master))
        except (KeyError, ValueError, TypeError, OverflowError, IndexError, OSError) as error:
            print('Account detail unavailable: '+type(error).__name__, file=sys.stderr)
    if page.evaluate(script.read_text('utf8'),metrics):
        page.evaluate("async()=>{await document.fonts.ready;await Promise.all([...document.images].map(x=>x.decode().catch(()=>{})))}")


def load_public_catalog(page):
    # The local standalone exporter may have no published overlay.
    path = resources_root() / 'capture-public/catalog.json'
    if not path.is_file():
        return
    page.evaluate('pack => Luck.installCatalog(pack)', json.loads(path.read_bytes()))


def apply_summon_totals(page, snapshot, server):
    """Correct aggregate rates without including per-pull history in the account poster."""
    assets = Path(__file__).resolve().parent / 'sites/qsnnn-connect/strength'
    for script in ('catalog', 'engine'):
        page.add_script_tag(content=(assets / (script + '.js')).read_text('utf8'))
    page.add_script_tag(content=(assets / 'faces.js').read_text('utf8'))
    load_public_catalog(page)
    page.evaluate("""([input,region])=>{
      const d=Luck.analyze(input,region), a=d.account;
      const block=document.querySelector('.panel.summon');
      if(!block||d.warning)return;
      for(const label of document.querySelectorAll('.banner-rank .fallback-label')){
        const row=label.closest('.banner-rank');
        const name=row.querySelector('h4')?.textContent;
        const n=Number(row.querySelector('.banner-count')?.textContent.replace(/[^0-9]/g,''));
        const matches=a.ledger.filter(p=>p.n===n&&p.title===name);
        if(matches.length!==1)continue;
        const target=LUCK_CATALOG.pools[region][matches[0].id]?.[3]||[];
        const face=target.length===1&&globalThis.LUCK_FACES?.[target[0]];
        if(face){
          const img=row.querySelector('img');
          img.src=face;img.alt=LUCK_CATALOG.units[target[0]][0];
          label.textContent='UP 从者 · '+img.alt;
          row.querySelector('.banner-frame').classList.add('reconstructed');
        }
      }
      const rate=block.querySelector('.rate-after'),math=block.querySelectorAll('.summon-math .number');
      const note=block.querySelector('.summon-right .note');
      if(!rate||math.length!==2)return;
      // A pool's draw count survives expiry of its individual summon history.
      // Never present the legacy one-slot deduction as a whole-pool rate.
      const number=node=>Number(node.textContent.replace(/[^0-9]/g,''));
      if(number(math[1])!==a.pulls||!a.pulls||a.regularRate==null){
        rate.textContent='(—)';
        if(note)note.textContent='普通池数据不足，无法核对整池扣除';
        return;
      }
      // Keep report, grade, CSV and web totals on the same account ledger.
      block.dataset.hits=a.regularHits;
      block.dataset.pulls=a.regularPulls;
      const rateBlock=block.querySelector('.number.rate');
      if(rateBlock?.firstChild?.nodeType===3)rateBlock.firstChild.nodeValue=a.inclusiveRate.toFixed(2);
      math[0].textContent=a.hits.toLocaleString('en-US');
      const paid=block.querySelector('.lucky .number');
      if(paid)paid.textContent='+'+a.bags;
      rate.textContent='('+a.regularRate.toFixed(2)+'%)';
      if(note)note.textContent='整池排除 '+a.paidHits+' 次五星 / '+a.paidPulls+' 抽 · '+(a.bags-a.unresolved)+' 池实录，'+a.unresolved+' 池推算'+(a.skipped.length?' · '+a.skipped.length+' 骑待核':'');
    }""",[snapshot,'JP' if server=='jp' else 'CN'])


def main(server, sample=None, statistics_body=None, include_materials=False, bond_quartz=False, roster=False, strength=False, luck=0, worst=False, five_detail=False):
    importing = sample is not None or statistics_body is not None
    if luck or five_detail:
        from playwright.sync_api import sync_playwright
        assets = Path(__file__).resolve().parent / 'sites/qsnnn-connect/strength'
        if not importing:
            raise ValueError('Luck requires a bound account snapshot')
        try:
            snapshot = json.loads(statistics_body if statistics_body is not None else Path(sample).read_bytes())
        except ValueError:
            emit('report_error', '无法读取统计数据，请重新抓包。')
            return
        with sync_playwright() as playwright:
            browser = launch_browser(playwright)
            page = browser.new_page()
            page.route('**/*', lambda route: route.abort())
            for script in ('catalog', 'engine', 'faces', 'poster'):
                page.add_script_tag(content=(assets / (script + '.js')).read_text('utf8'))
            load_public_catalog(page)
            result = page.evaluate('''([input, region, min, worst, detail]) => {
                try { window.data = Luck.analyze(input, region) }
                catch { return {error:'缺少完整的单账号抓包记录。'} }
                if(detail){
                    window.rows = Luck.fiveStarRecords(data);
                    if(!rows.length) return {error: !data.history.size ?
                        (region==='JP'?'日服暂未接入自动召唤履历。':'暂未取得可核对的召唤履历，旧池可能已过期。') :
                        '已读取 '+data.history.size+' 个卡池的履历，未查到五星从者。'};
                    window.titleLabel = '五星明细';
                    return {pages:1};
                }
                window.rows = Luck.rank(data, min, {}, false, false, worst);
                window.titleLabel = ['','全期','二宝及以上','三宝及以上','四宝及以上','五宝及以上'][min];
                if(data.warning) return {error:data.warning};
                if(!rows.length) return {error:'未找到符合条件的限定五星。' +
                    (min>1?'发送「抓包-'+(worst?'最非卡池':'最欧卡池')+' 全部」查看一宝起的排名。':'请检查图鉴和 UP 池记录。')};
                return {pages:Math.ceil(rows.length/44)};
            }''', [snapshot, 'JP' if server == 'jp' else 'CN', luck, worst, five_detail])
            if 'error' in result:
                emit('report_error', result['error'])
            else:
                for index in range(result['pages']):
                    image = page.evaluate('''async i => (await LuckPoster(data,rows,titleLabel,i,true,titleLabel==='五星明细'))
                         .toDataURL("image/jpeg",.9).split(",")[1]''', index)
                    emit('report', image)
            browser.close()
        return
    if bond_quartz or roster or strength:
        if not importing: raise ValueError('Bond quartz requires a bound account snapshot')
        if strength:
            from astrbot_plugin_food_fgo.strength import calculate, render_html
        elif roster:
            from astrbot_plugin_food_fgo.servant_roster import calculate, render_html
        else:
            from astrbot_plugin_food_fgo.bond_quartz import calculate, render_html
        try:
            report=calculate(json.loads(statistics_body if statistics_body is not None else Path(sample).read_bytes()),server,**({'five_only':True} if strength=='five' else {}))
        except ValueError as error:
            emit('report_error',str(error));return
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            browser=launch_browser(playwright)
            page=browser.new_page(viewport={'width':1600 if roster or strength else 1200,'height':800})
            page.route('**/*',lambda route:route.abort())
            page.set_content(render_html(report),wait_until='load')
            emit('report',page.screenshot(full_page=True,type='jpeg',quality=88))
            browser.close()
        return
    material_report = None
    if include_materials:
        if not importing:
            raise ValueError('Material capture requires a bound account snapshot')
        from astrbot_plugin_food_fgo.material_gap import calculate_gap
        material_report = calculate_gap(json.loads(statistics_body if statistics_body is not None else Path(sample).read_bytes()))
    profile = None if importing else load_profile(Path(os.environ.get('FGO_PROTOCOL_FILE',exporter_source() / 'game-protocol.json')))
    if profile is None and not importing:
        emit("configuration_missing")
        return

    from playwright.sync_api import sync_playwright

    resources = resources_root()
    root = resources / json.loads((resources / 'active.json').read_text())['directory']
    config = LocalConfig(engine_source=engine_source(), data_dir=root / 'data',
                         atlas_dir=root / 'atlas-cn', atlas_jp_dir=root / 'atlas-jp',
                         asset_dir=resources / 'images', header_font=font_path(),
                         regular_font=font_path(regular=True))
    # Each capture runs in its own worker. Keep the exporter's asset validation.
    from fgo_stat_core.infrastructure.report_ui import builder
    standard = builder.supports
    def lineup(report, assets, demo):
        try:
            return card_lineups(report, assets, demo)
        except (KeyError, TypeError, ValueError, IndexError):
            return standard(report, assets, demo)
    builder.supports = lineup
    report_builder = AccountReportBuilder(config)
    store = LocalStore(config, profile, report_builder)
    try:
        session = store.create()
        with sync_playwright() as playwright:
            browser = launch_browser(playwright)
            page = browser.new_page(viewport={'width': 960, 'height': 720})
            page.route('**/*', lambda route: route.abort())
            if importing:
                # The upstream import UI accepts only CN server labels. Its file
                # parser and report builder detect JP from the snapshot itself;
                # this label never selects a network endpoint in import mode.
                import_server = 'ios' if server == 'jp' else server
                session.import_file(statistics_body if statistics_body is not None else Path(sample).read_bytes(), import_server)
            else:
                session.start(server)
                wait_state(session, 'phase', {'waiting_scan'}, {'error', 'expired'}, 20)
                with session.lock:
                    svg = session.svg.decode('ascii')
                page.set_content(f'<body style="margin:0;background:white"><div style="width:384px;height:384px">{svg}</div><style>svg{{width:100%;height:100%}}</style>')
                emit('qr', page.locator('div').screenshot())
            if not importing:
                state = wait_state(session, 'phase',
                                   {'waiting_confirm', 'game_handoff', 'game_initialization',
                                    'fetching_statistics', 'filtering_statistics', 'complete'},
                                   {'error', 'expired', 'cleared'}, 200)
                if state['phase'] == 'waiting_confirm':
                    emit('scanned')
            wait_state(session, 'phase', {'complete'}, {'error', 'expired', 'cleared'}, 220)
            if not importing:
                emit('authorized')
            snapshot = json.loads(session.export)
            report_builder.captured_at = int(snapshot.get('cache',{}).get('serverTime') or 0)
            session.build_report({'friend': False, 'support': True})
            wait_state(session, 'report_phase', {'ready'}, {'error'}, 85)
            with session.lock:
                document = session.document

            def embed(match):
                raw = document.assets.get(match[1], b'')
                return 'data:image/png;base64,' + base64.b64encode(raw).decode('ascii')

            html = re.sub(r'ASSET_BASE/([a-f0-9]{24}\.png)', embed, document.html)
            page.set_content(html, wait_until='load')
            if importing:
                original = json.loads(statistics_body if statistics_body is not None else Path(sample).read_bytes())
                if isinstance(original,dict) and 'cache' in original:
                    snapshot = original
            if isinstance(snapshot,dict) and 'cache' in snapshot:
                apply_summon_totals(page,snapshot,server)
            region = 'JP' if server=='jp' else 'CN'
            render_archive(page,snapshot,server,report_builder.master(region))
            if material_report is not None:
                from astrbot_plugin_food_fgo.material_gap import gap_html
                page.evaluate('markup => { const root=document.querySelector(".sheet"); const footer=root?.querySelector("footer"); if (!root || !footer) throw new Error("Missing report layout"); footer.insertAdjacentHTML("beforebegin", markup); }', gap_html(material_report))
            emit('report', capture_report(page))
            browser.close()
    finally:
        builder.supports = standard
        store.close()


if __name__ == '__main__':
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument('server', choices=('ios', 'android', 'jp'))
        parser.add_argument('sample', nargs='?')
        parser.add_argument('--stdin', action='store_true')
        parser.add_argument('--materials', action='store_true')
        parser.add_argument('--bond-quartz', action='store_true')
        parser.add_argument('--strength', action='store_true')
        parser.add_argument('--strength-five', dest='strength', action='store_const', const='five')
        parser.add_argument('--five-detail', action='store_true')
        parser.add_argument('--worst', action='store_true')
        parser.add_argument('--luck', type=int, choices=range(1,6), default=0)
        parser.add_argument('--roster', action='store_true')
        args = parser.parse_args()
        if args.stdin:
            data = sys.stdin.buffer.read(16 * 1024 * 1024 + 1)
            if len(data) > 16 * 1024 * 1024:
                raise ValueError('Statistics input exceeds limit')
            main(args.server, statistics_body=data, include_materials=args.materials, bond_quartz=args.bond_quartz, roster=args.roster, strength=args.strength, luck=args.luck, worst=args.worst, five_detail=args.five_detail)
        else:
            main(args.server, args.sample, include_materials=args.materials, bond_quartz=args.bond_quartz, roster=args.roster, strength=args.strength, luck=args.luck, worst=args.worst, five_detail=args.five_detail)
    except Exception:
        emit('error')
