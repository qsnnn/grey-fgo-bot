import json,subprocess,sys,tempfile,threading,time,unittest,urllib.request,urllib.error
from pathlib import Path
from unittest.mock import patch
import importlib.util
from astrbot_plugin_food_fgo.group_policy import GroupPolicy

ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('event_admin',ROOT/'admin-server.py')
admin=importlib.util.module_from_spec(spec);spec.loader.exec_module(admin)

class EventTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.policy=GroupPolicy(Path(self.directory.name)/'policy.sqlite')
        self.server=admin.make_server(self.policy,'test-admin-key',('127.0.0.1',0),heartbeat=.15)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.base='http://127.0.0.1:'+str(self.server.server_port)

    def stream(self):
        return urllib.request.urlopen(urllib.request.Request(self.base+'/api/events',headers={'Authorization':'Bearer test-admin-key'}),timeout=5)

    def frame(self,stream):
        lines=[]
        while True:
            line=stream.readline().decode()
            if line=='\n':return ''.join(lines)
            if not line:raise AssertionError('stream ended')
            lines.append(line)

    def test_authentication_cannot_be_bypassed_with_query_key(self):
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(self.base+'/api/events?key=test-admin-key')
        self.assertEqual(error.exception.code,401)

    def test_idle_heartbeat_does_not_read_database_and_cross_process_commit_pushes(self):
        with patch.object(self.policy,'snapshot',wraps=self.policy.snapshot) as snapshots,self.stream() as stream:
            first=self.frame(stream);self.assertIn('event: state',first)
            baseline=snapshots.call_count
            self.assertIn(': keepalive',self.frame(stream))
            self.assertEqual(snapshots.call_count,baseline)
            code='from astrbot_plugin_food_fgo.group_policy import GroupPolicy; import sys; GroupPolicy(sys.argv[1]).observe("synthetic-new-group")'
            result=subprocess.run([sys.executable,'-c',code,str(self.policy.path)],cwd=ROOT,capture_output=True,timeout=10)
            self.assertEqual(result.returncode,0)
            for _ in range(20):
                frame=self.frame(stream)
                if 'synthetic-new-group' in frame:break
            else:self.fail('No pushed database change received')
            self.assertGreater(snapshots.call_count,baseline)

    def test_rolled_back_write_does_not_notify(self):
        with self.stream() as stream:
            self.frame(stream)
            with self.assertRaises(RuntimeError):
                with self.policy.db() as db:
                    db.execute('INSERT INTO groups (id,label,enabled,seen) VALUES (?,?,?,?)',('rolled-back','test',0,time.time()))
                    raise RuntimeError('rollback')
            self.assertIn(': keepalive',self.frame(stream))
            self.assertIsNone(self.policy.group('rolled-back'))

if __name__=='__main__':unittest.main()
