"""Short-lived loopback page for the user's official SDK verification."""

import json
import secrets
import threading
import os
import time
import hashlib
import importlib.util
from pathlib import Path

class FreshVerificationChallengeRequired(Exception):
    """The server browser used this challenge; acquire a new one for the user."""
    def __init__(self, callback):
        self.callback = callback
        super().__init__('A fresh official challenge is required')

def relay_verification(parameters,notify,timeout):
    spec=importlib.util.spec_from_file_location('connect_common',Path(__file__).resolve().parents[1]/'connect-common.py')
    common=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)
    settings=common.config()
    origin=settings.get('public_origin')
    if not origin or not origin.startswith('https://'):
        from fgo_local_exporter.errors import ExportError
        raise ExportError('VERIFICATION_SITE_NOT_CONFIGURED')
    code=secrets.token_hex(32)[:32]
    digest=hashlib.sha256(code.encode()).hexdigest()
    identifier=secrets.token_hex(16)
    common.relay(settings,'session-challenge',{'hash':digest,'challenge':{
        'id':identifier,'parameters':parameters,'expires':int(time.time())+timeout}})
    notify({'kind':'verification_required','url':origin+'/connect#'+code})
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        result=common.relay(settings,'verification',{'hash':digest,'id':identifier})
        if result.get('result'):
            common.relay(settings,'finish',{'hash':digest,'status':'complete','message':'验证结果已提交，请回 QQ 查看本次操作结果。'})
            return result['result']
        time.sleep(1.5)
    from fgo_local_exporter.errors import ExportError
    raise ExportError('PASSWORD_VERIFICATION_REQUIRED')
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def request_verification(parameters, notify, timeout=180, automatic_attempts=2, manual_callback=None):
    if os.name!='nt':
        if manual_callback:
            return manual_callback(parameters)
        return relay_verification(parameters,notify,timeout)
    if manual_callback:
        return manual_callback(parameters)
    return request_loopback_verification(parameters,notify,timeout)


def request_loopback_verification(parameters, notify, timeout=180):
    from fgo_local_exporter.errors import ExportError

    token = secrets.token_urlsafe(32)
    path = '/' + token + '/'
    complete = threading.Event()
    result = {}
    origin = ''
    config = json.dumps(parameters).replace('<', '\\u003c')
    page = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="referrer" content="no-referrer"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FGO 官方账号验证</title><body>
<h2>FGO 官方账号验证</h2><p>请亲自完成下方验证。此页不接收账号或密码，完成后接口流程会继续。</p>
<p id="state">正在加载官方验证组件…</p>
<script src="https://static.geetest.com/static/js/gt.0.5.0.js"></script>
<script>
const parameters=PARAMETERS;
const state=document.getElementById('state');
if(typeof initGeetest!=='function') state.textContent='验证组件加载失败，请检查网络后刷新。';
else initGeetest({...parameters,offline:false,new_captcha:true,product:'bind',https:true},captcha=>{
 captcha.onReady(()=>{state.textContent='请完成官方验证。';captcha.verify();})
 .onError(()=>{state.textContent='验证加载失败，请刷新页面重试。';})
 .onSuccess(async()=>{
  const value=captcha.getValidate();
  if(!value){state.textContent='未收到验证结果，请重试。';return;}
  try {
   const response=await fetch(location.pathname,{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({challenge:value.geetest_challenge,validate:value.geetest_validate,seccode:value.geetest_seccode})});
   state.textContent=response.ok?'验证结果已提交，正在继续接口登录，请查看 QQ 回复。':'验证已过期，请重新发起。';
  }catch(_){state.textContent='本机验证连接已结束，请查看 QQ 回复。';}
 });
});
</script></body></html>'''.replace('PARAMETERS', config).encode('utf-8')

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def respond(self, status, body=b'', kind='text/plain; charset=utf-8'):
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def valid(self):
            return (self.path == path and self.headers.get('Host') == origin[7:]
                    and not complete.is_set())

        def do_GET(self):
            if not self.valid():
                self.respond(404)
                return
            self.respond(200, page, 'text/html; charset=utf-8')

        def do_POST(self):
            if not self.valid() or self.headers.get('Origin') != origin:
                self.respond(403)
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 1 <= length <= 4096:
                    raise ValueError
                value = json.loads(self.rfile.read(length))
                if (not isinstance(value, dict) or set(value) != {'challenge', 'validate', 'seccode'}
                        or not all(isinstance(v, str) and 1 <= len(v) <= 1024
                                   and v.isascii() and all(32 < ord(c) < 127 for c in v)
                                   for v in value.values())):
                    raise ValueError
                result.update(value)
                self.respond(200, b'OK')
                complete.set()
            except (ValueError, TypeError):
                self.respond(400)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    origin = 'http://127.0.0.1:' + str(server.server_port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        notify({'kind': 'verification_required', 'url': origin + path, 'expires_in': timeout})
        if not complete.wait(timeout):
            raise ExportError('PASSWORD_VERIFICATION_REQUIRED')
        return dict(result)
    finally:
        server.shutdown()
        server.server_close()
        result.clear()
