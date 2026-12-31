"""Owned copies, with per-copy levels and shared append unlocks."""
from html import escape
from datetime import datetime, timezone, timedelta
from .bond_quartz import load_master


# Saber through Berserker, Shielder, then Extra classes. Beast variants share a group.
CLASS_ORDER = {v:i for i,v in enumerate((1,2,3,4,5,6,7,8,9,11,10,23,25,28,33))}
CLASS_ORDER.update({38:CLASS_ORDER[33],40:CLASS_ORDER[33]})
# Atlas Academy basic_svt, keyed by servant ID.
CLASS_IDS = {'800100': 8, '100100': 1, '100200': 1, '100300': 1, '100500': 1, '100800': 1, '101300': 1, '101800': 1, '102200': 1, '102600': 1, '200100': 2, '200200': 2, '200300': 2, '200500': 2, '201200': 2, '201300': 2, '300100': 3, '300500': 3, '300600': 3, '300700': 3, '300900': 3, '301000': 3, '400100': 4, '400600': 4, '400800': 4, '401100': 4, '401400': 4, '401500': 4, '401700': 4, '401900': 4, '500100': 5, '500200': 5, '500500': 5, '500700': 5, '501400': 5, '501500': 5, '501900': 5, '502100': 5, '600100': 6, '600200': 6, '601000': 6, '601100': 6, '601200': 6, '601300': 6, '601400': 6, '601700': 6, '700100': 7, '700200': 7, '700300': 7, '700500': 7, '700600': 7, '700700': 7, '700900': 7, '701000': 7, '701100': 7, '701300': 7, '701500': 7, '701600': 7, '900100': 9, '200900': 2, '502600': 5, '500300': 5, '200600': 2, '301600': 3, '400300': 4, '400900': 4, '501700': 5, '102700': 1, '202400': 2, '301300': 3, '300200': 3, '101400': 1, '402200': 4, '500400': 5, '600500': 6, '100900': 1, '201100': 2, '301900': 3, '501000': 5, '501100': 5, '600700': 6, '700400': 7, '201500': 2, '300400': 3, '601800': 6, '301100': 3, '301200': 3, '700800': 7, '100600': 1, '102800': 1, '602300': 6, '900200': 9, '400400': 4, '201800': 2, '1100200': 11, '701400': 7, '702000': 7, '401300': 4, '502300': 5, '101900': 1, '301700': 3, '502500': 5, '501600': 5, '201000': 2, '1100300': 11, '1100100': 11, '400200': 4, '601500': 6, '600300': 6, '502000': 5, '602100': 6, '502200': 5, '702300': 7, '402300': 4, '702200': 7, '601900': 6, '401200': 4, '302000': 3, '501200': 5, '102000': 1, '200800': 2, '100700': 1, '600900': 6, '201400': 2, '101200': 1, '500900': 5, '302400': 3, '202600': 2, '502700': 5, '202500': 2, '402400': 4, '602400': 6, '302500': 3, '900400': 9, '502800': 5, '202700': 2, '101000': 1, '600800': 6, '300300': 3, '302600': 3, '202000': 2, '300800': 3, '401800': 4, '501800': 5, '302700': 3, '1100400': 11, '302800': 3, '500800': 5, '101700': 1, '602500': 6, '702400': 7, '202300': 2, '201600': 2, '1100500': 11, '602600': 6, '102900': 1, '702500': 7, '702600': 7, '1000200': 10, '1000100': 10, '103000': 1, '2300100': 23, '1000300': 10, '503000': 5, '602700': 6, '702700': 7, '402500': 4, '900500': 9, '702800': 7, '503200': 5, '103100': 1, '602800': 6, '702900': 7, '402700': 4, '202800': 2, '302900': 3, '402600': 4, '303000': 3, '202100': 2, '602900': 6, '301400': 3, '103200': 1, '603000': 6, '603100': 6, '1000400': 10, '1000500': 10, '503300': 5, '303100': 3, '503400': 5, '2500100': 25, '303200': 3, '202200': 2, '2500200': 25, '603200': 6, '202900': 2, '503500': 5, '703000': 7, '503600': 5, '1100600': 11, '402800': 4, '402900': 4, '203000': 2, '503800': 5, '1000700': 10, '603300': 6, '403000': 4, '203100': 2, '103300': 1, '303300': 3, '503900': 5, '203200': 2, '303400': 3, '603400': 6, '703100': 7, '2300200': 23, '103400': 1, '2500300': 25, '103500': 1, '1000800': 10, '504000': 5, '703200': 7, '103600': 1, '303500': 3, '900600': 9, '603500': 6, '403100': 4, '303600': 3, '900700': 9, '103700': 1, '603600': 6, '504100': 5, '504200': 5, '1000900': 10, '603700': 6, '403200': 4, '900800': 9, '603900': 6, '2300300': 23, '103900': 1, '203400': 2, '703300': 7, '203300': 2, '504300': 5, '1100700': 11, '703500': 7, '303800': 3, '403500': 4, '103800': 1, '203500': 2, '303900': 3, '403400': 4, '504400': 5, '603800': 6, '703400': 7, '703600': 7, '203600': 2, '403600': 4, '104000': 1, '900900': 9, '304000': 3, '604000': 6, '1100900': 11, '203700': 2, '104100': 1, '203900': 2, '203800': 2, '403900': 4, '404000': 4, '2500400': 25, '204000': 2, '403800': 4, '104200': 1, '304100': 3, '304200': 3, '2500500': 25, '703700': 7, '304300': 3, '504500': 5, '2300400': 23, '204200': 2, '703800': 7, '304400': 3, '2500700': 25, '104500': 1, '404100': 4, '901000': 9, '104400': 1, '204100': 2, '2500600': 25, '403700': 4, '1001000': 10, '104700': 1, '104600': 1, '304600': 3, '104800': 1, '104900': 1, '1101000': 11, '604100': 6, '901100': 9, '703900': 7, '504600': 5, '2500800': 25, '704000': 7, '105000': 1, '204300': 2, '304800': 3, '304700': 3, '604200': 6, '404200': 4, '2800100': 28, '105100': 1, '204400': 2, '504800': 5, '901200': 9, '1101100': 11, '404500': 4, '704100': 7, '2501000': 25, '204500': 2, '404600': 4, '504900': 5, '1101200': 11, '305000': 3, '505000': 5, '404300': 4, '404400': 4, '2500900': 25, '2800200': 28, '1001100': 10, '105300': 1, '1001200': 10, '1001300': 10, '504700': 5, '304900': 3, '404700': 4, '105200': 1, '104300': 1, '704200': 7, '901300': 9, '305100': 3, '505100': 5, '404800': 4, '204600': 2, '2300500': 23, '1001400': 10, '2800300': 28, '105400': 1, '704300': 7, '1101400': 11, '901400': 9, '505200': 5, '604500': 6, '604400': 6, '604300': 6, '704400': 7, '105500': 1, '901500': 9, '604600': 6, '404900': 4, '2800400': 28, '305300': 3, '1001500': 10, '1101500': 11, '604700': 6, '2800500': 28, '2501100': 25, '901600': 9, '204700': 2, '1001600': 10, '3300100': 33, '604800': 6, '105700': 1, '604900': 6, '305400': 3, '704600': 7, '204800': 2, '105600': 1, '505300': 5, '704700': 7, '405000': 4, '1101600': 11, '2501200': 25, '901700': 9, '204900': 2, '2800600': 28, '2501300': 25, '205000': 2, '205100': 2, '105800': 1, '405200': 4, '704800': 7, '205200': 2, '901800': 9, '405300': 4, '105900': 1, '1101800': 11, '505400': 5, '106000': 1, '405500': 4, '1101300': 11, '605000': 6, '1101700': 11, '2800700': 28, '2501400': 25, '704900': 7, '505500': 5, '1001700': 10, '3300200': 38, '2300900': 23, '305500': 3, '1101900': 11, '2300600': 23, '2301000': 23, '2501600': 25, '2300700': 23, '2300800': 23, '1001800': 10, '205300': 2, '305600': 3, '705000': 7, '2800800': 28, '2800900': 28, '106100': 1, '305700': 3, '106200': 1, '505800': 5, '2801000': 28, '901900': 9, '305800': 3, '705100': 7, '2801100': 28, '305900': 3, '4000100': 40, '106300': 1, '405800': 4, '705200': 7, '2301100': 23, '306000': 3, '205400': 2, '1001900': 10, '405700': 4, '605100': 6, '1102100': 11, '306100': 3, '106400': 1, '306200': 3, '1102200': 11, '2801200': 28, '106500': 1, '505900': 5, '605200': 6, '1002000': 10, '306400': 3, '106600': 1, '505600': 5, '405600': 4, '1102000': 11, '205500': 2, '1002200': 10, '106700': 1, '306300': 3, '605300': 6, '705300': 7, '2301200': 23, '506000': 5, '405900': 4, '1102300': 11, '205600': 2, '2801300': 28, '705400': 7, '406000': 4, '2801400': 28, '406100': 4, '705500': 7, '2501700': 25}

# Atlas CN / JP basic_svt, 2026-12-12. The shared master includes both regions.
JP_ONLY = ['1002000', '1002200', '106500', '106600', '106700', '1102000', '1102300', '205500', '205600', '2301200', '2501700', '2801300', '2801400', '306300', '306400', '405600', '405900', '406000', '406100', '505600', '505900', '506000', '605200', '605300', '705300', '705400', '705500']

def calculate(snapshot, server):
    cache = snapshot['cache']
    doc = load_master()
    master = doc['servants']
    jp_only = set(doc.get('jpOnly', JP_ONLY))
    def table(name, key):
        return {str(r[key]): r for part in ('replaced', 'updated')
                for r in cache.get(part, {}).get(name, [])}
    unlocks = table('userSvtAppendPassiveSkill', 'svtId')
    levels = table('userSvtAppendPassiveSkillLv', 'userSvtId')
    known = all(any(k in cache.get(part, {}) for part in ('updated','replaced'))
                for k in ('userSvtAppendPassiveSkill','userSvtAppendPassiveSkillLv'))
    copies = table('userSvtStorage','id')
    active = table('userSvt','id')
    copies.update(active)
    rows = []
    for ident, unit in copies.items():
        sid = str(unit['svtId'])
        if sid not in master:
            continue
        meta = master[sid]
        if int(meta['rarity']) not in (4,5):continue
        unlocked = {int(n) for n in unlocks.get(sid, {}).get('unlockNums', [])}
        detail = levels.get(ident, {})
        nums = detail.get('appendPassiveSkillNums', [])
        vals = detail.get('appendPassiveSkillLvs', [])
        learned = {int(n): str(v) for n,v in zip(nums,vals)}
        append = [learned.get(n, '?' if not known or len(nums)!=len(vals) else '1' if n in unlocked else '–') for n in range(100,105)]
        rows.append(dict(sid=sid,rarity=int(meta['rarity']),no=meta['no'],name=meta['name'],lv=int(unit['lv']),
                         class_id=int(meta.get('classId') or CLASS_IDS.get(sid, 0)),
                         storage=ident not in active, np=str(unit.get('treasureDeviceLv1','?')),
                         skills=[str(unit.get('skillLv'+str(n),'?')) for n in range(1,4)],append=append))
    if not rows:
        raise ValueError('本次未读到已持有的四星或五星从者。')
    owned = {row['no'] for row in rows}
    for sid, meta in master.items():
        if meta['no'] in owned or int(meta['rarity']) not in (4,5):
            continue
        if server != 'jp' and sid in jp_only:
            continue
        rows.append(dict(sid=sid, no=meta['no'], rarity=int(meta['rarity']),
                         class_id=int(meta.get('classId') or CLASS_IDS.get(sid, 0)),
                         missing=True, lv=0, storage=False))
        owned.add(meta['no'])
    rows.sort(key=lambda r:(CLASS_ORDER.get(r.get('class_id') or CLASS_IDS.get(r['sid']),99),r['no'],-r['lv'],r['storage']))
    stamp = datetime.fromtimestamp(int(cache['serverTime']),timezone(timedelta(hours=8)))
    return rows, {'ios':'国服 iOS','android':'国服安卓','jp':'日服'}[server],stamp.strftime('%Y-%m-%d %H:%M')


def render_html(report):
    from base64 import b64encode
    from pathlib import Path
    from zipfile import ZipFile
    rows, _, _ = report
    with ZipFile(Path(__file__).with_name('roster_faces.zip')) as archive:
        faces = {sid: b64encode(archive.read(sid+'.png')).decode('ascii')
                 for sid in {r['sid'] for r in rows}}

        icons = {cid: b64encode(archive.read(f'class/{cid}.png')).decode('ascii')
                 for cid in set(CLASS_ORDER) - {38,40}}

    def tile(row):
        if row.get('missing'):
            return f"""<article class="missing"><img src="data:image/png;base64,{faces[row['sid']]}"></article>"""
        active = ''.join(f'<span>{escape(v)}</span>' for v in row['skills'])
        extra = ''.join(f'<span>{escape(v)}</span>' for v in row['append'])
        return f"""<article><div><img src="data:image/png;base64,{faces[row['sid']]}">
        <b>{active}</b><strong>{escape(row['np'])}</strong><footer>{extra}</footer></div></article>"""

    def group(stars):
        groups = {}
        for row in rows:
            if row['rarity'] != stars:
                continue
            cid = row.get('class_id') or CLASS_IDS[row['sid']]
            groups.setdefault(33 if cid in (38,40) else cid, []).append(row)
        if not groups:
            return ''
        def cards_for_class(members):
            return ''.join(tile(row) for row in sorted(members, key=lambda row: row.get('missing', False)))
        bands = ''.join(f'<main data-class="{cid}"><aside><img src="data:image/png;base64,{icons[cid]}"></aside><nav>{cards_for_class(cards)}</nav></main>'
                        for cid,cards in groups.items())
        return f'<section class="r{stars}"><header>{"★"*stars}</header>{bands}</section>'

    return """<!doctype html><meta charset="utf-8"><style>
    *{box-sizing:border-box}body{margin:0;padding:12px;background:#0b1828;color:white;font:700 25px Arial,sans-serif;font-variant-numeric:tabular-nums}
    section{--accent:#ffdc81}.r4{--accent:#a4dcff}
    header{display:flex;align-items:center;gap:22px;height:136px;color:var(--accent);letter-spacing:7px;font:700 64px/1 'Noto Sans CJK SC','Microsoft YaHei',sans-serif}
    header:before,header:after{content:'';flex:1;height:3px;background:var(--accent);opacity:.85}
    main{display:grid;grid-template-columns:94px 1fr;gap:8px;padding:7px 0;border-top:1px solid #304257}
    aside{background:#16283e;border-radius:6px;border-left:3px solid var(--accent)}
    aside img{display:block;width:88px;height:88px;object-fit:contain;margin:26px auto 0}
    nav{display:grid;grid-template-columns:repeat(10,minmax(0,1fr));gap:6px}
    .missing{aspect-ratio:1;filter:grayscale(1) brightness(.78)}
    article{background:#192e43;overflow:hidden;border-radius:5px}
    div{position:relative;aspect-ratio:1}
    img{display:block;width:100%;height:100%;object-fit:cover}
    div:after{content:'';position:absolute;inset:56% 0 0;background:linear-gradient(transparent,#031021ce 50%,#020b16f5)}
    b,strong,footer{position:absolute;z-index:1;text-align:center}
    b,footer{left:2px;right:35px;display:grid;text-shadow:0 1px 2px #000}
    b{bottom:21px;grid-template-columns:repeat(3,1fr);font-size:19px;line-height:21px}
    strong{right:3px;bottom:4px;width:29px;line-height:32px;color:#231904;background:#ffdc81;border-radius:5px;font-size:24px}
    footer{bottom:2px;grid-template-columns:repeat(5,1fr);color:#bde7ff;font-size:16px;line-height:18px}
    </style>""" + group(5) + group(4)
