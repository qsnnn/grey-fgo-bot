"""Bounded in-memory task queue; only active network phases consume execution slots."""
from collections import deque
import hashlib,hmac,json,secrets,threading,time,zlib

class QueueFull(ValueError):pass
class DuplicateAccount(ValueError):pass
class TaskQueue:
 def __init__(self,query,workers=10,capacity=200):
  self.query=query;self.workers=workers;self.capacity=capacity;self.jobs={};self.waiting=deque();self.active=set();self.cv=threading.Condition(threading.RLock());self.secret=secrets.token_bytes(32);self.closed=False
  self.dispatcher=threading.Thread(target=self.dispatch,daemon=True,name='support-dispatch');self.dispatcher.start()
 def account_key(self,credentials):
  return hmac.new(self.secret,(credentials['server']+'\0'+credentials['account'].strip().casefold()).encode(),hashlib.sha256).hexdigest()
 def pending(self):return sum(j['status'] in ('queued','running','verification','resuming') for j in self.jobs.values())
 def expire(self):
  now=time.time()
  for token,j in list(self.jobs.items()):
   if j['expires']<=now:
    j['cancelled']=True;j['credentials'].clear();j['proof_event'].set();j['resume_event'].set();self.jobs.pop(token,None)
  self.waiting=deque(t for t in self.waiting if t in self.jobs and not self.jobs[t]['cancelled'])
 def submit(self,credentials):
  with self.cv:
   self.expire();key=self.account_key(credentials)
   if any(j['account_key']==key and j['status'] in ('queued','running','verification','resuming') for j in self.jobs.values()):raise DuplicateAccount('这个账号已有查询正在进行，请回到原查询页面查看或取消后重试。')
   if self.pending()>=self.capacity:raise QueueFull('当前排队任务已达到 200 个，请稍后再提交；已接收的任务会继续处理。')
   # Completed payloads are compressed; cap their count separately from pending work.
   done=[(t,j) for t,j in self.jobs.items() if j['status'] in ('complete','error','cancelled')]
   if len(done)>=200:
    for t,j in sorted(done,key=lambda x:x[1]['expires'])[:len(done)-199]:self.jobs.pop(t,None)
   token=secrets.token_urlsafe(32);self.jobs[token]={'status':'queued','expires':time.time()+3600,'created':time.time(),'account_key':key,'credentials':dict(credentials),'proof_event':threading.Event(),'resume_event':threading.Event(),'cancelled':False}
   credentials.clear();self.waiting.append(token);self.cv.notify_all();return token
 def snapshot(self,token):
  with self.cv:
   self.expire();j=self.jobs.get(token)
   if not j:return None
   out={k:j[k] for k in ('status','expires','challenge','message') if k in j};out['capacity']=self.capacity;out['active']=len(self.active);out['elapsed']=int(time.time()-j['created']);out['stage']=j.get('stage','');out['stageElapsed']=int(time.time()-j.get('stage_at',j['created']))
   if j['status'] in ('queued','resuming'):out['position']=list(self.waiting).index(token)+1 if token in self.waiting else 0
   payload=j.get('payload')
  if payload:out['result']=json.loads(zlib.decompress(payload))
  return out
 def verify(self,token,data):
  with self.cv:
   self.expire();j=self.jobs.get(token)
   if not j:raise ValueError('查询已过期，请重新开始。')
   ch=j.get('challenge',{});proof=data.get('proof')
   if j['status']!='verification' or data.get('id')!=ch.get('id') or time.time()>ch.get('expires',0) or j.get('proof'):raise ValueError('验证码已过期或已提交，请刷新状态。')
   if not isinstance(proof,dict) or set(proof)!={'challenge','validate','seccode'} or not all(isinstance(v,str) and 0<len(v)<=1024 and v.isascii() for v in proof.values()) or not proof['challenge'].startswith(ch['challenge']):raise ValueError('验证结果无效。')
   j['proof']=dict(proof);j['proof_event'].set()
 def cancel(self,token):
  with self.cv:
   j=self.jobs.get(token)
   if not j:return
   j.update(cancelled=True,status='cancelled',expires=time.time()+60);j['credentials'].clear();j['proof_event'].set();j['resume_event'].set();j.pop('payload',None);self.waiting=deque(t for t in self.waiting if t!=token);self.cv.notify_all()
 def dispatch(self):
  while True:
   with self.cv:
    if self.closed:return
    self.expire()
    if len(self.active)>=self.workers or not self.waiting:self.cv.wait(1);continue
    token=self.waiting.popleft();j=self.jobs[token];self.active.add(token)
    if j['status']=='resuming':j['status']='running';j['resume_event'].set()
    else:
     j.update(status='running',expires=time.time()+900)
     threading.Thread(target=self.run,args=(token,j),daemon=True,name='support-task').start()
 def run(self,token,j):
  credentials=j['credentials']
  def cancelled():return j['cancelled'] or time.time()>j['expires']
  def progress(stage):
   with self.cv:
    if j.get('stage')!=stage:j.update(stage=stage,stage_at=time.time())
  cancelled.progress=progress
  def challenge(parameters):
   with self.cv:
    if cancelled():raise ValueError('查询已取消或过期。')
    j.update(status='verification',challenge=dict(parameters,id=secrets.token_hex(16),expires=time.time()+180));j.pop('proof',None);j['proof_event'].clear();self.active.discard(token);self.cv.notify_all()
   if not j['proof_event'].wait(180):raise ValueError('官方验证码已过期，请重新查询。')
   with self.cv:
    if cancelled():raise ValueError('查询已取消或过期。')
    proof=j.pop('proof',None)
    if not proof:raise ValueError('验证结果无效。')
    j.pop('challenge',None);j['status']='resuming';j['resume_event'].clear()
    # Validated tickets have a short lifetime: resume ahead of fresh logins.
    self.waiting.appendleft(token);self.cv.notify_all()
   if not j['resume_event'].wait(max(0,j['expires']-time.time())) or cancelled():raise ValueError('查询已取消或过期。')
   return proof
  try:
   result=self.query(credentials,challenge,cancelled)
   if not cancelled():
    payload=zlib.compress(json.dumps(result,ensure_ascii=False).encode());del result
    with self.cv:
     if not cancelled():j.update(status='complete',payload=payload,expires=time.time()+900)
  except Exception as error:
   from astrbot_plugin_food_fgo.login_errors import login_failure
   message=str(error)[:500] if isinstance(error,ValueError) else login_failure({'error':getattr(error,'code','LOGIN_INTERRUPTED')})['message']
   with self.cv:
    if not cancelled():j.update(status='error',message=message,expires=time.time()+900)
  finally:
   credentials.clear()
   with self.cv:
    j.pop('challenge',None);j.pop('proof',None);self.active.discard(token);self.cv.notify_all()
 def close(self):
  with self.cv:
   self.closed=True
   for t in list(self.jobs):self.cancel(t)
   self.cv.notify_all()
