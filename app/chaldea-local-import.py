"""Import credential-free snapshots into local Chaldea; preserve original users."""
import collections
import copy
import csv
import datetime
import hashlib
import html
import json
from pathlib import Path
import uuid

HOME=Path.home()/'Chaldea'/'userdata'
SOURCE=HOME/'downloads/青石抓包'

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def tables(snapshot):
    result={}
    for section in ('replaced','updated'):
        for table,rows in snapshot['cache'].get(section,{}).items():
            # Login snapshots normally use replaced; updated may contain the
            # newer value for an existing item or collection record.
            key={'userItem':'itemId','userSvtCollection':'svtId','userGame':'userId'}.get(table,'id')
            merged={str(row.get(key,i)):row for i,row in enumerate(result.get(table,[]))}
            for i,row in enumerate(rows):merged[str(row.get(key,i))]=row
            result[table]=list(merged.values())
    return result

def load_master():
    data=HOME/'game';svts={};ces={}
    for f in data.glob('servants.*.json'):
        svts.update({int(x['id']):x for x in read(f)})
    supplement=Path('data/reference/chaldea/jp-2501700.json')
    if supplement.exists():
        item=read(supplement);svts.setdefault(int(item['id']),item)
    for f in data.glob('craftEssences.*.json'):
        ces.update({int(x['id']):x for x in read(f)})
    return svts,ces,{int(x['id']):x for x in read(data/'commandCodes.json')},read(data/'mappingData.3.json'),{int(x['id']):x for x in read(data/'items.json')}

def costs(master,current,target):
    result=collections.Counter()
    for start,end in zip(current['skills'],target['skills']):
        for level in range(start,end):
            step=master.get('skillMaterials',{}).get(str(level))
            if step is None:raise ValueError(f'Missing skill cost {master["id"]}/{level}')
            result[1]+=int(step.get('qp',0))
            for x in step.get('items',[]):result[int(x['itemId'])]+=int(x['amount'])
    for level in range(current['ascension'],target['ascension']):
        step=master.get('ascensionMaterials',{}).get(str(level))
        if step is None:raise ValueError(f'Missing ascension cost {master["id"]}/{level}')
        result[1]+=int(step.get('qp',0))
        for x in step.get('items',[]):result[int(x['itemId'])]+=int(x['amount'])
    return result

def make_user(snapshot,label,server,masters):
    svts,ces,ccs,mapping,item_master=masters;t=tables(snapshot);game=t['userGame'][0];uid=str(game['friendCode'])
    user={'id':'qs-sync-'+uid,'name':f'{label} · {uid}','isGirl':True,'region':'jp' if server=='jp' else 'cn',
          'dupServantMapping':{},'servants':{},'classBoards':{},'plans':[], 'sameEventPlan':False,'curSvtPlanNo':0,
          'items':{str(x['itemId']):int(x['num']) for x in t.get('userItem',[])},'itemsLeft':{},'craftEssences':{},
          'cmdCodes':{},'mysticCodes':{str(x['equipId']):int(x['lv']) for x in t.get('userEquip',[])},
          'summons':[],'myRoomMusic':[],'lastImportId':uid}
    user['items']['1']=int(game.get('qp',user['items'].get('1',0)))
    groups=collections.defaultdict(list)
    allcards=t.get('userSvt',[])+t.get('userSvtStorage',[])
    for row in allcards:
        mid=int(row['svtId']);m=svts.get(mid)
        if m and int(m.get('collectionNo',0))>0 and m.get('type','normal') in ('normal','heroine'):groups[mid].append(row)
    collection={int(x['svtId']):x for x in t.get('userSvtCollection',[])}
    append={str(x['userSvtId']):x for x in t.get('userSvtAppendPassiveSkillLv',[])}
    unlocked={int(x['svtId']):x['unlockNums'] for x in t.get('userSvtAppendPassiveSkill',[])}
    grand={str(x['userSvtId']) for x in t.get('userSvtGrand',[])}
    main={};details=[];skill_total=collections.Counter();asc_total=collections.Counter()
    for mid,rows in groups.items():
        m=svts[mid];no=str(m['collectionNo']);col=collection.get(mid,{})
        rows.sort(key=lambda x:(int(x.get('lv',0)),sum(int(x.get('skillLv'+str(i),1)) for i in (1,2,3)),-int(x.get('createdAt',0)),int(x['id'])),reverse=True)
        for i,row in enumerate(rows):
            key=no if i==0 else str(row['id'])
            if i:user['dupServantMapping'][key]=int(no)
            skill=[max(1,int(row.get('skillLv'+str(n),1))) for n in (1,2,3)]
            cur={'favorite':True,'ascension':min(4,int(row.get('limitCount',0))),'skills':skill,'appendSkills':[0]*5,
                 'costumes':{str(cid):1 for cid,info in m.get('profile',{}).get('costume',{}).items() if int(info['id']) in [int(v) for v in col.get('costumeIds',[])]},'grail':int(row.get('exceedCount',0)),
                 'fouHp3':min(20,int(row.get('adjustHp',0))//5),'fouAtk3':min(20,int(row.get('adjustAtk',0))//5),
                 'fouHp':max(0,(int(row.get('adjustHp',0))-100)//2),'fouAtk':max(0,(int(row.get('adjustAtk',0))-100)//2),
                 'fouHp5':max(0,(int(row.get('adjustHp',0))-200)//10),'fouAtk5':max(0,(int(row.get('adjustAtk',0))-200)//10),
                 'bondLimit':10+int(col.get('friendshipExceedCount',0)),'npLv':max(1,int(row.get('treasureDeviceLv1',1)))}
            ap=append.get(str(row['id']),{})
            for n in unlocked.get(mid,[]):
                index=int(n)-100
                if 0<=index<5:cur['appendSkills'][index]=1
            for n,lv in zip(ap.get('appendPassiveSkillNums',[]),ap.get('appendPassiveSkillLvs',[])):
                index=int(n)-100
                if 0<=index<5:cur['appendSkills'][index]=int(lv)
            user['servants'][key]={'cur':cur,'priority':1,'bond':int(col.get('friendshipRank',0)),
                                    'equipCmdCodes':[None]*5,'cmdCardStrengthen':None,'grandSvt':str(row['id']) in grand}
            if i==0:main[no]=(m,cur,row)
    for x in t.get('userSvtCoin',[]):
        m=svts.get(int(x['svtId']),{});item=m.get('coin',{}).get('item',{}).get('id')
        if item:user['items'][str(item)]=int(x['num'])
    for x in t.get('userClassBoardSquare',[]):
        user['classBoards'][str(x['classBoardBaseId'])]={'unlockedSquares':x.get('classBoardUnlockSquareIds',[]),'enhancedSquares':x.get('classBoardSquareIds',[])}
    ce_groups=collections.defaultdict(list)
    for x in allcards:ce_groups[int(x['svtId'])].append(x)
    for mid,col in collection.items():
        ce=ces.get(mid)
        if not ce:continue
        owned=ce_groups.get(mid,[]);best=max(owned,key=lambda x:(int(x.get('limitCount',0)),int(x.get('lv',1))),default={})
        user['craftEssences'][str(ce['collectionNo'])]={'status':int(col.get('status',0)),'lv':int(best.get('lv',1)),'limitCount':int(best.get('limitCount',0))}
    counts=collections.Counter(int(x['commandCodeId']) for x in t.get('userCommandCode',[]))
    for mid,num in counts.items():
        if mid in ccs:user['cmdCodes'][str(ccs[mid]['collectionNo'])]={'status':2,'count':num}
    cc_ids={str(x['id']):int(x['commandCodeId']) for x in t.get('userCommandCode',[])}
    for x in t.get('userSvtCommandCode',[]):
        m=svts.get(int(x['svtId']),{});status=user['servants'].get(str(m.get('collectionNo')))
        if status:status['equipCmdCodes']=[ccs.get(cc_ids.get(str(v)),{}).get('collectionNo') for v in x.get('userCommandCodeIds',[])][:5]
    for x in t.get('userSvtCommandCard',[]):
        m=svts.get(int(x['svtId']),{});status=user['servants'].get(str(m.get('collectionNo')))
        if status:status['cmdCardStrengthen']=[int(v)//20 for v in x.get('commandCardParam',[])][:5]
    def plan(title):return {'title':title,'servants':{},'limitEvents':{},'mainStories':{},'tickets':{},'classBoards':{},'recipes':{}}
    skills_plan=plan('全从者999 · 仅普通技能');full_plan=plan('全从者999 · 含最终再临')
    for key,(m,cur,row) in main.items():
        target=copy.deepcopy(cur);target['skills']=[max(v,9) for v in cur['skills']]
        full=copy.deepcopy(target);full['ascension']=4
        skills_plan['servants'][key]=target;full_plan['servants'][key]=full
        skill=costs(m,cur,target);asc=costs(m,target,full);skill_total.update(skill);asc_total.update(asc)
        name=mapping.get('svt_names',{}).get(m['name'],{}).get('CN',m['name'])
        details.append({'no':int(key),'name':name,'current':cur['skills'],'target':target['skills'],'ascension':cur['ascension'],
                        'skill_costs':dict(skill),'ascension_costs':dict(asc),'lv':int(row.get('lv',1))})
    user['plans']=[skills_plan,full_plan]+[plan('') for _ in range(3)]
    mats=[]
    for mid in set(skill_total)|set(asc_total):
        name='QP' if mid==1 else item_master.get(mid,{}).get('name',str(mid));name=mapping.get('item_names',{}).get(name,{}).get('CN',name)
        own=user['items'].get(str(mid),0);need=skill_total[mid];extra=asc_total[mid]
        mats.append({'item_id':mid,'name':name,'owned':own,'skill_need':need,'skill_gap':max(0,need-own),'ascension_need':extra,'total_need':need+extra,'total_gap':max(0,need+extra-own)})
    mats.sort(key=lambda x:(x['item_id']==1,-x['total_gap'],x['item_id']))
    return user,{'label':label,'uid':uid,'server':server,'owned_types':len(main),'owned_copies':sum(map(len,groups.values())),
                 'already_999':sum(all(x>=9 for x in d['current']) for d in details),'materials':mats,'servants':details,
                 'snapshot_tables':{k:len(v) for k,v in t.items()}}

def write_reports(report,out):
    out.mkdir(parents=True,exist_ok=True);(out/'素材缺口.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    with (out/'999素材缺口.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['素材','库存','技能999需求','技能999缺口','再临额外需求','再临+999总需求','再临+999总缺口'])
        for x in report['materials']:w.writerow([x[k] for k in ('name','owned','skill_need','skill_gap','ascension_need','total_need','total_gap')])
    with (out/'全从者技能.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['图鉴编号','从者','等级','再临','当前技能','目标技能'])
        for x in sorted(report['servants'],key=lambda x:x['no']):w.writerow([x['no'],x['name'],x['lv'],x['ascension'],'/'.join(map(str,x['current'])),'/'.join(map(str,x['target']))])
    h=lambda s:html.escape(str(s));rows=''.join('<tr>'+''.join(f'<td>{h(x[k])}</td>' for k in ('name','owned','skill_need','skill_gap','ascension_need','total_gap'))+'</tr>' for x in report['materials'])
    body=f'''<!doctype html><meta charset="utf-8"><title>{h(report['label'])} · 全从者999素材缺口</title><style>body{{font:17px system-ui;background:#101827;color:#e5edf7;max-width:1150px;margin:40px auto;padding:20px}}table{{width:100%;border-collapse:collapse}}td,th{{padding:12px;border-bottom:1px solid #344356;text-align:right}}td:first-child,th:first-child{{text-align:left}}th{{position:sticky;top:0;background:#1d2c41}}p{{line-height:1.8;color:#b9c9dd}}</style><h1>{h(report['label'])} · 全从者999</h1><p>UID {h(report['uid'])} · 当前持有 {report['owned_types']} 种从者，其中 {report['already_999']} 种已达999。<br>每种从者选等级最高的主培养个体；含保管室，重复个体不重复计费。普通技能已达10的不降级；追加、灵衣、圣杯不计入目标。<br>技能缺口与「最终再临+999」缺口分别扣除当前库存，不能将两个缺口相加。数据是本次抓包快照，不会自动随游戏变化。</p><table><thead><tr><th>素材</th><th>库存</th><th>技能需求</th><th>技能缺口</th><th>再临额外需求</th><th>再临+999缺口</th></tr></thead><tbody>{rows}</tbody></table>'''
    (out/'打开查看999素材缺口.html').write_text(body,encoding='utf-8')

def main():
    path=HOME/'user/userdata.json';old=path.read_bytes();data=json.loads(old);masters=load_master();reports=[]
    for key,label,server in [('cn1','国服1','ios'),('jp1','日服1','jp')]:
        user,report=make_user(read(SOURCE/(key+'.statistics.json')),label,server,masters)
        existing=next((i for i,u in enumerate(data['users']) if u['id']==user['id']),None)
        if existing is None:data['users'].append(user)
        else:data['users'][existing]=user
        write_reports(report,SOURCE/label);reports.append({k:v for k,v in report.items() if k not in ('materials','servants')})
    assert path.read_bytes()==old,'Chaldea changed during import; no file written'
    backup=HOME/'backup'/('青石导入前-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'));backup.mkdir(parents=True)
    (backup/'userdata.json').write_bytes(old)
    original=json.loads(old)
    for u in original['users']:assert next(x for x in data['users'] if x['id']==u['id'])==u
    temp=path.with_suffix('.qs-import.tmp');temp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');temp.replace(path)
    audit={'backup':str(backup),'original_sha256':hashlib.sha256(old).hexdigest(),'original_users_preserved':True,'accounts':reports}
    (SOURCE/'导入记录.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(audit,ensure_ascii=False))

if __name__=='__main__':main()
