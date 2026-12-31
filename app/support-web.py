"""Public support lookup HTTP layer. All jobs and secrets are transient."""
import base64,binascii
import json,time,threading,importlib.util,os
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from support_queue import TaskQueue,QueueFull,DuplicateAccount
ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('support_search',ROOT/'support-search.py');search=importlib.util.module_from_spec(spec);spec.loader.exec_module(search)
QUEUE=TaskQueue(lambda *args:search.query(*args),workers=10,capacity=200)
RATES={};LOCK=threading.Lock()
class Handler(BaseHTTPRequestHandler):
 def setup(self):
  super().setup();self.connection.settimeout(15)
 def log_message(self,*args):pass
 def reply(self,status,data,kind='application/json; charset=utf-8'):
  raw=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
  self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Length',str(len(raw)));self.end_headers()
  try:self.wfile.write(raw)
  except (OSError,TimeoutError):pass
 def token(self):return self.headers.get('Authorization','').removeprefix('Bearer ')
 def do_GET(self):
  if self.path in ('/supports','/supports/'):return self.reply(200,(ROOT/'support-page.html').read_bytes(),'text/html; charset=utf-8')
  if self.path=='/supports/api/job':
   state=QUEUE.snapshot(self.token())
   return self.reply(200,state) if state else self.reply(404,{'error':'查询已过期或服务已重启，请重新开始。'})
  self.reply(404,{'error':'未找到'})
 def do_POST(self):
  origin=self.headers.get('Origin','');expected=os.environ.get('SUPPORT_ORIGIN','https://192.0.2.1')
  if origin not in expected.split(','):return self.reply(403,{'error':'请从查询网页发起请求。'})
  try:
   length=int(self.headers.get('Content-Length','0'))
   if not 0<length<=8192 or self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError()
   data=json.loads(self.rfile.read(length))
   if not isinstance(data,dict):raise ValueError()
  except (ValueError,TypeError,OSError):return self.reply(400,{'error':'请求格式无效。'})
  if self.path=='/supports/api/start':
   if data.get('server')=='jp':
    try:
     if set(data)!={'server','file'} or not isinstance(data['file'],str):raise ValueError()
     from support_jp import decode_account
     keys=decode_account(base64.b64decode(data['file'],validate=True))
     data.clear();data={'server':'jp','account':keys['userId'],'jp':keys}
    except (ValueError,TypeError,binascii.Error):return self.reply(400,{'error':'日服账号文件无效，请上传从本人客户端提取的 54cc790bf952ea710ed7e8be08049531 文件。'})
   elif set(data)!={'account','password','server'} or data['server'] not in ('ios','android') or not all(isinstance(data[k],str) and 1<=len(data[k])<=256 for k in ('account','password')):return self.reply(400,{'error':'请填写账号密码并选择区服。'})
   ip=self.headers.get('X-Real-IP',self.client_address[0]);key=QUEUE.account_key(data)
   with LOCK:
    now=time.time()
    for k in list(RATES):
     RATES[k]=[t for t in RATES[k] if t>now-600]
     if not RATES[k]:del RATES[k]
    if len(RATES.get('ip:'+ip,[]))>=240 or len(RATES.get('account:'+key,[]))>=5:return self.reply(429,{'error':'同一账号短时间内提交过多，请查看原任务，或稍后重试。'})
    try:token=QUEUE.submit(data)
    except (QueueFull,DuplicateAccount) as e:return self.reply(429,{'error':str(e)})
    for k in ('ip:'+ip,'account:'+key):RATES.setdefault(k,[]).append(now)
   return self.reply(202,{'token':token})
  if self.path=='/supports/api/verify':
   try:QUEUE.verify(self.token(),data)
   except ValueError as e:return self.reply(400,{'error':str(e)})
   return self.reply(200,{'ok':True})
  if self.path=='/supports/api/cancel':QUEUE.cancel(self.token());return self.reply(200,{'ok':True})
  self.reply(404,{'error':'未找到'})
if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',6197),Handler).serve_forever()
