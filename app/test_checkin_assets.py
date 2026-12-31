from contextlib import closing
import copy,io,json,sqlite3,tempfile,unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
from PIL import Image
from astrbot_plugin_food_fgo import checkin_assets as a
from test_checkin_reminder import ReminderTests
from astrbot_plugin_food_fgo.checkin_reminder import deliver_due
NOW=datetime.fromisoformat('2027-01-01T00:00:00+08:00').timestamp()
def post():return {'publisher':{'key':{'externalId':a.OFFICIAL}},'key':{'externalId':'12345'},'occurredAtEpochSeconds':NOW,'payload':{'blocks':[{'type':'TEXT','content':{'nodes':[{'text':'1月小程序签到'}]}},{'type':'IMAGE','images':[{'image':{'uri':'https://i0.hdslb.com/test.png'}}]}]}}
class Assets(unittest.TestCase):
 def test_candidate(self):
  p=post();self.assertIsNotNone(a.candidate(p,NOW))
  for text in ['11月小程序签到','12月小程序签到','2026年1月小程序签到','小程序活动']:
   q=copy.deepcopy(p);q['payload']['blocks'][0]['content']['nodes'][0]['text']=text;self.assertIsNone(a.candidate(q,NOW))
  q=copy.deepcopy(p);q['publisher']['key']['externalId']='other';self.assertIsNone(a.candidate(q,NOW))
  q=copy.deepcopy(p);q['payload']['blocks'][1]['images'].append({'image':{'uri':'https://i0.hdslb.com/other.png'}});self.assertIsNone(a.candidate(q,NOW))
  self.assertFalse(a.safe_image_url('https://hdslb.com.evil.test/a'));self.assertFalse(a.safe_image_url('http://i0.hdslb.com/a'))
 def test_lookup_rollover_integrity(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);out=io.BytesIO();Image.new('RGB',(400,500),'blue').save(out,format='PNG');data=out.getvalue()
   a.save_card(root,data,'2026-12','test');self.assertIsNone(a.current_card(root,NOW))
   dbpath=root/'data/bili-preview/windows-x64-jre/dynamic-bot/data/dynamic.db';dbpath.parent.mkdir(parents=True)
   with closing(sqlite3.connect(dbpath)) as db, db:db.execute('CREATE TABLE source_update_snapshot(source_plugin,event_type,source_update_json)')
   self.assertIsNone(a.ensure_current(root,NOW,lambda _:data))
   with closing(sqlite3.connect(dbpath)) as db, db:db.execute('INSERT INTO source_update_snapshot VALUES (?,?,?)',('bilibili-publisher','dynamic.created',json.dumps(post())))
   self.assertIsNone(a.ensure_current(root,NOW+1,lambda _:data))
   image=a.ensure_current(root,NOW+3601,lambda _:data);self.assertIsNotNone(image);self.assertEqual(a.current_card(root,NOW+3602),image)
   image.write_bytes(b'bad');self.assertIsNone(a.current_card(root,NOW+3603))
class Missing(ReminderTests):
 def test_missing_pauses_without_send(self):
  self.configure('a');self.due('a')
  with patch('astrbot_plugin_food_fgo.checkin_assets.ensure_current',return_value=None),patch('subprocess.run') as send:
   self.assertEqual(deliver_due(self.policy,Path(self.temp.name),now=NOW),0);send.assert_not_called()
  row=self.policy.reminder('a');self.assertLessEqual(row['next_at'],NOW);self.assertIn('暂停推送',row['status'])
if __name__=='__main__':unittest.main()
