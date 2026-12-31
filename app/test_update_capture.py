"""No network, account login or QQ messages."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from linux import update_chaldea_data as updater


class CaptureUpdateTests(unittest.TestCase):
    def test_publication_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            public=root/'shared'/'catalog.json'
            files={root/'bond.json':b'new1',root/'material.json':b'new2',root/'faces.zip':b'new3'}
            for path in files:
                path.write_bytes(b'old')
            with patch.object(updater,'publish',side_effect=OSError('test')):
                with self.assertRaises(OSError):
                    updater.commit(files,public,b'{}',None)
            self.assertTrue(all(f.read_bytes()==b'old' for f in files))
            self.assertFalse(public.exists())
            updater.commit(files,public,b'{"schema":1}',None)
            self.assertTrue(all(f.read_bytes()==d for f,d in files.items()))
            self.assertEqual(public.read_bytes(),b'{"schema":1}')

    def test_same_source_for_consumers(self):
        root=Path(__file__).parent
        for name in ('fgo-capture-worker.py','astrbot_plugin_food_fgo/strength.py'):
            self.assertIn('capture-public/catalog.json',(root/name).read_text('utf8'))
        self.assertIn('/srv/capture-public/catalog.json',(root/'linux/nginx.conf').read_text('utf8'))
        self.assertIn("fetch('catalog.json'",(root/'sites/qsnnn-connect/strength/app.js').read_text('utf8'))
