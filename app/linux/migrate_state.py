"""Export on the original Windows user; restore into an empty Linux state tree."""
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import zipfile
from contextlib import closing

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from astrbot_plugin_food_fgo.secret_store import seal_portable,open_portable,unprotect

PURPOSE='Linux migration archive'

def export(destination):
    if os.name!='nt': raise ValueError('Export must run under the original Windows user')
    spec=importlib.util.spec_from_file_location('backup',ROOT/'deployment-review/backup_state.py')
    backup=importlib.util.module_from_spec(spec);spec.loader.exec_module(backup)
    destination=Path(destination)
    destination.mkdir(parents=True,exist_ok=True)
    key_path=destination/'state.key'
    if key_path.exists(): key=key_path.read_bytes()
    else:
        key=secrets.token_bytes(32)
        with key_path.open('xb') as handle: handle.write(key)
    if len(key)!=32: raise ValueError('Invalid export key')
    manifest={'format':1,'source':'Windows staging snapshot; regenerate after final drain', 'files':[], 'bindings':0}
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as output:
        for label,path in sorted(backup.selected_files().items()):
            counts=None
            if path.suffix in {'.sqlite','.db'}: raw,counts=backup.sqlite_snapshot(path)
            else: raw=path.read_bytes()
            purpose='FGO account book' if label.startswith('data/astrbot/account-books/') and label.endswith('.bin') else (
                'FGO QQ binding' if label.startswith('data/astrbot/fgo-credentials/') and label.endswith('.bin') else (
                'FGO connect' if label.startswith('data/astrbot/connect/') and label.endswith('.bin') else None)
                )
            if purpose:
                plaintext=unprotect(raw,purpose)
                raw=seal_portable(plaintext,key,purpose)
                assert open_portable(raw,key,purpose)==plaintext
                if purpose=='FGO QQ binding': manifest['bindings']+=1
                plaintext=b''
            output.writestr(label,raw)
            entry={'path':label,'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
            if counts is not None: entry['tables']=counts
            manifest['files'].append(entry)
        output.writestr('migration-manifest.json',json.dumps(manifest,ensure_ascii=False))
    encrypted=seal_portable(archive.getvalue(),key,PURPOSE)
    assert open_portable(encrypted,key,PURPOSE)==archive.getvalue()
    target=destination/'linux-state.qsfgo.enc'
    temporary=target.with_suffix('.tmp')
    temporary.write_bytes(encrypted);temporary.replace(target)
    report={'format':1,'archive':target.name,'key_file':key_path.name,'sha256':hashlib.sha256(encrypted).hexdigest(),
            'bindings':manifest['bindings'],'files':len(manifest['files']),'roundtrip_verified':True,'source_state_modified':False}
    (destination/'state-manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report

def restore(archive,key_path,destination):
    destination=Path(destination).resolve()
    data=destination/'data'
    if data.exists() and any(data.iterdir()): raise ValueError('Destination data is not empty; restore into a fresh directory')
    key=Path(key_path).read_bytes()
    plaintext=open_portable(Path(archive).read_bytes(),key,PURPOSE)
    with zipfile.ZipFile(io.BytesIO(plaintext)) as source:
        manifest=json.loads(source.read('migration-manifest.json'))
        if manifest.get('format')!=1: raise ValueError('Unknown migration format')
        if set(source.namelist())!={row['path'] for row in manifest['files']}|{'migration-manifest.json'}: raise ValueError('Unexpected archive entries')
        # Validate every member before creating any files.
        contents=[]
        for entry in manifest['files']:
            name=entry['path']
            if '\\' in name or name.startswith('/') or ':' in name or '..' in Path(name).parts: raise ValueError('Unsafe archive path')
            raw=source.read(name)
            if hashlib.sha256(raw).hexdigest()!=entry['sha256'] or len(raw)!=entry['bytes']: raise ValueError('State integrity failure')
            if name.startswith('data/astrbot/fgo-credentials/'):
                record=json.loads(open_portable(raw,key,'FGO QQ binding'))
                if hashlib.sha256(record['member'].encode()).hexdigest()!=Path(name).stem: raise ValueError('Binding ownership mismatch')
                record.clear()
            if name.startswith('data/astrbot/account-books/'):
                record=json.loads(open_portable(raw,key,'FGO account book'))
                if hashlib.sha256(record['owner'].encode()).hexdigest()!=Path(name).stem:raise ValueError('Account catalogue ownership mismatch')
                record.clear()
            mapped=name
            if name=='fgo-exporter/source/game-protocol.json': mapped='data/protocol/game-protocol.json'
            elif not name.startswith('data/'): mapped='data/migration-original/'+name
            target=(destination/mapped).resolve()
            if not target.is_relative_to(data): raise ValueError('Unsafe destination')
            contents.append((target,raw,entry))
        for target,raw,entry in contents:
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(raw)
            if os.name!='nt': target.chmod(0o600)
            if 'tables' in entry:
                with closing(sqlite3.connect(target)) as db:
                    if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('SQLite integrity failure')
                    for table,count in entry['tables'].items():
                        name=table.replace('"','""')
                        if db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]!=count: raise ValueError('SQLite row count changed')
        (data/'migration-receipt.json').write_text(json.dumps({'restored_files':len(contents),'bindings':manifest['bindings'],
                     'sqlite_integrity_and_counts':'passed','production_enabled':False},indent=2))
    return {'files':len(contents),'bindings':manifest['bindings'],'production_enabled':False}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    commands=parser.add_subparsers(dest='command',required=True)
    commands.add_parser('export').add_argument('--output',type=Path,default=ROOT/'deployment-review/linux-private')
    rest=commands.add_parser('restore')
    rest.add_argument('--archive',type=Path,required=True);rest.add_argument('--key',type=Path,required=True)
    rest.add_argument('--destination',type=Path,required=True)
    arguments=parser.parse_args()
    result=export(arguments.output) if arguments.command=='export' else restore(arguments.archive,arguments.key,arguments.destination)
    print(json.dumps(result,ensure_ascii=False))
