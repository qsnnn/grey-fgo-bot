"""Local DPAPI state and authenticated transport for the public binding relay."""
import json
import os
import urllib.request
from pathlib import Path
from uuid import uuid4
from astrbot_plugin_food_fgo.secret_store import protect, unprotect

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/astrbot/connect'


def read_secret(path):
    return json.loads(unprotect(path.read_bytes(),'FGO connect'))


def write_secret(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, ensure_ascii=False).encode()
    blob = protect(raw, 'FGO connect')
    temporary = path.with_suffix('.' + uuid4().hex + '.tmp')
    temporary.write_bytes(blob)
    temporary.replace(path)


def config():
    value=read_secret(DATA / 'agent.bin')
    if os.environ.get('CONNECT_PUBLIC_ORIGIN'): value['public_origin']=os.environ['CONNECT_PUBLIC_ORIGIN'].rstrip('/')
    if os.environ.get('CONNECT_INTERNAL_ORIGIN'): value['origin']=os.environ['CONNECT_INTERNAL_ORIGIN'].rstrip('/')
    return value


def relay(settings, path, body):
    url = settings['origin'] + '/internal/' + path
    request = urllib.request.Request(url, json.dumps(body).encode(), {
        'Content-Type': 'application/json', 'Authorization': 'Bearer ' + settings['token'],
        'User-Agent': 'Mozilla/5.0 (compatible; QingshiFgoConnect/1.0)'})
    # A redirect must never forward the agent credential to another host.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_args, **_kwargs):
            raise RuntimeError('Unexpected relay redirect')
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(request, timeout=20) as response:
        return json.loads(response.read(32768))
