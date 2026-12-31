"""Adapt paths in the restored copy, preserving database rows and bindings."""
import json
import os
from pathlib import Path
import sqlite3
import sys
from contextlib import closing
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from linux.launch import replace_paths

def transform(value):
    if isinstance(value,str):
        if value.startswith('file:///E:'):
            return 'file://'+replace_paths(value[8:])
        direct=replace_paths(value)
        if direct!=value: return direct
        try: decoded=json.loads(value)
        except (ValueError,TypeError): return value
        if isinstance(decoded,(dict,list)):
            rewritten=replace_paths(decoded)
            if rewritten!=decoded: return json.dumps(rewritten,ensure_ascii=False)
    return value

def prepare(directory,owner=None):
    data=Path(directory).resolve()
    if not (data/'migration-receipt.json').is_file(): raise ValueError('Restore a verified state archive first')
    if (data/'cutover-approved.json').exists(): raise ValueError('Do not rewrite a running production state tree')
    changed_json=changed_cells=0
    for path in data.rglob('*.json'):
        try: value=json.loads(path.read_text(encoding='utf-8-sig'))
        except (ValueError,UnicodeError): continue
        rewritten=replace_paths(value)
        if rewritten!=value:
            path.write_text(json.dumps(rewritten,ensure_ascii=False,indent=2),encoding='utf-8')
            changed_json+=1
    for path in list(data.rglob('*.sqlite'))+list(data.rglob('*.db')):
        with closing(sqlite3.connect(path)) as db,db:
            tables=db.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
            for name,sql in tables:
                if sql and sql.upper().startswith('CREATE VIRTUAL TABLE'): continue
                quoted='"'+name.replace('"','""')+'"'
                try: cursor=db.execute('SELECT rowid,* FROM '+quoted)
                except sqlite3.OperationalError: continue
                columns=[column[0] for column in cursor.description][1:]
                updates=[]
                count=0
                for row in cursor:
                    count+=1
                    for index,value in enumerate(row[1:]):
                        rewritten=transform(value)
                        if rewritten!=value: updates.append((columns[index],rewritten,row[0]))
                for column,value,rowid in updates:
                    column='"'+column.replace('"','""')+'"'
                    db.execute('UPDATE '+quoted+' SET '+column+'=? WHERE rowid=?',(value,rowid))
                changed_cells+=len(updates)
                if db.execute('SELECT COUNT(*) FROM '+quoted).fetchone()[0]!=count: raise ValueError('Database row count changed')
            if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('Database integrity check failed')
    if owner is not None and os.name!='nt':
        # Only the explicitly restored data tree is recursively assigned to the service user.
        for path in [data,*data.rglob('*')]:
            if path.is_symlink() or not path.resolve().is_relative_to(data): raise ValueError('Unsafe restored path')
            os.chown(path,owner,owner)
            path.chmod(0o700 if path.is_dir() else 0o600)
    return {'rewritten_json_files':changed_json,'rewritten_sqlite_cells':changed_cells,'database_rows_preserved':True}

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--data',type=Path,default=ROOT/'data')
    parser.add_argument('--owner',type=int)
    args=parser.parse_args()
    print(json.dumps(prepare(args.data,args.owner)))
