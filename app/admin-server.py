"""Loopback-only administrator console. Bearer key is never exposed in the HTML."""
import hmac
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import os
from urllib.parse import urlsplit, unquote
from astrbot_plugin_food_fgo.group_policy import GroupPolicy, seed_groups
from astrbot_plugin_food_fgo.policy_events import PolicyEvents

ROOT = Path(__file__).resolve().parent
DATA = ROOT/'data/astrbot/admin'

def admin_key(directory=DATA):
    directory.mkdir(parents=True,exist_ok=True)
    path = directory/'access-key.txt'
    if not path.exists():
        try:
            with path.open('x',encoding='ascii') as output: output.write(secrets.token_urlsafe(32))
        except FileExistsError: pass
    return path.read_text(encoding='ascii').strip()

def make_server(policy, key, address=('127.0.0.1',6194), public_origin=None,heartbeat=25):
    if public_origin:
        from astrbot_plugin_food_fgo.public_url import public_https_url
        if not public_https_url(public_origin) or urlsplit(public_origin).path not in ('','/'):
            raise ValueError('Configure a public HTTPS administrator origin')
        public_origin=public_origin.rstrip('/')
    events=PolicyEvents(policy.path)
    from astrbot_plugin_food_fgo.friend_reminders import FriendReminders
    reminders=FriendReminders(ROOT,policy)
    from astrbot_plugin_food_fgo.group_daily import DailyReports
    daily=DailyReports(ROOT,policy)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass  # Never log bearer keys or form bodies.
        def reply(self,code,body,mime='application/json; charset=utf-8'):
            raw = body.encode() if isinstance(body,str) else json.dumps(body,ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self' https://api.atlasacademy.io; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(raw)
        def valid_host(self):
            return self.headers.get('Host') in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
        def authorized(self):
            return hmac.compare_digest(self.headers.get('Authorization',''), 'Bearer '+key)
        def do_GET(self):
            if not self.valid_host(): return self.reply(403,{'error':'拒绝该来源'})
            path = urlsplit(self.path).path
            assets = {'/':('admin.html','text/html; charset=utf-8'),
                      '/admin.js':('admin.js','text/javascript; charset=utf-8'),
                      '/admin-sync.mjs':('admin-sync.mjs','text/javascript; charset=utf-8'),
                      '/friend-reminders-ui.mjs':('friend-reminders-ui.mjs','text/javascript; charset=utf-8'),
                      '/daily-ui.mjs':('daily-ui.mjs','text/javascript; charset=utf-8'),
                      '/admin.css':('admin.css','text/css; charset=utf-8')}
            if path in assets:
                name,mime=assets[path]
                return self.reply(200,(ROOT/'admin-ui'/name).read_text(encoding='utf-8'),mime)
            if not self.authorized(): return self.reply(401,{'error':'请输入管理员密钥'})
            if path == '/api/friend-reminders': return self.reply(200,{'accounts':[],'rules':[],'timezone':'Asia/Shanghai'})
            if path.startswith('/api/daily/'):
                group=unquote(path[len('/api/daily/'):])
                if not policy.group(group):return self.reply(404,{'error':'未知群'})
                return self.reply(200,daily.settings(group))
            if path == '/api/state': return self.reply(200,policy.snapshot())
            if path == '/api/events':
                self.send_response(200)
                self.send_header('Content-Type','text/event-stream; charset=utf-8')
                self.send_header('Cache-Control','no-store')
                self.send_header('X-Accel-Buffering','no')
                self.end_headers()
                version=events.version
                try:
                    while not events.stopped:
                        raw=json.dumps(policy.snapshot(),ensure_ascii=False,separators=(',',':'))
                        self.wfile.write(('event: state\ndata: '+raw+'\n\n').encode())
                        self.wfile.flush()
                        while not events.stopped:
                            latest=events.wait(version,heartbeat)
                            if latest!=version:
                                version=latest
                                break
                            if events.stopped: return
                            self.wfile.write(b': keepalive\n\n')
                            self.wfile.flush()
                except (OSError,ConnectionError): pass
                return
            return self.reply(404,{'error':'未找到'})
        def do_POST(self):
            if not self.valid_host() or not self.authorized(): return self.reply(403,{'error':'管理员验证失败'})
            origin = self.headers.get('Origin')
            if origin and origin not in {f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}',public_origin}:
                return self.reply(403,{'error':'拒绝跨站请求'})
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0 < size <= 32768 or self.headers.get('Content-Type') != 'application/json': raise ValueError('请求格式无效')
                value=json.loads(self.rfile.read(size))
                path=urlsplit(self.path).path
                if path in ('/api/bindings/find','/api/bindings/remove'):
                    from astrbot_plugin_food_fgo.account_book import AccountBook,admin_binding
                    if not isinstance(value,dict):raise ValueError('请求格式无效')
                    return self.reply(200,admin_binding(AccountBook(ROOT/'data/astrbot'),reminders,key,value,path.endswith('/remove')))
                if path == '/api/friend-reminders': return self.reply(200,reminders.save_scoped(value))
                if path == '/api/friend-reminders/lookup':
                    if set(value)!={'qq'}: raise ValueError('QQ查询参数无效')
                    return self.reply(200,reminders.lookup(value['qq']))
                if path == '/api/friend-reminders/test-mention':
                    import importlib.util
                    spec=importlib.util.spec_from_file_location('friend_reminder_runner',ROOT/'friend-reminder-runner.py')
                    runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
                    return self.reply(200,reminders.test_mention(value,runner.send_mention_test))
                if path == '/api/friend-reminders/preview':
                    if set(value)!={'id','qq'}: raise ValueError('预览参数无效')
                    reminders.require_qq_account(value['qq'],value['id'])
                    import importlib.util
                    spec=importlib.util.spec_from_file_location('friend_reminder_runner',ROOT/'friend-reminder-runner.py')
                    runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
                    return self.reply(200,reminders.preview(value['id'],runner.fetch_friends))
                if path.startswith('/api/daily/'):return self.reply(200,daily.configure(unquote(path[len('/api/daily/'):]),value))
                if path == '/api/limits': policy.update_limits(value)
                elif path.startswith('/api/groups/'): policy.update_group(unquote(path[len('/api/groups/'):]),value)
                else: return self.reply(404,{'error':'未找到'})
                return self.reply(200,{'saved':True})
            except (ValueError,TypeError,KeyError) as error: return self.reply(400,{'error':str(error) if isinstance(error,ValueError) else '配置无效或已被其他页面更新，请刷新后重试'})
    class Server(ThreadingHTTPServer):
        daemon_threads=True
        def server_close(self):
            events.close()
            super().server_close()
    try:
        return Server(address,Handler)
    except Exception:
        events.close()
        raise

if __name__ == '__main__':
    policy=GroupPolicy(ROOT/'data/astrbot/group-policy.sqlite')
    seed_groups(policy,ROOT)
    server=make_server(policy,admin_key(),(os.environ.get('ADMIN_BIND','127.0.0.1'),6194),os.environ.get('ADMIN_PUBLIC_ORIGIN'))
    print('Administrator console listening on 127.0.0.1:6194',flush=True)
    server.serve_forever()
