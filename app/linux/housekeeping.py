"""Delete only disposable files and expired relay objects; never business records."""
import argparse
from contextlib import closing
import json
import math
import os
from pathlib import Path
import sqlite3
import stat
import time

DAY = 86400

def sweep(root, now=None, dry_run=False):
    root = Path(root).resolve()
    now = time.time() if now is None else now
    result = {'deleted_files': 0, 'deleted_bytes': 0, 'expired_relay_objects': 0, 'errors': 0, 'dry_run': dry_run}
    # Explicit allowlist; attachments, bindings, session stores, ledgers and assets are excluded.
    targets = [('data/temp', DAY, False), ('data/astrbot/runtime/data/temp', DAY, False),
               ('data/astrbot/runtime/data/logs', 14 * DAY, True),
               ('data/bili-preview/windows-x64-jre/dynamic-bot/logs', 14 * DAY, True)]
    for relative, age, logs in targets:
        directory = root / relative
        if not directory.exists() or directory.is_symlink():
            continue
        if not directory.resolve().is_relative_to(root):
            continue
        for parent, dirs, files in os.walk(directory, followlinks=False):
            dirs[:] = [d for d in dirs if not (Path(parent) / d).is_symlink()]
            for name in files:
                path = Path(parent) / name
                try:
                    info = path.lstat()
                    if not stat.S_ISREG(info.st_mode) or path.is_symlink(): continue
                    if logs and (name == 'astrbot.log' or path.suffix.lower() not in {'.log', '.gz', '.zip'}): continue
                    if now - max(info.st_mtime, info.st_ctime if os.name != 'nt' else info.st_mtime) < age: continue
                    if not dry_run: path.unlink()
                    result['deleted_files'] += 1
                    result['deleted_bytes'] += info.st_size
                except OSError:
                    result['errors'] += 1
    relay = root / 'data/astrbot/connect/relay.sqlite'
    if relay.is_file() and not relay.is_symlink() and relay.resolve().is_relative_to(root):
        try:
            with closing(sqlite3.connect(relay, timeout=5)) as db:
                # Only protocol-owned object prefixes with an explicit finite expiry.
                db.execute('BEGIN IMMEDIATE')
                for key, body in db.execute("SELECT key,body FROM objects WHERE key LIKE 'tickets/%' OR key LIKE 'jobs/%' OR key LIKE 'friend-confirmations/%'").fetchall():
                    try: expiry = json.loads(body).get('expires')
                    except (ValueError, AttributeError): continue
                    if isinstance(expiry, bool) or not isinstance(expiry, (int, float)) or not math.isfinite(expiry): continue
                    if expiry >= now - 3600: continue
                    if not dry_run: db.execute('DELETE FROM objects WHERE key=?', (key,))
                    result['expired_relay_objects'] += 1
                db.commit()
                if not dry_run: db.execute('PRAGMA wal_checkpoint(PASSIVE)')
        except sqlite3.Error:
            result['errors'] += 1
    return result

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default=os.environ.get('FOOD_FGO_ROOT', '/app'))
    parser.add_argument('--loop', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    while True:
        try: print(json.dumps(sweep(args.root, dry_run=args.dry_run)), flush=True)
        except Exception: print('{"cleanup_failed":true}', flush=True)
        if not args.loop: break
        time.sleep(3600)
