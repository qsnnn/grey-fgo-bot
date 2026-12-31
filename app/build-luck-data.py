from pathlib import Path
import sys,json,re,collections,zipfile
def load_db(src):
 lines=src.read_text('utf-8-sig').splitlines()
 for key in ['BOOK_DB','MATERIAL_DB','DRAW_POOLS','poolCatalog','servants','jpExtra','companionArt','portraitData']:
  l=next(l for l in lines if l.startswith('const '+key+'='))
  globals()[key]=json.JSONDecoder().raw_decode(l.split('=',1)[1])[0]
src=Path(sys.argv[1]);load_db(src)
servants.update(jpExtra['servants'])
units={**MATERIAL_DB['units']['CN'],**MATERIAL_DB['units']['JP']}
nos={r['no']:int(k) for k,r in units.items() if servants[k][1]==5}
out=Path('sites/qsnnn-connect/strength')
classes={1:'剑',2:'弓',3:'枪',4:'骑',5:'术',6:'杀',7:'狂',8:'盾',9:'裁',10:'丑',11:'仇',23:'月',25:'降',28:'伪',33:'兽',38:'兽',40:'兽'}
sv={k:[servants[k][0],classes.get(v['cls'],'特殊'),v['no'],BOOK_DB['obtain'].get(k)==['限定'] and servants[k][1]==5,v.get('aliases',[])] for k,v in units.items() if k in servants}
# Paired rotations keyed by collection number and region-specific banner offsets.
pairs=[
(12,[261,267],[]),(108,[272,274,276,278,1166,1168],[683,685]),(127,range(352,358),[]),(136,[373],[801]),(160,range(631,639),range(154,162)),((88,90),[767],[275]),((68,161),[778,1818],[286,1314]),((112,114),[815,819,820,1190,1193],[]),((51,114),[1864,1867,1870],[1360,1363,1366]),(196,[873,1220],[730]),((106,127),[897,900],[]),(142,[1205,1211],[]),(156,range(1335,1347),range(839,851)),(247,[1394],[905]),((237,51),[1492,1495],[985,988]),(112,[1496,1501,2034,2039],[996,1001]),(270,[1507,1511,1512,1514,1826,1827,1834,1835],[1322,1323,1330,1331]),(272,[1522,1525,1528],[1029,1032,1035]),(234,[1555,1558,1560],[1062,1065,1067]),(139,[1562,1565,1568],[]),((160,118),[1646,1649],[1006,1009]),(250,[1676,1677],[1189,1190]),((241,173),[1720,1723,1726],[1216,1219,1222]),((163,238),[1730,1733],[1226,1229]),((239,167),[1736,1739],[1232,1235]),(295,[1852,1856,1862],[1348,1352,1358]),(303,[1912,1913,1915,1917,1920,1921],[1408,1409,1411,1413,1416,1417]),(280,[1936,1939],[1432,1435]),(93,[1974],[1470]),(90,[2001,2007],[1497,1503]),(198,[2015,2018],[1511,1514]),(156,[2029,2031],[1525,1527]),((88,175),[2118,2121],[1625,1628]),(314,[2125,2126,2128,2129,2130,2131,2132,2133],[1633,1634,1636,1637,1638,1639,1640,1641]),((209,295),[2200,2204,2207],[1708,1712,1715]),((299,51),[2251,2254,2257],[]),((329,250),[2261],[1769,1772]),(198,[2270,2274],[1778,1782]),((234,215),[2278,2281,2284],[1786,1789,1792])]
multi={'CN':{},'JP':{}}
for group,cn,jp in pairs:
 for reg,ids in [('CN',[5000000+i for i in cn]),('JP',[50000001+10*i for i in jp])]:
  for i in ids:multi[reg][str(i)]=[nos[n] for n in (group if isinstance(group,tuple) else [group])]
for i in [*range(202,210),223,224,225]:multi['CN'][str(50000000+i)]=[nos[90 if i<210 else 93]]
# Confirmed multi-UP schedules (Mooncell 新年2017/新年2018/鬼乐百重塔,
# news.fate-go.jp/2017/45byr/ and /2018/{newyear2018,setsubun}/).
# Source DRAW_POOLS can omit even a single named UP, so track by region and exact id.
rotations = [
 ((153,12,91,108,136,51,70,142),[524],[124]),
 ((198,12,70,156,163),[883,891],[390,407]),
 ((51,112,114),[913,920,924],[411,418,422]),
 ((51,112),[914],[412]), ((112,114),[915],[413]), ((51,114),[916],[414]),
 ((51,114,62),[696],[206]),
]
for group,cn,jp in rotations:
 for region,ids in [('CN',[5000000+i for i in cn]),('JP',[50000001+10*i for i in jp])]:
  for gid in ids:multi[region][str(gid)]=[nos[n] for n in group]
multi['CN']['50000167']=[nos[n] for n in (12,84,85,51,70)]
# These titles identify a single limited SSR. Keep different classes separate.
single={
 'CN': {2392:127,2481:153,2724:334,2857:373,2858:292,2859:297,2860:86,
        2870:241,2871:238,2872:307,2882:314,2883:371,2884:309,2885:253},
 'JP': {119:136,415:51,416:112,417:114,420:112,421:114},
}
for region,by_offset in single.items():
 for offset,no in by_offset.items():
  gid=str(5000000+offset if region=='CN' else 50000001+10*offset)
  assert poolCatalog[region][gid][0]=='limited'
  multi[region][gid]=[nos[no]]
db={}
for reg in multi:
 db[reg]={}
 for k,(kind,title,*_) in poolCatalog[reg].items():
  start,sid,*_= [*DRAW_POOLS[reg].get(k,[0]),0]
  ids=multi[reg].get(k,[] if sid==-1 else [sid])
  db[reg][k]=[kind,title,start,[i for i in ids if sv.get(str(i),[0]*4)[3]],sid==-1 or len(ids)>1,bool(sid==-1 and not ids)]
 print(reg,len(db[reg]),sum(bool(v[3]) for v in db[reg].values()))
def write(name,obj):
 (out/(name+'.js')).write_text('globalThis.LUCK_'+name.upper()+'='+json.dumps(obj,ensure_ascii=False,separators=(',',':'))+';','utf8')
# The Chaldea report uses regional release/obtain metadata and raw pool types.
# Build its indexes separately from the estimated UP assignments.
from fgo_stat_core.infrastructure.report_master import load_report_master
resources=Path(sys.argv[2] if len(sys.argv)>2 else '../vendor/fgo-resources')
active=resources/json.loads((resources/'active.json').read_bytes())['directory']
def report_index(master):
 return dict(eligible=sorted(s for s,v in master.servants.items() if v.playable and v.released and v.rarity==5 and s not in [800100,2801200] and v.obtains is not None and not (v.obtains & {'eventReward','clearReward','unavailable'})),
             pending=sorted(s for s,v in master.servants.items() if v.playable and not v.released and v.rarity==5),
             paid=sorted(k for k,v in master.gachas.items() if v.type==7),
             friend=sorted(k for k,v in master.gachas.items() if v.type==3))
report={}
for region in ('CN','JP'):
 master=load_report_master(active/'data',active/('atlas-'+region.lower()),region=region)
 report[region]=report_index(master)
 report[region]['missing']=[int(k) for k in db[region] if int(k) not in master.gachas]
 report[region]['version']=master.timestamp
 for gid,g in master.gachas.items():
  if str(gid) not in db[region]:
   db[region][str(gid)]=[{3:'friend',7:'bag'}.get(g.type,'unknown'),g.name,g.opened_at,[],False,False]
# Solo SSR targets for the missing roster include permanent and story SSRs.
# Keep them separate from the limited-only luck and trace catalog.
soloExtras={}
for reg,entries in db.items():
 allowed=set(report[reg]['eligible']+report[reg]['pending'])
 soloExtras[reg]={}
 for gid,(kind,title,start,targets,dual,unknown) in entries.items():
  raw=DRAW_POOLS[reg].get(gid,[])
  if kind!='limited' or targets or dual or unknown or len(raw)<2:continue
  sid=raw[1]
  if sid in allowed and str(sid) in sv and not sv[str(sid)][3]:
   soloExtras[reg][gid]=sid
from historical_pickups import apply_cn_pickups
catalog=dict(units=sv,pools=db,report=report,soloExtras=soloExtras)
apply_cn_pickups(catalog)
write('catalog',catalog)
write('scores',json.loads(Path('astrbot_plugin_food_fgo/strength-data.json').read_bytes()))
imgs=dict(re.findall(r'id="img-([^"]+)">(data:image/webp;base64,[A-Za-z0-9+/=]+)</script>',src.read_text('utf8')))
faces={k:imgs[companionArt['p'+k+'-1']] for k in sv if companionArt.get('p'+k+'-1') in imgs}
print('faces',len(faces),'limited',sum(v[3] for v in sv.values()))
write('faces',faces)

# Produce a compact, account-independent sprite dictionary for the online UI.
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
 browser=pw.chromium.launch(**({'channel':'msedge'} if sys.platform=='win32' else {}))
 page=browser.new_page()
 page.route("**/*",lambda r:r.abort())
 page.add_script_tag(path=str(out/'faces.js'))
 thumbs=page.evaluate("""async () => {
 const c=document.createElement('canvas');c.width=c.height=84;
 const ctx=c.getContext('2d');ctx.imageSmoothingQuality="high";
 const result={};
 for(const [id,src] of Object.entries(LUCK_FACES)){
  const img=new Image();img.src=src;await img.decode();
  ctx.fillStyle='#171e32';ctx.fillRect(0,0,84,84);ctx.drawImage(img,0,0,84,84);
  result[id]=c.toDataURL('image/webp',.72);
 }
 return result;
}""")
 browser.close()
(out/'thumbs.js').write_text('globalThis.LUCK_FACES='+json.dumps(thumbs,separators=(',',':'))+';','utf8')

# Keep browser cache keys, exported reports and the standalone copy in sync.
from sync_capture import build, OFFLINE
build(False, OFFLINE)
