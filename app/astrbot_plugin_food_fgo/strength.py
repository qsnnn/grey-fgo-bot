"""Offline team utility estimate. No user identifiers in the report."""
import json
from pathlib import Path
from datetime import datetime,timedelta,timezone
from html import escape
from base64 import b64encode
from zipfile import ZipFile
from collections import Counter

ROOT=Path(__file__).parent

def score(row,np):
    if np<=0:return 0.
    level=min(np,5)
    curve=row['curve']
    # Blend actual NP growth with a level component so every rank matters.
    progress=(level-1)/4
    if curve and curve[-1]>curve[0]:
        progress=(progress+(curve[level-1]-curve[0])/(curve[-1]-curve[0]))/2
    floor=.80 if row['core'] else .45 if row['label']=='伤害' else .60
    return round(row['base']*(floor+(1-floor)*progress),1)

def calculate(snapshot,server,*,five_only=False):
    region='JP' if server=='jp' else 'CN'
    db=json.loads((ROOT/'strength-data.json').read_bytes())[region]
    from .platform_paths import resources_root
    file = resources_root()/'capture-public/catalog.json'
    pending = set()
    if file.is_file():
        pack=json.loads(file.read_bytes())
        if pack.get('schema')!=1:raise ValueError('强度资料版本不匹配')
        for sid,row in pack['scores'][region].items():db.setdefault(sid,row)
        pending={str(i) for i in pack['pendingScores'][region]}-db.keys()
    cache=snapshot.get('cache',{})
    def table(name):
        result={}
        for part in ('replaced','updated'):
            for row in cache.get(part,{}).get(name,[]):
                key=str(row.get('svtId') if name=='userSvtCollection' else row.get('id',(row.get('eventId'),row.get('deckNo'))))
                result[key]=row
        return result
    cards={**table('userSvtStorage'),**table('userSvt')}
    owned={}
    unknown=set()
    for unit in cards.values():
        sid=str(unit.get('svtId'))
        if sid not in db:continue
        level=str(unit.get('treasureDeviceLv1',''))
        if not level.isdecimal() or int(level)<1:
            unknown.add(sid)
            continue
        owned[sid]=max(owned.get(sid,0),min(5,int(level)))
    unknown.difference_update(owned)
    for sid in unknown:owned[sid]=1
    unlocked={sid for sid,v in table('userSvtCollection').items() if str(v.get('status'))=='2' and sid in db}
    archive=unlocked-owned.keys()
    if not owned and not archive:raise ValueError('本次未读到可评分的从者或已解锁图鉴，请检查抓包数据。')
    if five_only:
        db={sid:v for sid,v in db.items() if v['rarity']==5}
        unknown.intersection_update(db)
        archive.clear()
    appearances=Counter()
    for key in ('userDeck','userEventDeck'):
        for team in table(key).values():
            info=team.get('deckInfo')
            if isinstance(info,dict):
                appearances.update({str(cards.get(str(s.get('userSvtId')),{}).get('svtId')) for s in info.get('svts',[]) if isinstance(s,dict)})
    rows=[];missing=[]
    for sid,v in db.items():
        lv=owned.get(sid,0)
        row=dict(v,sid=sid,lv=lv,points=score(v,lv),first=score(v,1),
                 gain=round(score(v,lv+1)-score(v,lv),1),teams=appearances[sid])
        row.update(archived=sid in archive,estimated=sid in unknown)
        row['catalog_one'] = (lv == 1 and sid not in unknown and not v['core']
                              and v['base'] < 35 and 0 < v['used'] < 100 and not appearances[sid])
        if sid in archive:
            row.update(points=round(v['base']*.10,1),gain=0.)
        if lv or sid in archive:rows.append(row)
        else:missing.append(row)
    rows.sort(key=lambda x:(-x['points'],x['no']))
    missing.sort(key=lambda x:(-x['first'],x['no']))
    complete=any('userSvt' in cache.get(k,{}) for k in ('updated','replaced')) and any('userSvtStorage' in cache.get(k,{}) for k in ('updated','replaced'))
    sums={k:round(sum(x['points'] for x in rows if x['rarity']==k),1) for k in range(6)}
    total=round(sum(sums.values()),1)
    collection=round(sum(x['points'] for x in rows if x['archived']),1)
    unrated=len({str(x.get("svtId")) for x in cards.values()} & pending)
    return dict(unrated=unrated,five_only=five_only,rows=rows,missing=missing,complete=complete,unknown=len(unknown),total=total,sums=sums,
                active=round(total-collection,1),collection=collection,archived=len(archive),catalog_one=sum(x["catalog_one"] for x in rows),
                region=region,stamp=datetime.fromtimestamp(cache['serverTime'],timezone(timedelta(hours=8))).strftime('%Y.%m.%d  %H:%M') if cache.get('serverTime') else '')

def render_html(report):
    rows=report['rows']
    visible=[x for x in rows if x['rarity']==5]
    missing=[x for x in report['missing'] if x['rarity']==5 and x['core']] if report['complete'] else []
    upgrades=sorted((x for x in visible if 0<x['lv']<5 and not x['estimated'] and x['gain']>0),key=lambda x:-x['gain'])[:3]
    with ZipFile(ROOT/'roster_faces.zip') as z:
        def face(x):
            k=x['sid']+'.png'
            if k not in z.namelist():return '<div class="fallback">'+escape(x['name'][:3])+'</div>'
            return '<img src="data:image/png;base64,'+b64encode(z.read(k)).decode()+'">'
        images={x['sid']:face(x) for x in visible+missing}
    def card(x):
        lv=x['lv'];curve=x['curve']
        value=f"{x['label']} {curve[lv-1]:g}%" if curve else "等级计分"
        flag='五宝' if lv==5 else f"升宝 +{x['gain']:.1f}"
        badge=f'{lv}宝'
        if x['archived']:badge,value,flag='历史','未见持有','收藏分'
        elif x['catalog_one']:badge='图鉴1宝'
        elif x['estimated']:badge,value,flag='? 宝','等级未知','首张保底'
        return f"""<article><div class="slot">{images[x['sid']]}<em>{badge}</em></div>
        <div class="line"><b>{x['points']:.1f}</b> <small>/ {x['base']:.1f}</small></div>
        <div>{value}</div><div class="cyan">{flag}</div></article>"""
    def feature(x):
        n=x['lv'];curve=x['curve']
        info=f"{n} → {n+1} 宝　{x['label']} {curve[n-1]:g}% → {curve[n]:g}%" if n and curve else f'{n} → {n+1} 宝　按等级计分'
        if not n:info=f"首张解锁 · 投稿采用 {x['used']:,} 次"
        return f"""<aside>{images[x['sid']]}<div><strong>{escape(x['name'])}</strong><br>{info}</div><b>+{x['gain']:.1f}</b></aside>"""
    def section(title,items):
        if not items:return ''
        return '<h2>'+title+'</h2><div class="features">'+''.join(map(feature,items))+'</div>'
    core=[x for x in rows if x['core'] and x['lv']]
    total=report['total']
    core_count=len(core)+len(missing)+sum(x['archived'] and x['core'] for x in rows)
    rarity=''.join(f'<div>{k} 星　{sum(x["rarity"]==k for x in rows)} 骑<b>{report["sums"][k]:,.1f}</b></div>' for k in range(5,-1,-1))
    region='国服' if report['region']=='CN' else '日服'
    five_only=report['five_only']
    notes=[]
    if report.get("unrated"):notes.append(f"另有 {report['unrated']} 骑暂无评分，未计入")
    if not report['complete']:notes.append('持有或保管室数据不全，仅统计已读取的从者')
    if report['unknown']:notes.append(f"宝具等级不明 {report['unknown']} 骑，按首张保底计分")
    frequent=sorted([x for x in visible if x['teams']],key=lambda x:-x['teams'])[:4]
    teamline='我的编队　'+'　·　'.join(escape(x['name'])+' × '+str(x['teams']) for x in frequent) if frequent else ''
    style= """<!doctype html><meta charset="utf-8"><style>
    *{box-sizing:border-box}body{margin:0;padding:46px;background:#100f19;color:#f5f2ff;font:22px/1.5 "Microsoft YaHei","Noto Sans CJK SC",sans-serif}
    header{background:linear-gradient(115deg,#34243c,#242238 65%,#183649);padding:32px 42px;border:2px solid #504263;border-radius:28px}
    h1,h2,p{margin:0}h1{font-size:52px;letter-spacing:3px}h2{font-size:31px;color:#ffdc82;margin:30px 0 14px}
    .top,.stats,aside{display:flex;align-items:center;justify-content:space-between}small,footer,.top{color:#c2bbd4}
    .stats{margin-top:20px}.stats>div{flex:1;border-left:3px solid #877392;padding-left:22px}
    .stats b{display:block;font-size:46px;line-height:1.22;color:#fff}.stats>div:first-child b,h1{color:#ffdc82}
    .features,.grid{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(465px,1fr))}aside,article{background:#211e30;border:2px solid #39334d;border-radius:16px}
    aside{font-size:19px;padding:15px;gap:12px;color:#cdc6e2}aside img,aside .fallback{width:76px;height:76px}aside div{flex:1}strong{display:inline-block;vertical-align:bottom;max-width:270px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:23px;color:white}
    aside b,.cyan{color:#65e4eb}aside b{font-size:27px}.grid{grid-template-columns:repeat(10,1fr);gap:8px}
    article{font-size:18px;text-align:center;color:#d2cbe4;padding:10px 0 9px}
    .slot{position:relative;margin:auto;width:108px}img,.fallback{display:block;border-radius:12px;width:108px;height:108px}
    .fallback{background:#39334d;display:grid;place-items:center}
    em{position:absolute;bottom:-3px;right:-5px;color:#18121d;background:#ffdc82;font:bold 19px/30px sans-serif;border-radius:8px;padding:0 6px}
    .line{margin-top:5px}.line b{color:white;font-size:29px}small{font-size:18px}footer{margin-top:28px;border-top:1px solid #433b55;padding-top:20px;font-size:21px;line-height:1.7}
    .hero{display:flex;justify-content:space-between;align-items:center;margin:16px 0}
    .hero b{font-size:82px;color:#ffdc82;line-height:1.1;letter-spacing:-2px}
    .hero p{font-size:24px;color:#d1ccdf}.hero span{color:#65e4eb;font-size:27px}
    .rarity{display:grid;grid-template-columns:repeat(6,1fr);gap:12px;margin:18px 0}
    .rarity div{padding:15px 24px;color:#c2bbd4;border-radius:16px;background:#241f33}
    .rarity b{display:block;font-size:32px;color:#fff}
    .rank{position:absolute;top:-6px;left:-6px;background:#282237;color:#fff;border-radius:7px;font:bold 18px/27px sans-serif;padding:0 7px}
    .medal{background:#ffdc82;color:#201628}.name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;width:134px;margin:5px auto 0}
    </style>"""
    if five_only:
        tiles=[]
        previous=None
        for i,x in enumerate(visible,1):
            if x['points']!=previous:rank=i
            previous=x['points']
            badge='? 宝' if x['estimated'] else f"{x['lv']}宝"
            tiles.append(f"""<article><div class="slot">{images[x['sid']]}<span class="rank {'medal' if rank<=3 else ''}">#{rank}</span><em>{badge}</em></div>
            <div class="name">{escape(x['name'])}</div><div class="line"><b>{x['points']:.1f}</b> <small>/ {x['base']:.1f}</small></div></article>""")
        return style+f"""<header><div class="top"><span>GREY　 /　 5★ RANKING</span><span>{region}　{report['stamp']}</span></div>
        <div class="hero"><div><h1>五星强度排行</h1><p>仅统计已持有的五星从者　·　共 {len(rows)} 骑</p></div><b><span>五星总评分　</span>{total:,.1f}</b></div></header>
        <h2>从者强度　<small>当前分 / 满宝分　·　同分并列</small></h2>
        <div class="grid">{''.join(tiles) or '<p style="grid-column:1/-1">本次未读取到已持有的五星从者。</p>'}</div>
        <footer>包含保管室，重复从者取最高宝具等级，最高五宝。周回参考分，数据来自 AppMedia 与 Atlas Academy。<br>{'　'.join(notes)}</footer>
        <div style="margin-top:28px;text-align:center;color:#aba1bf;font-size:20px;letter-spacing:4px">青石出品</div>"""
    return style+f"""<header><div class="top"><span>GREY　 /　 CHALDEA　 •　 POWER INDEX</span><span>{region}　 {report['stamp']}</span></div>
    <div class="hero"><div><h1>账号总评分</h1><p>持有 {report['active']:,.1f}　＋　历史收录 {report['collection']:,.1f}</p></div><b>{total:,.1f} <span>分</span></b></div>
    <div class="stats"><div>全星级计分<b>{len(rows)} 骑</b></div><div>图鉴一宝<b>{report['catalog_one']} 骑</b></div><div>核心辅助持有<b>{len(core)} / {core_count if report['complete'] else '—'}</b></div><div>五宝从者<b>{sum(x['lv']==5 for x in rows)} 骑</b></div></div></header>
    <div class="rarity">{rarity}</div>
    <p>{'　'.join(notes)}</p><p>{teamline}</p>"""+section('首张提升　·　未持有的核心辅助',missing)+section('升宝提升　·　按下一宝增分排序',upgrades)+"""
    <h2>从者强度　<span class="cyan">仅展示五星（5★）</span>　<small>当前分 / 基础满宝分　·　总分包含全部星级</small></h2><div class="grid">"""+(''.join(map(card,visible)) or '<p style="grid-column:1/-1">暂无可展示的五星从者，请核对当前账号。</p>')+"""</div>
    <footer>周回参考分　｜　AppMedia 日服投稿采用次数 48 分、覆盖关卡 24 分、技能组 28 分。国服另参考历史梦火榜，最多加 2 分，单骑封顶 100。<br>
    按本服 Atlas Academy 强化后主宝具、OC1 估算。核心辅助重首张，输出重倍率。重复从者取最高宝具等级，最多五宝。<br>
    首张占满宝分的 45%（输出）、80%（核心辅助）或 60%（其他）。无可比倍率时按等级递增。历史收录指已解锁但未读到持有记录，计 10%。<br>图鉴一宝（全星级估算）按实际一宝计分。仅计非核心、基础分低于 35、日服周回投稿采用 1～99 次且未出现在已读编队中的一宝。<br>缺少国服全服出场率和搜索量。综合分受持有数量影响，不代表实战伤害。</footer><div style="margin-top:28px;text-align:center;color:#aba1bf;font-size:20px;letter-spacing:4px">青石出品</div>"""
