"""Remaining bond quartz for currently owned servant types, up to bond 15."""
from functools import lru_cache
from html import escape
import json
from pathlib import Path
from datetime import datetime,timedelta,timezone

# Reward facts verified against the reference calculator's implementation.
# Its README currently disagrees with its implementation for 0-star Angra.
REWARDS={5:{6:3,7:3,8:3,9:3},4:{6:2,7:2,8:2,9:2},3:{6:1,7:1,8:1,9:1},
         2:{8:1,9:1},1:{9:1},0:{6:2,7:2,8:2,9:2}}

@lru_cache(maxsize=1)
def load_master():
    return json.loads(Path(__file__).with_name('bond-master.json').read_text(encoding='utf-8'))

def calculate(snapshot,server,master=None):
    master=master or load_master();tables={}
    for section in ('replaced','updated'):
        for key,rows in snapshot.get('cache',{}).get(section,{}).items():
            field={'userGame':'userId','userSvtCollection':'svtId','userItem':'itemId'}.get(key,'id')
            dest=tables.setdefault(key,{})
            for i,row in enumerate(rows):dest[str(row.get(field,i))]=row
    if not tables.get('userSvtCollection') or not tables.get('userGame'):
        raise ValueError('本次未取得完整羁绊数据，不能估算圣晶石。请重新抓包。')
    owned={}
    for row in list(tables.get('userSvt',{}).values())+list(tables.get('userSvtStorage',{}).values()):
        sid=str(row['svtId']);svt=master['servants'].get(sid)
        if svt is None:
            if master.get('nonBondIds',{}).get(sid,{}).get('type')=='svtMaterialTd':continue
            if 100000<=int(sid)<3000000:raise ValueError('羁绊资料无法识别账号中的编号 '+sid+'，请管理员核对类型；不代表有新从者。')
            continue
        # Transformed forms and duplicate copies share one collection reward.
        owned.setdefault(str(svt['no']),(sid,svt))
    if not owned:raise ValueError('本次没有读到已持有从者，不能生成羁绊圣晶石结果。')
    rows=[]
    for sid,svt in owned.values():
        collection=tables['userSvtCollection'].get(sid)
        if not collection or 'friendshipRank' not in collection or 'friendshipExceedCount' not in collection:
            raise ValueError('部分从者的羁绊等级或已解锁上限缺失，已停止估算，避免少算。')
        rank=int(collection['friendshipRank']);extra=int(collection['friendshipExceedCount'])
        if not 0<=rank<=30 or not 0<=extra<=20:raise ValueError('羁绊等级或上限异常，已停止估算。')
        mash=int(sid)==800100
        cap=(5 if mash else 10)+extra
        if rank>cap:raise ValueError('羁绊等级超过已解锁上限，数据不完整，请重新抓包。')
        rarity=int(svt['rarity'])
        if rarity not in REWARDS:raise ValueError('无法识别从者稀有度，已停止估算。')
        base=0 if mash else sum(amount for level,amount in REWARDS[rarity].items() if level>rank)
        opened=0 if mash else max(0,min(cap,15)-max(rank,10))*30
        locked_levels=0 if mash else max(0,15-max(cap,rank,10))
        rows.append({'no':svt['no'],'name':svt['name'],'rarity':rarity,'rank':rank,'cap':cap,'basic':base,
                     'unlocked':opened,'locked':locked_levels*30,'extra_flames':locked_levels,'special':mash})
    rows.sort(key=lambda x:(-(x['basic']+x['unlocked']),-(x['basic']+x['unlocked']+x['locked']),-x['rarity'],x['no']))
    game=next(iter(tables['userGame'].values()));items={int(x['itemId']):int(x['num']) for x in tables.get('userItem',{}).values()}
    basic=sum(x['basic'] for x in rows);opened=sum(x['unlocked'] for x in rows);locked=sum(x['locked'] for x in rows)
    return {'name':str(game.get('name') or '御主'),'server':server,'rows':rows,'basic':basic,'unlocked':opened,
            'available':basic+opened,'locked':locked,'potential':basic+opened+locked,
            'extra_flames':sum(x['extra_flames'] for x in rows),'flames_owned':items.get(1000) if tables.get('userItem') else None,
            'captured_at':snapshot['cache'].get('serverTime'),'version':master.get('version','')}

def render_html(report):
    h=lambda value:escape(str(value));n=lambda value:f'{value:,}'
    rows=''.join(f'<tr><td>{x["no"]}</td><td>{h(x["name"])}'+(' <small>特殊规则</small>' if x['special'] else '')+
                 f'</td><td>{x["rarity"]}★</td><td>{x["rank"]}/{x["cap"]}</td><td>{x["basic"]}</td><td>{x["unlocked"]}</td><td>{x["locked"]}</td></tr>' for x in report['rows'])
    server={'ios':'国服 iOS','android':'国服安卓','jp':'日服'}[report['server']]
    flame='未取得库存' if report['flames_owned'] is None else n(report['flames_owned'])
    captured=datetime.fromtimestamp(int(report['captured_at']),timezone(timedelta(hours=9 if report['server']=='jp' else 8))).strftime('%Y-%m-%d %H:%M') if report.get('captured_at') else '未提供'
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><style>
    *{{box-sizing:border-box}}body{{margin:0;width:1200px;background:#edf6fb;color:#173b57;font:23px 'Noto Sans CJK SC','Microsoft YaHei',sans-serif;line-height:1.6;padding:30px}}
    main{{background:white;border:4px solid #277b9f;padding:40px}}h1{{font-size:52px;margin:12px 0}}h2{{font-size:29px;margin:24px 0 12px}}p{{margin:10px 0}}.eyebrow{{color:#277b9f;font-size:18px;letter-spacing:3px}}
    .hero{{background:#eaf5fb;padding:25px;margin:25px 0;border-left:7px solid #66cdd5}}.total{{font-size:75px;font-weight:800;line-height:1.2;color:#277b9f}}
    .grid{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}.card{{border:1px solid #d2e8f2;padding:18px}}.card b{{font-size:36px;display:block}}.note{{font-size:19px;color:#58758a;line-height:1.8}}
    table{{border-collapse:collapse;width:100%;font-size:19px;font-variant-numeric:tabular-nums}}th{{background:#277b9f;color:white;padding:12px 8px}}td{{border-bottom:1px solid #d2e8f2;padding:9px 8px;text-align:right}}td:nth-child(2){{text-align:left;width:34%}}tr:nth-child(even){{background:#f0f8fc}}small{{color:#8c6c37;font-size:14px}}footer{{font-size:16px;color:#7892a5;margin-top:25px;border-top:1px solid #d2e8f2;padding-top:20px}}</style>
    <main><div class="eyebrow">CHALDEA / BOND QUARTZ · TARGET 15</div><h1>羁绊圣晶石 · 还能挖多少？</h1>
    <p>{h(report['name'])} · {server} · 当前持有 {len(report['rows'])} 种从者（含保管室）</p>
    <div class="hero">当前已解锁上限内，还能通过提升羁绊获得<div class="total">{n(report['available'])} 颗</div><span class="note">包含 6～9 绊 {n(report['basic'])} 颗 ＋ 已解锁的 11～15 绊 {n(report['unlocked'])} 颗</span></div>
    <div class="grid"><div class="card">继续投入梦火后，最多还能增加<b>{n(report['locked'])} 颗</b>仍需解锁 {n(report['extra_flames'])} 级上限</div>
    <div class="card">所有持有从者升至 15 绊的理论剩余总量<b>{n(report['potential'])} 颗</b>当前梦火库存：{flame} 个</div></div>
    <h2>统计口径</h2><p class="note">这是未来培养收益，不是可立即领取的奖励；不包含未持有从者、已获得的奖励、任务或活动赠石。<br>
    重复个体只算一次。6～9 绊：五星每级3、四星每级2、三星每级1；二星仅8/9绊各1，一星仅9绊1；零星安哥拉曼纽每级2。10绊不赠石。<br>
    11～15 绊每级30；未解锁部分单列，每解锁一级消耗1个梦火。玛修不套用普通赠石／梦火规则，计0。<br>
    本版目标为15绊，与参考工具一致；16绊及以上奖励不计入，已解锁更高上限会保留显示。不会自动消耗梦火。</p>
    <h2>全部从者明细</h2><table><thead><tr><th>图鉴</th><th>从者</th><th>星级</th><th>当前/上限</th><th>6～9剩余</th><th>已解锁剩余</th><th>待梦火解锁</th></tr></thead><tbody>{rows}</tbody></table>
    <footer>抓包时间 {captured} · Chaldea / Atlas Academy · 资料版本 {h(report['version'])}<br>计算思路参考 Okita27/FGO-bond-quartz；奖励规则独立实现。玩家工具 · 非官方服务。</footer></main></html>'''
