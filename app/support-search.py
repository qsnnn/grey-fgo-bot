"""Read-only support search. Credentials and results live only in memory."""
import importlib.util,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def module(name,path):
 spec=importlib.util.spec_from_file_location(name,ROOT/path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
FR=module('support_friends','friend-export.py')
MASTER=json.loads((ROOT/'support-master.json').read_text(encoding='utf8'))

def equipment(ce,slot,changed=False,master=None):
 master=MASTER if master is None else master
 eid=str(ce.get('svtId','0'));equip=master['equips'].get(eid);limit=int(ce.get('limitCount',0))
 skills=[x for x in (equip or {}).get('skills',[]) if x['limit']<=limit];skill=max(skills,key=lambda x:x['limit']) if skills else None
 return {'slot':slot,'name':(equip or {}).get('name','未装备' if eid=='0' else '未知礼装 '+eid),'mlb':limit>=4,'percent':None if changed else skill['percent'] if skill else (0 if eid=='0' else None),'conditional':skill['conditional'] if skill else False,'detail':'冠位礼装效果已转换，实际效果待确认；不按原礼装效果计入筛选。' if changed else skill['detail'] if skill else ('未装备礼装' if eid=='0' else '尚无礼装效果数据')}

def relation_snapshot(root,uid):
 # Match by relationship identity, not the size of a shared player cache.
 cache=root['cache'];relations=cache.get('replaced',{}).get('tblFriend')
 if relations is None:return root
 wanted=set();unique={}
 for rel in relations:
  left,right=str(rel['userId']),str(rel['friendId'])
  if str(uid) not in (left,right):raise ValueError('好友关系不属于当前角色。')
  other=right if left==str(uid) else left
  if other in unique and unique[other]!=rel:raise ValueError('好友关系记录冲突，请稍后重试。')
  unique[other]=rel;wanted.add(other)
 players=cache.get('updated',{}).get('otherUserGame',cache.get('replaced',{}).get('otherUserGame',[]));matched={}
 for player in players:
  key=str(player['userId'])
  if key not in wanted:continue
  if key in matched and matched[key]!=player:raise ValueError('好友资料记录冲突，请稍后重试。')
  matched[key]=player
 missing=wanted-set(matched)
 if missing:raise ValueError('官方本次未返回 '+str(len(missing))+' 位关系成员的资料，请稍后重试；不是账号密码错误。')
 return {**root,'cache':{**cache,'replaced':{**cache.get('replaced',{}),'tblFriend':list(unique.values())},'updated':{**cache.get('updated',{}),'otherUserGame':list(matched.values())}}}

def report(root,uid,master=None,display_uid=None):
 master=MASTER if master is None else master
 root=relation_snapshot(root,uid)
 base=FR.friend_report(root,str(uid));friends={r[1]:r for r in base['friends']};rows=[];missing=[]
 cache=root['cache'];players=cache.get('updated',{}).get('otherUserGame',cache.get('replaced',{}).get('otherUserGame',[]))
 for p in players:
  code=str(p['friendCode'])
  if code not in friends:continue
  found=0
  for kind,field,deckfield in [('普通','userSvtLeaderHash','mainSupportDeckIds'),('活动','eventUserSvtLeaderHash','eventSupportDeckIds'),('冠位','userSvtGrandHash',None)]:
   decks={str(x) for x in p.get(deckfield,[])} if deckfield else set();seen=set()
   for leader in p.get(field,[]):
    if decks and str(leader.get('supportDeckId')) not in decks:continue
    sid=str(leader.get('svtId','0'))
    if sid=='0':continue
    identity=(str(leader.get('grandGraphId') if kind=='冠位' else leader.get('supportDeckId')),str(leader.get('classId')),str(leader.get('userSvtId')))
    if identity in seen:continue
    seen.add(identity);found+=1
    servant=master['servants'].get(sid,{})
    script=leader.get('script') or {}
    if isinstance(script,str):
     try:script=json.loads(script)
     except ValueError:script={}
    equips=[equipment(leader.get('equipTarget'+str(n)) or {},n,kind=='冠位' and n==2 and bool(script.get('equipTarget2SkillChange')),master) for n in (range(1,4) if kind=='冠位' else [1])]
    first=equips[0]
    rows.append({'name':friends[code][0],'uid':code,'kind':kind,'deck':str(leader.get('grandGraphId' if kind=='冠位' else 'supportDeckId','?')),'slot':str(leader.get('classId','?')),'servant':servant.get('name','未知从者 '+sid),'classId':servant.get('classId'),'className':servant.get('className','未知'),'level':str(leader.get('lv','?')),'equips':equips,'equip':first['name'],'mlb':first['mlb'],'percent':first['percent'],'conditional':first['conditional'],'detail':first['detail'],'lastLogin':friends[code][-2]})
  if not found:missing.append({'name':friends[code][0],'uid':code})
 return {'uid':str(display_uid or uid),'captureTime':base['capture_time'],'friendCount':len(friends),'rows':rows,'missing':missing,'complete':base['complete'],'masterSource':master['source']}

def query(credentials,challenge,cancelled=lambda:False):
 if credentials.get("server")=="jp":
  from support_jp import query_jp
  return query_jp(credentials,report,cancelled)
 import os,hashlib,time,sys
 from astrbot_plugin_food_fgo.platform_paths import exporter_source
 source=exporter_source();sys.path.insert(0,str(source/'src'))
 from fgo_local_exporter.game_profile import load_profile
 from astrbot_plugin_food_fgo.cn_password_client import PasswordGameClient
 progress=getattr(cancelled,"progress",lambda stage:None)
 class LoginReady(Exception):pass
 class Client(PasswordGameClient):
  diagnostic = None
  def _password_sdk_candidate(self,path,extra):
   progress("正在验证官方账号；如需验证码会自动显示")
   value=super()._password_sdk_candidate(path,extra)
   self.diagnostic={'code':str(value.get('code','')),'message':'PWD_INVALID' if (value.get('message') or value.get('server_message'))=='PWD_INVALID' else ''}
   return value
  def _game(self,path,params):
   result=super()._game(path,params)
   if params.get('key')=='toplogin':self.session_params=dict(params);self.login_root=result[0]
   return result
 profile=load_profile(Path(os.environ.get('FGO_PROTOCOL_FILE',source/'game-protocol.json')))
 if profile is None:raise ValueError('服务配置暂不可用，请稍后重试。')
 client=Client(profile,credentials['server']);user={};params={}
 try:
  progress("正在连接哔哩哔哩账号服务")
  user=client.authenticate_password(credentials['account'],credentials['password'],challenge_callback=challenge,canceled=cancelled)
  credentials.clear()
  def login_stage(name):
   labels={'game_handoff':'正在获取国服游戏登录授权','game_initialization':'正在建立游戏会话','fetching_statistics':'正在读取游戏角色数据'}
   if name=='filtering_statistics':raise LoginReady()
   progress(labels.get(name,'正在准备好友查询'))
  try:client.statistics(user,login_stage,cancelled)
  except LoginReady:pass
  root=client.login_root;uid=str(root['cache']['replaced']['userGame'][0]['friendCode']);params=dict(client.session_params)
  params['usk']=hashlib.md5((profile.session_prefix+str(root['response'][0]['usk'])).encode()).hexdigest();params['lastAccessTime']=str(int(time.time()))
  if cancelled():raise ValueError('查询已取消或过期。')
  progress('正在下载所有好友的助战数据')
  friend_data=FR.fetch_friend_response(client,params)
  progress('正在整理好友、冠位与礼装效果')
  return report(friend_data,uid)
 except Exception as error:
  from astrbot_plugin_food_fgo.login_errors import login_failure
  if hasattr(error,'code'):
   message=login_failure({'error':error.code,'sdk_diagnostic':client.diagnostic})['message'].replace('点击「重新授权所选账号」更新','重新填写后查询')
   raise ValueError(message) from None
  raise
 finally:credentials.clear();user.clear();params.clear()
