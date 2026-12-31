"""Month-scoped check-in cards from the existing official Bilibili collector."""
from contextlib import closing
import hashlib
import io
import json
import re
import sqlite3
import time
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

CHINA = timezone(timedelta(hours=8))
OFFICIAL = '233108841'
FILENAME = re.compile(r'^\d{4}-\d{2}-[a-f0-9]{16}\.png$')

def month_key(now=None):
    return datetime.fromtimestamp(time.time() if now is None else now, CHINA).strftime('%Y-%m')

def current_card(root, now=None):
    directory = Path(root)/'data/checkin-assets'
    try:
        data = json.loads((directory/'current.json').read_text(encoding='utf-8'))
        if data['month'] != month_key(now) or not FILENAME.fullmatch(data['file']): return None
        if not data['file'].startswith(data['month']+'-'): return None
        image = directory/data['file']
        if hashlib.sha256(image.read_bytes()).hexdigest() != data['sha256']: return None
        return image
    except (OSError, ValueError, KeyError, TypeError): return None

def candidate(post, now):
    if str(post.get('publisher',{}).get('key',{}).get('externalId')) != OFFICIAL: return None
    current = datetime.fromtimestamp(now, CHINA)
    start = current.replace(day=1,hour=0,minute=0,second=0,microsecond=0).timestamp()
    published = post.get('occurredAtEpochSeconds',0)
    if not isinstance(published,(int,float)) or not start-7*86400 <= published <= now+300: return None
    blocks = post.get('payload',{}).get('blocks',[])
    text = ''.join(n.get('text','') for b in blocks if b.get('type')=='TEXT' for n in b.get('content',{}).get('nodes',[]))
    text = re.sub(r'\s+','',unicodedata.normalize('NFKC',text))
    # Only a clearly month-labelled check-in announcement; general event posts
    # or a multi-image collection cannot identify the correct card reliably.
    if not re.search(rf'(?<!\d){current.month}月(?:份)?小程序签到|小程序(?<!\d){current.month}月(?:份)?签到',text): return None
    years = re.findall(r'(20\d{2})年',text)
    if years and any(int(y)!=current.year for y in years): return None
    images = [i.get('image',{}).get('uri') for b in blocks if b.get('type')=='IMAGE' for i in b.get('images',[])]
    images = list(dict.fromkeys(x for x in images if isinstance(x,str)))
    if len(images)!=1: return None
    post_id = str(post.get('key',{}).get('externalId',''))
    if not post_id.isdigit(): return None
    return {'image':images[0], 'source':'https://t.bilibili.com/'+post_id,'published':published}

def safe_image_url(url):
    u=urlparse(url)
    return u.scheme=='https' and not u.username and not u.password and u.port in (None,443) and bool(u.hostname) and (u.hostname=='hdslb.com' or u.hostname.endswith('.hdslb.com'))

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None

def fetch_image(url):
    if not safe_image_url(url): raise ValueError('untrusted image URL')
    opener=urllib.request.build_opener(NoRedirect())
    with opener.open(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=12) as response:
        data=response.read(8*1024*1024+1)
    if len(data)>8*1024*1024: raise ValueError('image too large')
    return data

def save_card(root, data, month, source):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as image:
        if image.width<300 or image.height<300 or image.width*image.height>12000000: raise ValueError('image dimensions')
        image.load()
        output=io.BytesIO();image.convert('RGB').save(output,format='PNG');data=output.getvalue()
    directory=Path(root)/'data/checkin-assets';directory.mkdir(parents=True,exist_ok=True)
    digest=hashlib.sha256(data).hexdigest();filename=month+'-'+digest[:16]+'.png'
    (directory/filename).write_bytes(data)
    manifest={'month':month,'file':filename,'sha256':digest,'source':source}
    temporary=directory/'current.json.tmp';temporary.write_text(json.dumps(manifest,ensure_ascii=False),encoding='utf-8');temporary.replace(directory/'current.json')
    return directory/filename

def ensure_current(root, now=None, fetcher=fetch_image):
    now=time.time() if now is None else now
    ready=current_card(root,now)
    if ready: return ready
    directory=Path(root)/'data/checkin-assets';directory.mkdir(parents=True,exist_ok=True)
    month=month_key(now)
    # Hourly bounded lookup, also a cross-process lease. No group messages here.
    with closing(sqlite3.connect(directory/'lookup.sqlite',timeout=10)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS lookup (month TEXT PRIMARY KEY, next_at REAL NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT next_at FROM lookup WHERE month=?',(month,)).fetchone()
        if row and row[0]>now:return None
        db.execute('INSERT INTO lookup VALUES (?,?) ON CONFLICT(month) DO UPDATE SET next_at=excluded.next_at',(month,now+3600))
    source=Path(root)/'data/bili-preview/windows-x64-jre/dynamic-bot/data/dynamic.db'
    try:
        with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as db:
            rows=db.execute("SELECT source_update_json FROM source_update_snapshot WHERE source_plugin='bilibili-publisher' AND event_type='dynamic.created' AND CAST(json_extract(source_update_json,'$.occurredAtEpochSeconds') AS INTEGER)>=? ORDER BY CAST(json_extract(source_update_json,'$.occurredAtEpochSeconds') AS INTEGER) DESC LIMIT 1000",(now-40*86400,)).fetchall()
        for raw, in rows:
            entry=candidate(json.loads(raw),now)
            if not entry:continue
            try:return save_card(root,fetcher(entry['image']),month,entry['source'])
            except (OSError,ValueError):continue
    except (OSError,ValueError,sqlite3.Error):pass
    return None
