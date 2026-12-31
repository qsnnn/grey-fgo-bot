"""Local-only, append-only RollPig resource sync for the QQ bot."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import hashlib, json, re, time, urllib.request, os, tempfile, fcntl
from PIL import Image
from io import BytesIO

root=Path('/app/data/astrbot/runtime/data')
name='astrbot_plugin_qq_pig'
original=root/'plugins'/name/'resource'
cache=root/'plugin_data'/name/'expanded'
cache.mkdir(parents=True,exist_ok=True)
images=cache/'image'
images.mkdir(exist_ok=True)
catalog=cache/'pigs.json'
def check(ok,msg):
    if not ok: raise ValueError(msg)
def put(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name,path)
def fetch(url,meta=None):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url,timeout=15) as r:
                data=r.read(4194305)
            check(len(data)<=4194304,'file too large')
            if meta:
                check(len(data)==meta['size'] and hashlib.sha256(data).hexdigest()==meta['sha256'],'manifest mismatch')
            return data
        except Exception:
            if attempt==2:raise
            time.sleep(2**attempt)
def add_image(job):
    pid,url,meta=job
    dest=images/(pid+'.png')
    if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest()==meta['sha256']:
        return
    data=fetch(url,meta)
    with Image.open(BytesIO(data)) as im:
        check(im.width*im.height<=10000000 and im.format in ('PNG','JPEG','WEBP'),pid)
        im.load()
    put(dest,data)
def sync():
    base=json.loads((original/'pigs.json').read_bytes())
    rows=json.loads(catalog.read_bytes()) if catalog.exists() else base.copy()
    check(rows[:len(base)]==base and len(base)==96,'unexpected original catalog')
    seen={x['id'] for x in rows}
    check(len(seen)==len(rows),'duplicate ids')
    for entry in base:
        src=original/'image'/(entry['id']+'.png')
        dest=images/src.name
        if not dest.exists():put(dest,src.read_bytes())
        check(dest.read_bytes()==src.read_bytes(),'local image changed')
    new=[]; jobs=[]; releases={}
    for pack in ['rollpig','rollpig-pjsk']:
        url='https://pig.felislab.cc/resources/'+pack+'/'
        manifest=json.loads(fetch(url+'manifest.json'))
        check(manifest['schema_version']==1 and manifest['pig_json']['path']=='pig.json','unknown manifest')
        items=json.loads(fetch(url+'pig.json',manifest['pig_json']))
        metas={x['id']:x for x in manifest['images']}
        releases[pack]=[manifest['resource_version'],len(items)]
        check(len(items)==len({x['id'] for x in items}) and len(items)<=1500,'invalid pack')
        for row in items:
            pid=row['id']
            if pid in seen:continue
            check(re.fullmatch('[a-zA-Z0-9_-]{1,90}',pid) and metas[pid]['path']=='images/'+pid+'.png','bad image path')
            fields={k:row[k] for k in ('id','name','description','analysis')}
            check(all(isinstance(v,str) and v.strip() and len(v)<1500 for v in fields.values()),'invalid text '+pid)
            new.append(fields)
            seen.add(pid)
            jobs.append((pid,url+metas[pid]['path'],metas[pid]))
    check(len(seen)>=248,'incomplete initial sync')
    with ThreadPoolExecutor(5) as pool:list(pool.map(add_image,jobs))
    tiers=Counter(x['rarity'] for x in base)
    counts=Counter(x['rarity'] for x in rows)
    for i,row in enumerate(sorted(new,key=lambda x:hashlib.sha256(x['id'].encode()).digest()),len(rows)+1):
        tier=max(tiers,key=lambda t:tiers[t]*i/len(base)-counts[t])
        row['rarity']=tier
        counts[tier]+=1
    rows.extend(new)
    for row in rows:
        with Image.open(images/(row['id']+'.png')) as im: im.verify()
    if new or not catalog.exists():
        put(catalog,json.dumps(rows,ensure_ascii=False,indent=2).encode())
    print('verified',len(rows),'added',len(new),dict(counts),releases)
if __name__=='__main__':
    with (cache/'sync.lock').open('a') as lk:
        fcntl.flock(lk,fcntl.LOCK_EX|fcntl.LOCK_NB)
        sync()
