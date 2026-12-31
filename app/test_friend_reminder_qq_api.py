import importlib.util,json,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
from unittest.mock import patch
from astrbot_plugin_food_fgo.group_policy import GroupPolicy
from astrbot_plugin_food_fgo.friend_reminders import FriendReminders
ROOT=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('admin_server',ROOT/'admin-server.py');admin=importlib.util.module_from_spec(s);s.loader.exec_module(admin)
class ScopedApiTests(unittest.TestCase):
 def test_no_initial_catalogue_and_qq_scoped_access(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);policy=GroupPolicy(root/'policy.sqlite');policy.observe('g'*32,enabled=True)
   accounts=[dict(id='a'*64,owner='q'*32,uid='100000000005',server='ios',label='国服1'),dict(id='b'*64,owner='r'*32,uid='100999999999',server='ios',label='国服1')]
   with patch.object(admin,'ROOT',root),patch('astrbot_plugin_food_fgo.friend_reminders.account_catalogue',return_value=accounts):
    store=FriendReminders(root,policy)
    with store.db() as db:db.execute('INSERT INTO qq_identities VALUES(?,?,?,?)',('1000000001','q'*32,1,'test'))
    server=admin.make_server(policy,'test-key',address=('127.0.0.1',0));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base='http://127.0.0.1:'+str(server.server_port)
    def request(path,body=None,auth=True):
     headers={'Authorization':'Bearer test-key'} if auth else {}
     if body is not None:headers['Content-Type']='application/json'
     req=urllib.request.Request(base+path,json.dumps(body).encode() if body is not None else None,headers)
     return json.loads(urllib.request.urlopen(req,timeout=5).read())
    try:
     self.assertEqual(request('/api/friend-reminders')['accounts'],[])
     result=request('/api/friend-reminders/lookup',{'qq':'1000000001'})
     self.assertEqual([a['uid'] for a in result['accounts']],['100000000005'])
     self.assertNotIn('100999999999',str(result))
     self.assertEqual(request('/api/friend-reminders/lookup',{'qq':'123456789'})['accounts'],[])
     with self.assertRaises(urllib.error.HTTPError) as e:request('/api/friend-reminders/lookup',{'qq':'1000000001'},False)
     self.assertEqual(e.exception.code,403)
     with self.assertRaises(urllib.error.HTTPError) as e:request('/api/friend-reminders/preview',{'qq':'1000000001','id':'b'*64})
     self.assertEqual(e.exception.code,400)
    finally:server.shutdown();server.server_close();thread.join(2)
if __name__=='__main__':unittest.main()
