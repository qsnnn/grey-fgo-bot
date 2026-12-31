"""Ordinary skill 9/9/9 demand from the very same capture used for the report."""
from collections import Counter
from functools import lru_cache
from html import escape
import json
from pathlib import Path

@lru_cache(maxsize=1)
def load_master():
    return json.loads(Path(__file__).with_name('material-master.json').read_text(encoding='utf-8'))

def capture_tables(snapshot):
    result={}
    keys={'userGame':'userId','userItem':'itemId','userSvt':'id','userSvtStorage':'id'}
    for section in ('replaced','updated'):
        for table in keys:
            rows=snapshot.get('cache',{}).get(section,{}).get(table,[])
            dest=result.setdefault(table,{})
            for row in rows:dest[str(row[keys[table]])]=row
    return {k:list(v.values()) for k,v in result.items()}

def calculate_gap(snapshot,master=None):
    master=master or load_master();tables=capture_tables(snapshot)
    if not tables.get('userGame') or not tables.get('userSvt'):
        raise ValueError('素材统计缺少账号或从者数据')
    selected={}
    # The same best-copy ordering used by Chaldea; storage is included.
    for row in tables['userSvt']+tables.get('userSvtStorage',[]):
        sid=str(row['svtId']);servant=master['servants'].get(sid)
        if servant is None:
            # Regular playable IDs must not silently disappear when a new
            # servant is released. CE, EXP and enhancement cards are excluded.
            if 100000<=int(sid)<3000000:raise ValueError('素材资料库缺少新从者，请更新资料库')
            continue
        skills=tuple(int(row.get('skillLv'+str(i),1)) for i in (1,2,3))
        if any(not 1<=x<=10 for x in skills):raise ValueError('从者技能等级无效')
        rank=(int(row.get('lv',0)),sum(skills),-int(row.get('createdAt',0)),int(row['id']))
        no=str(servant['no'])
        if no not in selected or rank>selected[no][0]:selected[no]=(rank,servant,skills)
    demand=Counter();already=0
    for _,servant,skills in selected.values():
        already+=all(lv>=9 for lv in skills)
        for start in skills:
            for level in range(start,9):
                step=servant['skillMaterials'].get(str(level))
                if step is None:raise ValueError('素材资料库缺少技能消耗，请更新资料库')
                demand[1]+=int(step.get('qp',0))
                for item in step.get('items',[]):demand[int(item['itemId'])]+=int(item['amount'])
    inventory={int(row['itemId']):int(row['num']) for row in tables.get('userItem',[])}
    game=tables['userGame'][0]
    if game.get('qp') is not None:inventory[1]=int(game['qp'])
    rows=[]
    for sid in set(map(int,master['items']))|set(demand):
        need=demand[sid];own=inventory.get(sid,0)
        if own<0 or need<0:raise ValueError('素材数量无效')
        rows.append({'id':sid,'name':master['items'].get(str(sid),str(sid)),
                     'need':need,'owned':own,'gap':max(0,need-own)})
    rows.sort(key=lambda r:(r['id']!=1,-r['gap'],r['id']))
    return {'owned_types':len(selected),'already_999':already,'rows':rows,'master_version':master.get('utc','')}

def gap_html(report):
    number=lambda x:format(x,',')
    rows=''.join('<tr'+(' class="material-short"' if row['gap'] else '')+'>'+
                 f'<td>{escape(row["name"])}</td><td>{number(row["need"])}</td>'+
                 f'<td>{number(row["owned"])}</td><td>{number(row["gap"])}</td></tr>' for row in report['rows'])
    return f'''<section class="section material-report" id="material-report">
    <style>.material-report{{margin-top:38px}}.material-report .material-note{{font-size:19px;color:#58758a;line-height:1.8;margin:15px 0 20px}}
    .material-table{{width:100%;border-collapse:collapse;font-size:22px;font-variant-numeric:tabular-nums;border:1px solid #d2e8f2}}
    .material-table th{{background:#277b9f;color:white;padding:13px 18px;text-align:right;font-size:23px}}
    .material-table td{{padding:9px 18px;text-align:right;border-bottom:1px solid #d2e8f2}}
    .material-table th:first-child,.material-table td:first-child{{text-align:left;width:34%}}
    .material-table tr:nth-child(even){{background:#edf6fb}}.material-table .material-short td:last-child{{color:#c94c3c;font-weight:800}}
    .material-version{{font-size:15px;color:#7793a4;margin-top:12px}}</style>
    <div class="section-head"><div class="index">08</div><h2>全从者 9/9/9 · 素材缺口</h2><span class="en">SKILL MATERIAL PLAN</span></div>
    <p class="material-note">当前持有 {report['owned_types']} 种从者，{report['already_999']} 种已达 9/9/9。<br>
    包含保管室；每种从者按等级最高的主培养个体计算，重复个体不重复计费。<br>
    仅计三个普通技能从当前等级升至 9；已达 10 的技能保持 10。再临、追加技能、灵衣及圣杯不计入。<br>
    缺口＝需求－当前库存，最低为 0。列出全部普通技能素材；需求为 0 也保留。</p>
    <table class="material-table"><thead><tr><th>素材</th><th>需求</th><th>库存</th><th>缺口</th></tr></thead><tbody>{rows}</tbody></table>
    <p class="material-version">本次账号抓包快照 · 消耗资料：Chaldea / Atlas Academy · 资料版本 {escape(report['master_version'])}</p>
    </section>'''
