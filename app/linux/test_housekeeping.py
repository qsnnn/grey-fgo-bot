import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch
from linux.housekeeping import sweep, DAY

class RetentionTests(unittest.TestCase):
    def test_allowlist_and_expiry(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            disposable=root/'data/temp/image.jpg'; disposable.parent.mkdir(parents=True); disposable.write_bytes(b'old')
            protected=root/'data/astrbot/fgo-credentials/account.bin'; protected.parent.mkdir(parents=True); protected.write_bytes(b'keep')
            relay=root/'data/astrbot/connect/relay.sqlite'; relay.parent.mkdir(parents=True)
            now=time.time()
            with closing(sqlite3.connect(relay)) as db:
                db.execute('CREATE TABLE objects (key TEXT PRIMARY KEY,body TEXT,etag TEXT)')
                for key,expiry in [('tickets/old',now-7200),('jobs/live',now+300),('other/old',0),('tickets/bad','wrong')]:
                    db.execute('INSERT INTO objects VALUES (?,?,?)',(key,json.dumps({'expires':expiry}),'tag'))
                db.commit()
            initial=sweep(root,now=now)
            self.assertEqual(initial['expired_relay_objects'],1)
            with closing(sqlite3.connect(relay)) as db:
                self.assertIn('jobs/live',{r[0] for r in db.execute('SELECT key FROM objects')})
            # Advancing the clock also exercises ctime protection for newly copied active files.
            result=sweep(root,now=now+2*DAY,dry_run=True)
            self.assertEqual(result['deleted_files'],1); self.assertTrue(disposable.exists())
            result=sweep(root,now=now+2*DAY)
            self.assertEqual(result['deleted_files'],1); self.assertFalse(disposable.exists()); self.assertTrue(protected.exists())
            with closing(sqlite3.connect(relay)) as db:
                self.assertEqual({r[0] for r in db.execute('SELECT key FROM objects')},{'other/old','tickets/bad'})

    def test_symlinks_and_fresh_files_survive(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); directory=root/'data/temp'; directory.mkdir(parents=True)
            fresh=directory/'fresh.jpg'; fresh.write_bytes(b'fresh')
            self.assertEqual(sweep(root)['deleted_files'],0)
            target=root/'private'; target.mkdir(); (target/'keep').write_bytes(b'keep')
            try: (directory/'escape').symlink_to(target,target_is_directory=True)
            except OSError: return
            sweep(root,now=time.time()+2*DAY)
            self.assertTrue((target/'keep').exists())

if __name__=='__main__': unittest.main()
