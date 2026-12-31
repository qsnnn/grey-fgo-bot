#!/usr/bin/env python3
"""Monthly updater for qs-fgobot Chaldea + Atlas Academy data.

Updates:
  1. vendor/fgo-resources (via fgo-stat-exporter's ResourceManager inside qs-fgobot-bot-1)
  2. app/astrbot_plugin_food_fgo/bond-master.json (servants + classId + nonBondIds + jpOnly)
  3. app/astrbot_plugin_food_fgo/roster_faces.zip (downloads missing servant face PNGs)
  4. app/astrbot_plugin_food_fgo/material-master.json (skill upgrade material catalogue)

  5. Shared public capture catalogue for the bot and the website.

All Docker file-bind-mounted outputs are written in-place to preserve their inode.
"""
import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

RELEASE_ROOT = Path('/opt/qs-fgobot/current')
CONTAINER = 'qs-fgobot-bot-1'
USER_AGENT = 'qs-fgobot-chaldea-updater/1.0'
SPECIAL_PLAYABLE = {600710, 2501500, 1002100, 505700}
ATLAS_CN_BASIC = 'https://api.atlasacademy.io/export/CN/basic_servant.json'
ATLAS_JP_BASIC = 'https://api.atlasacademy.io/export/JP/basic_servant.json'
PNG_MAGIC = b'\x89PNG\r\n\x1a\n'


def fetch_bytes(url, *, retries=3, timeout=60):
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept-Encoding': 'gzip'})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if resp.headers.get('Content-Encoding', '').lower() == 'gzip':
                    raw = gzip.decompress(raw)
                return raw
        except Exception as err:
            last_err = err
            if attempt < retries:
                time.sleep(3 * attempt)
    raise RuntimeError(f'Failed to fetch {url}: {last_err}')


def fetch_json(url, *, retries=3, timeout=60):
    return json.loads(fetch_bytes(url, retries=retries, timeout=timeout).decode('utf-8'))


def write_inplace(target: Path, data: bytes, *, backup=True, backup_dir: Path = None):
    """Write bytes to target preserving its inode so Docker file bind mounts stay live."""
    if backup and target.exists():
        bpath = (backup_dir / (target.name + '.prev')) if backup_dir else target.with_name(target.name + '.prev')
        shutil.copy2(target, bpath)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(target, flags, 0o644)
    try:
        view = memoryview(data)
        written = 0
        while written < len(view):
            written += os.write(fd, view[written:])
        os.fsync(fd)
    finally:
        os.close(fd)


def _run_resource_manager_direct(resources_dir: Path):
    """Run fgo-stat-exporter's ResourceManager in-process with China-friendly mirrors."""
    import ssl
    from fgo_local_exporter.desktop_resources import ResourceManager
    from fgo_local_exporter.errors import ExportError
    from fgo_local_exporter.resource_catalog import PublicResourceClient, validate_url, _FILE_LIMIT

    raw_prefix = 'https://raw.githubusercontent.com/chaldea-center/chaldea-data/main/dist/'
    mirrors = [
        'https://data-cn.chaldea.center/',
        'https://cdn.jsdelivr.net/gh/chaldea-center/chaldea-data@main/dist/',
        raw_prefix,
    ]

    class MirrorClient(PublicResourceClient):
        def get(self, url, limit, *, progress=None, stop=None):
            validate_url(url)
            if not 0 < limit <= _FILE_LIMIT:
                raise ExportError('RESOURCE_MANIFEST_INVALID')
            candidates = [m + url[len(raw_prefix):] for m in mirrors] if url.startswith(raw_prefix) else [url]
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({}),
                urllib.request.HTTPSHandler(context=ssl.create_default_context()),
            )
            for target in candidates:
                for attempt in range(2):
                    try:
                        req = urllib.request.Request(
                            target,
                            headers={'User-Agent': 'FGOStatExporter/0.4', 'Accept-Encoding': 'gzip'},
                        )
                        with opener.open(req, timeout=90) as resp:
                            chunks, count = [], 0
                            is_gz = resp.headers.get('Content-Encoding', '').lower() == 'gzip'
                            while count <= limit:
                                if stop is not None and stop.is_set():
                                    raise ExportError('CANCELLED')
                                chunk = resp.read(65536)
                                if not chunk:
                                    raw = b''.join(chunks)
                                    if is_gz:
                                        raw = gzip.decompress(raw)
                                        if len(raw) > limit:
                                            raise ExportError('RESOURCE_DOWNLOAD_FAILED')
                                    return raw
                                chunks.append(chunk)
                                count += len(chunk)
                                if progress is not None:
                                    progress(count)
                            raise ExportError('RESOURCE_DOWNLOAD_FAILED')
                    except ExportError:
                        raise
                    except Exception:
                        time.sleep(2 * (attempt + 1))
            raise ExportError('RESOURCE_DOWNLOAD_FAILED')

    rm = ResourceManager(str(resources_dir))
    rm.client = MirrorClient()
    rm.restore_active()
    prev = rm.version
    rm.prepare(lambda _p: None, update=True)
    rm._thread.join()
    info = {
        'phase': rm.phase, 'error': rm.error, 'result': rm.result,
        'previous': prev, 'version': rm.version, 'repaired': rm.repaired,
    }
    if rm.phase != 'ready':
        raise RuntimeError(f'ResourceManager update failed: {info}')
    return info


def update_fgo_resources(release_root: Path, *, retries=2):
    """Run ResourceManager.prepare(update=True) inside the bot container using China-friendly mirrors."""
    code = r'''
import gzip, json, ssl, time, urllib.request
from fgo_local_exporter.desktop_resources import ResourceManager
from fgo_local_exporter.errors import ExportError
from fgo_local_exporter.resource_catalog import PublicResourceClient, validate_url, _FILE_LIMIT

RAW_PREFIX = "https://raw.githubusercontent.com/chaldea-center/chaldea-data/main/dist/"
MIRRORS = [
    "https://data-cn.chaldea.center/",
    "https://cdn.jsdelivr.net/gh/chaldea-center/chaldea-data@main/dist/",
    RAW_PREFIX,
]

class MirrorClient(PublicResourceClient):
    def get(self, url, limit, *, progress=None, stop=None):
        validate_url(url)
        if not 0 < limit <= _FILE_LIMIT:
            raise ExportError("RESOURCE_MANIFEST_INVALID")
        candidates = [m + url[len(RAW_PREFIX):] for m in MIRRORS] if url.startswith(RAW_PREFIX) else [url]
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=ssl.create_default_context()),
        )
        last_err = None
        for target in candidates:
            for attempt in range(2):
                try:
                    req = urllib.request.Request(target, headers={"User-Agent": "FGOStatExporter/0.4", "Accept-Encoding": "gzip"})
                    with opener.open(req, timeout=90) as resp:
                        chunks, count = [], 0
                        is_gz = resp.headers.get("Content-Encoding", "").lower() == "gzip"
                        while count <= limit:
                            if stop is not None and stop.is_set():
                                raise ExportError("CANCELLED")
                            chunk = resp.read(65536)
                            if not chunk:
                                raw = b"".join(chunks)
                                if is_gz:
                                    raw = gzip.decompress(raw)
                                    if len(raw) > limit:
                                        raise ExportError("RESOURCE_DOWNLOAD_FAILED")
                                return raw
                            chunks.append(chunk)
                            count += len(chunk)
                            if progress is not None:
                                progress(count)
                        raise ExportError("RESOURCE_DOWNLOAD_FAILED")
                except ExportError:
                    raise
                except Exception as err:
                    last_err = f"{target}: {err}"
                    time.sleep(2 * (attempt + 1))
        raise ExportError("RESOURCE_DOWNLOAD_FAILED")

rm = ResourceManager("/app/vendor/fgo-resources")
rm.client = MirrorClient()
rm.restore_active()
prev = rm.version
rm.prepare(lambda _p: None, update=True)
rm._thread.join()
print(json.dumps({
    "phase": rm.phase, "error": rm.error, "result": rm.result,
    "previous": prev, "version": rm.version, "repaired": rm.repaired,
}))
if rm.phase != "ready":
    raise SystemExit(2)
'''
    last_out = ''
    for attempt in range(1, retries + 1):
        proc = subprocess.run(
            ['docker', 'exec', '-u', '10001:10001', CONTAINER, '/opt/stat-venv/bin/python', '-c', code],
            capture_output=True, text=True, timeout=600,
        )
        last_out = (proc.stdout or '').strip()
        if proc.returncode == 0 and last_out:
            info = json.loads(last_out.splitlines()[-1])
            return info
        if attempt < retries:
            time.sleep(5 * attempt)
    raise RuntimeError(f'ResourceManager update failed: stdout={last_out!r} stderr={(proc.stderr or "")[:400]!r}')


def prune_old_resource_dirs(resources_dir: Path, *, keep=2):
    active_name = json.loads((resources_dir / 'active.json').read_text(encoding='utf-8'))['directory']
    dirs = [
        p for p in resources_dir.iterdir()
        if p.is_dir() and not p.is_symlink() and p.name.startswith('cn-')
    ]
    dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    kept = {active_name}
    for p in dirs:
        if p.name in kept:
            continue
        if len(kept) < keep:
            kept.add(p.name)
        else:
            shutil.rmtree(p, ignore_errors=True)


def active_data_dir(release_root: Path) -> Path:
    res = release_root / 'vendor/fgo-resources'
    directory = json.loads((res / 'active.json').read_text(encoding='utf-8'))['directory']
    return res / directory / 'data'


def build_bond_master(data_dir: Path, cn_basic: list, jp_basic: list) -> dict:
    def read(p):
        return json.loads(Path(p).read_text(encoding='utf-8'))

    mapping = {}
    for p in sorted(data_dir.glob('mappingData.*.json')):
        mapping.update(read(p))
    svt_names = mapping.get('svt_names', {})
    entity_names = mapping.get('entity_names', {})
    cn_by_id = {str(r['id']): r for r in cn_basic}
    jp_by_id = {str(r['id']): r for r in jp_basic}

    servants = {}
    for p in sorted(data_dir.glob('servants.*.json')):
        for row in read(p):
            sid, no = row['id'], row.get('collectionNo', 0)
            if no <= 0:
                continue
            if row.get('type', 'normal') not in ('normal', 'heroine') and sid not in SPECIAL_PLAYABLE:
                continue
            sid_s = str(sid)
            name = svt_names.get(row['name'], {}).get('CN') or row['name']
            class_id = row.get('classId') or (jp_by_id.get(sid_s, {}).get('classId'))
            servants[sid_s] = {
                'no': no,
                'name': name,
                'rarity': row.get('rarity', 0),
                'classId': class_id,
            }

    # Also include any brand-new playable JP servant present in Atlas JP before Chaldea catches up.
    for sid_s, row in jp_by_id.items():
        if sid_s in servants:
            continue
        sid, no = row['id'], row.get('collectionNo', 0)
        if no <= 0:
            continue
        if row.get('type', 'normal') not in ('normal', 'heroine') and sid not in SPECIAL_PLAYABLE:
            continue
        cn_name = cn_by_id.get(sid_s, {}).get('name')
        servants[sid_s] = {
            'no': no,
            'name': cn_name or svt_names.get(row['name'], {}).get('CN') or row['name'],
            'rarity': row.get('rarity', 0),
            'classId': row.get('classId'),
        }

    entities = read(data_dir / 'entities.json')
    entity_rows = entities if isinstance(entities, list) else list(entities.values())
    non_bond = {}
    for r in entity_rows:
        if r.get('type') == 'svtMaterialTd':
            n = r.get('name', '')
            non_bond[str(r['id'])] = {
                'type': 'svtMaterialTd',
                'name': svt_names.get(n, {}).get('CN') or entity_names.get(n, {}).get('CN') or n,
            }

    jp_only = sorted(sid_s for sid_s in servants if sid_s not in cn_by_id)
    version = read(data_dir / 'version.json')
    return {
        'source': 'https://github.com/chaldea-center/chaldea-data',
        'version': f"{version['utc'][:10]} · Chaldea/Atlas 自动更新",
        'servants': dict(sorted(servants.items(), key=lambda kv: kv[1]['no'])),
        'nonBondIds': non_bond,
        'jpOnly': jp_only,
    }


def build_material_master(data_dir: Path) -> dict:
    def read(name):
        return json.loads((data_dir / name).read_text(encoding='utf-8'))

    mapping = {}
    for p in sorted(data_dir.glob('mappingData.*.json')):
        mapping.update(read(p.name))

    def cn_name(value, category):
        return mapping.get(category, {}).get(value, {}).get('CN') or value

    servants = {}
    for p in sorted(data_dir.glob('servants.*.json')):
        for row in read(p.name):
            if row.get('collectionNo', 0) <= 0:
                continue
            if row.get('type', 'normal') not in ('normal', 'heroine') and row['id'] not in SPECIAL_PLAYABLE:
                continue
            servants[str(row['id'])] = {
                'no': row['collectionNo'],
                'name': cn_name(row['name'], 'svt_names'),
                'skillMaterials': row.get('skillMaterials', {}),
            }
    items = {str(r['id']): cn_name(r['name'], 'item_names') for r in read('items.json') if r.get('type') == 'skillLvUp'}
    items['1'] = 'QP'
    version = read('version.json')
    return {
        'source': 'https://github.com/chaldea-center/chaldea-data',
        'timestamp': version['timestamp'],
        'utc': version['utc'],
        'servants': servants,
        'items': items,
    }


def update_roster_faces(zip_path: Path, servants: dict, jp_basic: list, *, dry_run=False, backup_dir: Path = None) -> list:
    jp_face = {str(r['id']): r.get('face') for r in jp_basic if r.get('face')}
    with zipfile.ZipFile(zip_path, 'r') as zf:
        existing = set(zf.namelist())
    needed = [
        sid for sid, meta in servants.items()
        if int(meta['rarity']) in (4, 5) and f'{sid}.png' not in existing
    ]
    if not needed or dry_run:
        return needed

    downloaded = {}
    for sid in needed:
        url = jp_face.get(sid) or f'https://static.atlasacademy.io/JP/Faces/f_{sid}0.png'
        raw = fetch_bytes(url, retries=3, timeout=30)
        if not raw.startswith(PNG_MAGIC):
            raise RuntimeError(f'Downloaded face for {sid} from {url} is not a PNG')
        downloaded[f'{sid}.png'] = raw

    with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        with zipfile.ZipFile(zip_path, 'r') as zin, zipfile.ZipFile(tmp_path, 'w', compression=zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                zout.writestr(item, zin.read(item.filename))
            for name, raw in sorted(downloaded.items()):
                zout.writestr(name, raw)
        with zipfile.ZipFile(tmp_path, 'r') as zcheck:
            bad = zcheck.testzip()
            if bad is not None:
                raise RuntimeError(f'Corrupt zip entry after rebuild: {bad}')
        write_inplace(zip_path, tmp_path.read_bytes(), backup=True, backup_dir=backup_dir)
    finally:
        tmp_path.unlink(missing_ok=True)
    return needed


def encode(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()


def build_public(app, data_dir, bond, faces):
    """Only public master data. Preserve audited UP rotations and scores."""
    from fgo_stat_core.infrastructure.report_master import load_report_master
    root = app / 'sites/qsnnn-connect/strength'
    catalog = json.loads((root/'catalog.js').read_text('utf8').partition('=')[2].strip().rstrip(';'))
    scores = json.loads((app/'astrbot_plugin_food_fgo/strength-data.json').read_bytes())
    classes = {1:'剑',2:'弓',3:'枪',4:'骑',5:'术',6:'杀',7:'狂',8:'盾',9:'裁',10:'丑',
               11:'仇',23:'月',25:'降',28:'伪',33:'兽',38:'兽',40:'兽'}
    result = dict(schema=1,units={},pools={},report={},scores={},faces={},pendingScores={})
    extra = set(bond['servants'])-set(catalog['units'])
    for region in ('CN','JP'):
        master = load_report_master(data_dir,data_dir.parent/('atlas-'+region.lower()),region=region)
        if len(master.gachas)<1000 or len(master.servants)<350:
            raise ValueError('卡池或从者资料不完整，取消同步')
        if master.timestamp < catalog['report'][region]['version']:
            raise ValueError('资源版本早于现有卡池表，取消同步')
        old = catalog['pools'][region]
        patch = result['pools'][region] = {}
        for gid,g in master.gachas.items():
            key=str(gid)
            prev=old.get(key)
            kind=prev[0] if prev else 'unknown'
            if g.type==7 and kind not in ('bag','destiny','beast','starter'):
                kind='destiny' if any(t in g.name.lower() for t in ('命定召唤','命运召唤','命運召喚','destiny','デスティニー')) else 'bag'
            if g.type==3:
                kind='friend'
            # Old pool rows contain dummy opening dates, including 2000-01-01.
            opened=g.opened_at if g.opened_at >= (1475107200 if region=='CN' else 1438195200) else 0
            if not prev or kind!=prev[0] or not prev[2] or prev[0]=='unknown':
                entry=[kind,g.name if not prev or prev[0]=='unknown' else prev[1],
                       (prev and prev[2]) or opened,*(prev[3:] if prev else [[],False,False])]
                if entry!=prev:
                    patch[key]=entry
        live={s for s,v in master.servants.items() if v.playable and v.released and v.rarity==5}
        result['report'][region]=dict(
            eligible=sorted(s for s in live if s not in (800100,2801200) and
                master.servants[s].obtains is not None and not (master.servants[s].obtains & {'eventReward','clearReward','unavailable'})),
            pending=sorted(s for s,v in master.servants.items() if v.playable and not v.released and v.rarity==5),
            paid=sorted(k for k,v in master.gachas.items() if v.type==7),
            friend=sorted(k for k,v in master.gachas.items() if v.type==3),
            missing=sorted(int(k) for k in old if int(k) not in master.gachas),version=master.timestamp)
        # Only reuse an existing rating for the same servant. No invented scores.
        result['scores'][region]={}
        pending=result['pendingScores'][region]=[]
        for key,meta in bond['servants'].items():
            if region=='CN' and key in bond.get('jpOnly',[]):continue
            if key not in scores[region]:
                row=scores['JP'].get(key)
                if row and row['no']==meta['no']:
                    result['scores'][region][key]={**row,'name':meta['name']}
                else:
                    pending.append(int(key))
            if key in extra:
                servant=master.servants.get(int(key))
                limited=bool(servant and meta['rarity']==5 and servant.obtains=={'limited'})
                result['units'][key]=[meta['name'],classes.get(meta.get('classId'),'特殊'),meta['no'],limited,[]]
    if extra:
        import base64
        with zipfile.ZipFile(faces) as z:
            for sid in extra:
                if sid+'.png' in z.namelist():
                    result['faces'][sid]='data:image/png;base64,'+base64.b64encode(z.read(sid+'.png')).decode()
    return result


def publish(path, data):
    path.parent.mkdir(mode=0o755,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as t:
        t.write(data)
        t.flush()
        os.fsync(t.fileno())
    tmp=Path(t.name)
    try:
        tmp.chmod(0o644)
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def commit(files, public, payload, backup):
    previous={f:f.read_bytes() for f in files}
    changed=[]
    try:
        for f,b in files.items():
            if previous[f]==b:continue
            changed.append(f)
            write_inplace(f,b,backup_dir=backup)
            if f.read_bytes()!=b:raise RuntimeError('资料写入核对失败')
        publish(public,payload)
    except BaseException:
        for f in reversed(changed):
            write_inplace(f,previous[f],backup=False)
        raise


def run_update(args,release):
    app = release if args.in_container else release/'app'
    plugin_dir = app / 'astrbot_plugin_food_fgo'
    backup_dir = (release / 'data/astrbot/admin') if args.in_container else None
    resources=release/'vendor/fgo-resources'
    summary = {'dry_run':args.dry_run}
    if not (args.skip_resources or args.dry_run or args.public_only):
        summary['resources']=_run_resource_manager_direct(resources) if args.in_container else update_fgo_resources(release)
    else:
        summary['resources']={'skipped':True,'active':active_data_dir(release).parent.name}
    data_dir=active_data_dir(release)
    bond_path=plugin_dir/'bond-master.json'
    mat_path=plugin_dir/'material-master.json'
    face_path=plugin_dir/'roster_faces.zip'
    old=json.loads(bond_path.read_bytes())
    new=old
    mat=json.loads(mat_path.read_bytes())
    files={}
    added=[]
    with tempfile.TemporaryDirectory() as directory:
        faces=face_path
        if not args.public_only:
            cn,jp=fetch_json(ATLAS_CN_BASIC),fetch_json(ATLAS_JP_BASIC)
            new=build_bond_master(data_dir,cn,jp)
            mat=build_material_master(data_dir)
            if len(new['servants'])<400 or '800100' not in new['servants'] or len(cn)<400 or len(jp)<400:
                raise RuntimeError('图鉴基础数据不完整')
            if len(mat['servants'])<400 or len(mat['items'])<30:
                raise RuntimeError('素材基础数据不完整')
            files[bond_path]=encode(new)
            files[mat_path]=encode(mat)
            faces=Path(directory)/'roster_faces.zip'
            shutil.copyfile(face_path,faces)
            added=update_roster_faces(faces,new['servants'],jp,dry_run=args.dry_run)
            if added and not args.dry_run:files[face_path]=faces.read_bytes()
        bundle=build_public(app,data_dir,new,faces)
    payload=encode(bundle)
    if len(payload)>20_000_000:raise RuntimeError('公共资料过大，取消同步')
    summary['capture']={r:{'version':bundle['report'][r]['version'],'pool_updates':len(bundle['pools'][r]),
                          'unrated':len(bundle['pendingScores'][r])} for r in ('CN','JP')}
    summary['bond_master']={'version':new['version'],'servants':len(new['servants']),
        'added':sorted(set(new['servants'])-set(old['servants'])),'jp_only':len(new.get('jpOnly',[]))}
    summary['roster_faces_added']=added
    summary['material_master']={'utc':mat['utc'],'servants':len(mat['servants']),'items':len(mat['items'])}
    if not args.dry_run:
        commit(files,resources/'capture-public'/'catalog.json',payload,backup_dir)
    return summary


def main():
    import fcntl
    parser = argparse.ArgumentParser()
    parser.add_argument('--release-root', type=Path, default=None)
    parser.add_argument('--in-container', action='store_true')
    parser.add_argument('--skip-resources', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--public-only', action='store_true',help='Build shared public tables from installed data only')
    args=parser.parse_args()
    release=(args.release_root or (Path('/app') if args.in_container else RELEASE_ROOT)).resolve()
    if not args.in_container and release==RELEASE_ROOT.resolve():
        # Scheduled host updates use the same installed libraries and files as QQ.
        cmd=['docker','compose','exec','-T','bot','/opt/stat-venv/bin/python',
             '/app/linux/update_chaldea_data.py','--in-container']
        for flag in ('skip_resources','dry_run','public_only'):
            if getattr(args,flag): cmd.append('--'+flag.replace('_','-'))
        subprocess.run(cmd,cwd=release,check=True)
        return
    active=release/'vendor/fgo-resources/active.json'
    with (active.parent/'capture-update.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        before=active.read_bytes()
        try:
            result=run_update(args,release)
        except BaseException:
            if not args.dry_run and (not active.exists() or active.read_bytes()!=before):
                publish(active,before)
            raise
        if not args.dry_run and not args.public_only and not args.skip_resources:
            try:prune_old_resource_dirs(active.parent,keep=2)
            except OSError:pass
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
