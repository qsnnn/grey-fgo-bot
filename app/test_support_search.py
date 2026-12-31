import importlib.util,json,unittest,copy,threading,urllib.request,urllib.error,time
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('web','support-web.py');web=importlib.util.module_from_spec(spec);spec.loader.exec_module(web)
def synthetic_snapshot():
 # Only generated identities and public game catalogue numbers.
 servants=web.search.MASTER['servants']
 ids=[next(k for k,v in servants.items() if v.get('classId')==c) for c in range(1,8)]
 ce={'svtId':9403520,'limitCount':4}
 slots=[dict(classId=c,svtId=sid,userSvtId=c,supportDeckId=1,equipTarget1=ce) for c,sid in enumerate(ids,1)]
 grand=dict(slots[0],grandGraphId=10001,equipTarget2=ce,equipTarget3=ce,script={'equipTarget2SkillChange':1})
 relations=[];players=[]
 for i in range(146):
  other=str(i+2)
  relations.append(dict(userId='100000000005',friendId=other,status=3))
  players.append(dict(userId=other,friendCode=str(200000000000+i),userName='示例'+other,userSvtLeaderHash=slots,userSvtGrandHash=[grand]))
 return {'response':[dict(resCode='00',nid='friend_top')],'cache':dict(serverTime=1700000000,replaced=dict(tblFriend=relations),updated=dict(otherUserGame=players))}

class SupportTests(unittest.TestCase):
 def test_synthetic_snapshot_and_effects(self):
  raw=synthetic_snapshot();report=web.search.report(raw,'100000000005');self.assertEqual(report['friendCount'],146);self.assertGreater(len(report['rows']),1000)
  self.assertTrue(any(r['classId']==6 and r['percent']==15 and '午茶时光' in r['equip'] for r in report['rows']))
  bad=copy.deepcopy(raw);bad['cache']['updated']['otherUserGame'].pop()
  with self.assertRaises(ValueError):web.search.report(bad,'100000000005')
 def test_relation_cache_extras_and_duplicates(self):
  raw=synthetic_snapshot()
  players=raw['cache']['updated']['otherUserGame'];extra=copy.deepcopy(players[0]);extra['userId']='unrelated';extra['friendCode']='999999999999';players.append(extra);players.append(copy.deepcopy(players[0]))
  result=web.search.report(raw,'100000000005');self.assertEqual(result['friendCount'],146);self.assertNotIn('999999999999',{r['uid'] for r in result['rows']})
  conflict=copy.deepcopy(players[0]);conflict['userName']='conflicting';players.append(conflict)
  with self.assertRaisesRegex(ValueError,'冲突'):web.search.report(raw,'100000000005')
 def test_grand_all_equipment_and_no_unsafe_conversion(self):
  raw=synthetic_snapshot();report=web.search.report(raw,'100000000005')
  grands=[r for r in report['rows'] if r['kind']=='冠位'];self.assertTrue(grands)
  self.assertTrue(all(len(r['equips'])==3 for r in grands))
  self.assertTrue(any(r['equips'][1]['percent'] is None and '已转换' in r['equips'][1]['detail'] for r in grands))
  self.assertTrue(any(r['equips'][2]['name']!='未装备' for r in grands))
  self.assertTrue({1,2,3,4,5,6,7}.issubset({r['classId'] for r in report['rows']}))
 def test_master_bond_rules(self):
  ce=web.search.MASTER['equips'];self.assertEqual([s['percent'] for s in ce['9403520']['skills']],[3,15]);self.assertEqual([s['percent'] for s in ce['9401970']['skills']],[2,10]);self.assertEqual(ce['9400970']['skills'][0]['percent'],0);self.assertTrue(ce['9407480']['skills'][1]['conditional'])
 def test_http_auth_and_verification(self):
  web.QUEUE.jobs.clear();web.RATES.clear();server=web.ThreadingHTTPServer(('127.0.0.1',0),web.Handler);threading.Thread(target=server.serve_forever,daemon=True).start();base='http://127.0.0.1:'+str(server.server_port)
  def request(path,data=None,token='',origin='https://192.0.2.1'):
   req=urllib.request.Request(base+'/supports/api/'+path,json.dumps(data).encode() if data is not None else None,headers={'Origin':origin,'Content-Type':'application/json','Authorization':'Bearer '+token})
   try:
    with urllib.request.urlopen(req) as r:return r.status,json.load(r)
   except urllib.error.HTTPError as e:return e.code,json.load(e)
  def query(credentials,callback,cancelled):
   assert credentials['password']=='test-only';proof=callback({'gt':'test','challenge':'abc'});assert proof['validate']=='proof';credentials.clear();return {'rows':[]}
  try:
   self.assertEqual(request('job',token='unknown')[0],404)
   self.assertEqual(request('start',{},origin='https://evil.test')[0],403)
   with patch.object(web.search,'query',query):
    status,j=request('start',{'account':'test','password':'test-only','server':'ios'});self.assertEqual(status,202);token=j['token']
    for _ in range(50):
     state=request('job',token=token)[1]
     if state['status']=='verification':break
     time.sleep(.01)
    self.assertNotIn('test-only',json.dumps(state));ch=state['challenge']
    self.assertEqual(request('verify',{'id':ch['id'],'proof':{'challenge':'wrong','validate':'proof','seccode':'x'}},token)[0],400)
    self.assertEqual(request('verify',{'id':ch['id'],'proof':{'challenge':'abc','validate':'proof','seccode':'x'}},token)[0],200)
    for _ in range(50):
     if request('job',token=token)[1]['status']=='complete':break
     time.sleep(.01)
    self.assertEqual(request('job',token=token)[1]['status'],'complete')
    self.assertEqual(request('job',token='other')[0],404)
    web.QUEUE.jobs[token]['expires']=0;self.assertEqual(request('job',token=token)[0],404)
  finally:server.shutdown();server.server_close()
if __name__=='__main__':unittest.main()
