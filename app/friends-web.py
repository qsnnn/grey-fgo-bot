"""Static friend page only. QQ authorization is handled by binding-web."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        if self.path not in ('/friends','/friends/'):self.send_error(404);return
        raw=Path(__file__).with_name('friends-page.html').read_bytes()
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers();self.wfile.write(raw)
    def do_POST(self):self.send_error(404)
if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',6196),Handler).serve_forever()
