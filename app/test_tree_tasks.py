import tempfile,unittest,sqlite3
from contextlib import closing
from pathlib import Path
from datetime import datetime
from astrbot_plugin_food_fgo.tree_tasks import TreeTasks,parse_times,ap_resources,exchange_reply,TZ

class TreeTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.store=TreeTasks(self.root);self.now=datetime(2026,12,1,6,17,tzinfo=TZ).timestamp()
 def test_dates_recurrence_and_horizon(self):
  self.assertEqual(datetime.fromtimestamp(parse_times('明天 18:00',self.now)[0],TZ).day,2)
  late=datetime(2026,12,1,19,tzinfo=TZ).timestamp()
  self.assertEqual(datetime.fromtimestamp(parse_times('18:00',late)[0],TZ).day,2)
  times=parse_times('每天 08:00 18:00 23:00 7天',self.now);self.assertEqual(len(times),21)
  self.assertTrue(all(self.now<t<=self.now+7*86400 for t in times))
  for text in ['今天 05:00','12-09 18:00','25:00','每天 08:00 18:00 23:00 23:30 7天']:
   with self.subTest(text=text),self.assertRaises(ValueError):parse_times(text,self.now)
  year=datetime(2026,12,30,12,tzinfo=TZ).timestamp()
  self.assertEqual(datetime.fromtimestamp(parse_times('01-02 08:00',year)[0],TZ).year,2027)
 def test_quota_is_per_owner_per_day_across_groups_accounts(self):
  times=parse_times('每天 08:00 18:00 23:00 7天',self.now)
  ids=self.store.reserve('owner','g1','a','国服1',times,'message',self.now);self.assertEqual(len(ids),21)
  self.assertEqual(ids,self.store.reserve('owner','g1','a','国服1',times,'message',self.now))
  with self.assertRaises(ValueError):self.store.reserve('owner','g2','b','日服1',[self.now+500],'another',self.now)
  self.assertEqual(len(self.store.listing('owner',self.now)),21)
  self.assertEqual(self.store.cancel('owner',ids[0]),1)
  self.store.reserve('owner','g2','b','日服1',[times[0]],'replacement',self.now)
 def test_natural_recurrence_has_seven_occurrences_even_after_todays_time(self):
  late=datetime(2026,12,1,19,tzinfo=TZ).timestamp()
  times=parse_times('7天 8:00',late)
  self.assertEqual(len(times),7)
  self.assertEqual(datetime.fromtimestamp(times[0],TZ).day,2)
  self.assertEqual(datetime.fromtimestamp(times[-1],TZ).day,8)
  self.assertEqual(times,parse_times('每天 08:00 7天',late))
  self.assertEqual(len(parse_times('7天 8:00 18:00',late)),14)
  for text in ['8天 8:00','0天 8:00','7天 8:00 08:00']:
   with self.subTest(text=text),self.assertRaises(ValueError):parse_times(text,late)
 def test_numbers_persist_and_batch_cancellation_is_owned_atomic(self):
  self.store.reserve('one','g','a','国服1',[self.now+100,self.now+200,self.now+300],now=self.now)
  self.store.reserve('two','g','b','国服1',[self.now+100],now=self.now)
  self.assertEqual([r['number'] for r in self.store.listing('one',self.now)],[1,2,3])
  with self.assertRaises(ValueError):self.store.cancel_numbers('two',[1,2])
  self.assertEqual(self.store.listing('two',self.now)[0]['status'],'pending')
  self.assertEqual(self.store.cancel_numbers('one',[1,2,2]),2)
  second=TreeTasks(self.root)
  second.reserve('one','g','a','国服1',[self.now+400],now=self.now)
  self.assertEqual([r['number'] for r in second.listing('one',self.now)],[1,2,3,4])
  second.claim(self.now+301);second.claim(self.now+301)
  with self.assertRaises(ValueError):second.cancel_numbers('one',[3,4])
  self.assertEqual(second.listing('one',self.now)[-1]['status'],'pending')
 def test_existing_database_migration_preserves_identity_and_numbers_never_recycle(self):
  path=self.root/'data/astrbot/admin/tree-tasks.sqlite'
  with closing(sqlite3.connect(path)) as db,db:
   db.execute('DROP TABLE tasks');db.execute('DROP TABLE counters')
   db.execute("CREATE TABLE tasks(id TEXT PRIMARY KEY,owner TEXT,group_id TEXT,account_key TEXT,label TEXT,due REAL,day TEXT,status TEXT,created REAL,finished REAL,result TEXT,notify TEXT)")
   db.execute("INSERT INTO tasks VALUES('old-id','one','g','key','国服1',?,'2026-12-01','pending',?,NULL,'','')",(self.now+10,self.now))
  migrated=TreeTasks(self.root);row=migrated.listing('one',self.now)[0]
  self.assertEqual((row['id'],row['number'],row['account_key']),('old-id',1,'key'))
  migrated.claim(self.now+11);migrated.finish('old-id','done','ok');migrated.claim(self.now+8*86400)
  migrated.reserve('one','g','key','国服1',[self.now+8*86400+100],now=self.now+8*86400)
  self.assertEqual(migrated.listing('one',self.now+8*86400)[0]['number'],2)
 def test_other_owner_cannot_see_or_cancel_and_restart_does_not_repeat(self):
  ident=self.store.reserve('one','g','a','国服1',[self.now+10],now=self.now)[0]
  self.assertFalse(self.store.listing('two',self.now))
  with self.assertRaises(ValueError):self.store.cancel('two',ident)
  second=TreeTasks(self.root);self.assertIsNone(second.claim(self.now))
  self.assertEqual(second.claim(self.now+11)['id'],ident);self.assertIsNone(self.store.claim(self.now+11))
  second.interrupted();self.assertIsNone(self.store.claim(self.now+20))
  self.assertEqual(self.store.listing('one',self.now)[0]['status'],'error')
 def test_batch_quota_failure_is_atomic(self):
  times=parse_times('每天 08:00 18:00 23:00 2天',self.now)
  self.store.reserve('one','g','a','国服1',times[:3],now=self.now)
  with self.assertRaises(ValueError):self.store.reserve('one','g','b','日服1',[times[0]+100,times[-1]],now=self.now)
  self.assertEqual(len(self.store.listing('one',self.now)),3)
 def test_ap_and_recovery_reply_uses_beijing_time(self):
  full=datetime(2026,12,1,15,18,tzinfo=TZ).timestamp()
  r=ap_resources({'actMax':148,'actRecoverAt':full},[{'itemId':103,'num':3280},{'itemId':104,'num':80}],self.now)
  self.assertEqual(r['ap'],39)
  text=exchange_reply({'exchanged':0,'resources':r},'国服1',self.now)
  self.assertIn('AP 39/148',text);self.assertIn('回到40 今天 06:18',text);self.assertIn('回满 今天 15:18',text)
  self.assertNotIn('失败',text)
  r.update(ap=0,saplings=3279,apples=81)
  text=exchange_reply({'confirmed':True,'exchanged':1,'resources':r},now=self.now)
  self.assertIn('青铜果实 +1（现有 81）',text);self.assertIn('树苗剩 3279',text)
if __name__=='__main__':unittest.main()
