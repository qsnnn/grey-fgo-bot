"""Build compact CN display data from downloaded Atlas Academy exports."""
import json,re
from pathlib import Path
root=Path(__file__).resolve().parent
source=root/'data/support-search'
equip=json.loads((source/'nice_equip.json').read_bytes());svt=json.loads((source/'basic_svt.json').read_bytes())
out={'source':'https://api.atlasacademy.io/export/CN/','servants':{str(s['id']):{'name':s['name'],'classId':s.get('classId'),'className':s.get('className')} for s in svt},'equips':{}}
for e in equip:
 skills=[]
 for s in e.get('skills',[]):
  if s.get('num')!=1:continue
  detail=s.get('detail','');m=re.search(r'(?:牵绊|羁绊)点数(?:增加|提升)([\d.]+)%',detail);borrow=re.search(r'助战时(?:增加|提升)([\d.]+)%',detail)
  skills.append({'limit':s.get('condLimitCount',0),'detail':detail,'percent':float((borrow or m)[1]) if (borrow or m) else 0,'conditional':bool(m and re.search(r'[「『〔【]|职阶|属性',detail[:m.start()]))})
 out['equips'][str(e['id'])]={'name':e['name'],'skills':skills}
(root/'support-master.json').write_text(json.dumps(out,ensure_ascii=False),encoding='utf8')
