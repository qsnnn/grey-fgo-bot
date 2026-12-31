import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from astrbot_plugin_food_fgo.friend_reminders import FriendReminders, TZ
from astrbot_plugin_food_fgo.group_policy import GroupPolicy, classify


class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.policy=GroupPolicy(self.root/'policy.sqlite')
        self.group='g'*32;self.other='h'*32;self.sender='q'*32
        self.policy.observe(self.group,enabled=True);self.policy.observe(self.other,enabled=True)
        self.account=dict(owner=self.sender,id='a'*64,uid='100000000006',key='test',server='ios',label='国服1')
        self.store=FriendReminders(self.root,self.policy,lambda:[self.account])
        self.now=datetime(2026,11,27,12,tzinfo=TZ).timestamp()
        self.enterContext(patch('astrbot_plugin_food_fgo.friend_reminders.time.time',return_value=self.now))

    def save(self,**updates):
        old=next(iter(self.store.snapshot()['rules']),None)
        value=dict(id=self.account['id'],group_id=self.group,enabled=True,times=['12:00','18:00'],threshold=13,
            revision=old['revision'] if old else -1,members=[dict(uid='100123456789',qq='123456789')])
        value.update(updates);self.store.save(value,now=self.now)
        return self.store.snapshot()['rules'][0]

    def confirm(self):
        r=self.store.snapshot()['rules'][0]
        raw={'mentions':[{'id':'b'*32,'is_you':True},{'id':self.sender,'is_you':False}]}
        return self.store.link_mentioned_member(self.group,r['members'][0]['confirmation'],raw,'b'*32)

    def report(self,age=13*3600+1,uid='100123456789'):
        stamp=datetime.fromtimestamp(self.now-age,TZ).strftime('%Y-%m-%d %H:%M:%S')
        row=['friend',uid,'160','3','friend','','',stamp,'13小时前']
        return dict(capture_time=datetime.fromtimestamp(self.now,TZ).isoformat(),friends=[row],other=[])

    def test_no_mapping_no_query_or_send(self):
        self.save(members=[]);fetch=Mock();send=Mock()
        self.assertEqual(self.store.tick(fetch,send,self.now),0);fetch.assert_not_called();send.assert_not_called()
        self.assertEqual(self.store.preview(self.account['id'],fetch)['matches'],[]);fetch.assert_not_called()

    def test_only_administrator_links_member_no_recipient_action(self):
        r=self.save();self.assertFalse(r['members'][0]['confirmed'])
        self.confirm()
        preview=self.store.preview(self.account['id'],lambda _:self.report())
        self.assertEqual(preview['matches'][0]['qq'],'123456789')
        self.assertTrue(self.store.snapshot()['rules'][0]['members'][0]['confirmed'])
        with self.assertRaises(ValueError):self.confirm()

    def test_number_text_or_multiple_mentions_not_accepted(self):
        r=self.save();code=r['members'][0]['confirmation']
        for mentions in [[{'id':'1000000001'}],[{'id':'a'*32},{'id':'b'*32}]]:
            with self.assertRaises(ValueError):self.store.link_mentioned_member(self.group,code,{'mentions':mentions},'bot')

    def test_threshold_strict_and_missing_data(self):
        self.save();self.confirm()
        for age,uid,expected in [(13*3600,'100123456789',0),(13*3600+1,'100123456789',1),(14*3600,'100999999999',0)]:
            result=self.store.preview(self.account['id'],lambda _:self.report(age,uid))
            self.assertEqual(len(result['matches']),expected)
        r=self.report();r['friends'][0][7]='未提供'
        self.assertEqual(self.store.preview(self.account['id'],lambda _:r)['matches'],[])

    def test_each_slot_at_most_once_and_restart(self):
        self.save();self.confirm();send=Mock();fetch=Mock(return_value=self.report())
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(lambda _:self.store.tick(fetch,send,self.now),range(2))),1)
        restarted=FriendReminders(self.root,self.policy,lambda:[self.account])
        self.assertEqual(restarted.tick(fetch,send,self.now+15),0)
        self.assertEqual(restarted.tick(fetch,send,self.now+6*3600),1)
        self.assertEqual(send.call_count,2)

    def test_disabled_group_and_account_replacement(self):
        self.save(enabled=False);self.confirm();fetch=Mock();send=Mock()
        self.store.tick(fetch,send,self.now);fetch.assert_not_called()
        self.save(enabled=True)
        with self.policy.db() as db:db.execute('UPDATE groups SET enabled=0 WHERE id=?',(self.group,))
        self.store.tick(fetch,send,self.now);fetch.assert_not_called()
        with self.policy.db() as db:db.execute('UPDATE groups SET enabled=1 WHERE id=?',(self.group,))
        self.account['uid']='100999999999';self.store.tick(fetch,send,self.now);fetch.assert_not_called()

    def test_changed_during_fetch_cancels_push(self):
        self.save();self.confirm();send=Mock()
        def fetch(_):self.save(enabled=False);return self.report()
        self.store.tick(fetch,send,self.now);send.assert_not_called()

    def test_failure_no_repeated_push_and_no_old_catchup(self):
        self.save();self.confirm();fetch=Mock(return_value=self.report());send=Mock(side_effect=RuntimeError('quota'))
        self.store.tick(fetch,send,self.now);self.store.tick(fetch,send,self.now+30)
        self.assertEqual(send.call_count,1)
        self.store.tick(fetch,send,self.now+6*3600+601);self.assertEqual(send.call_count,1)
        self.assertIn('失败',self.store.snapshot()['rules'][0]['status'])

    def test_group_change_requires_admin_link_again(self):
        self.save();self.confirm();self.save(group_id=self.other)
        self.assertFalse(self.store.snapshot()['rules'][0]['members'][0]['confirmed'])
        self.assertEqual(self.store.current(self.account['id'])['group_id'],self.other)

    def test_qq_lookup_only_returns_matching_owner(self):
        other=dict(self.account,id='b'*64,owner='r'*32,uid='100999999999')
        self.store.catalogue=lambda:[self.account,other]
        with self.store.db() as db:db.execute('INSERT INTO qq_identities VALUES(?,?,?,?)',('1000000001',self.sender,self.now,'test'))
        result=self.store.lookup('1000000001')
        self.assertEqual([a['id'] for a in result['accounts']],[self.account['id']])
        self.assertNotIn('100999999999',str(result))
        with self.assertRaises(ValueError):self.store.require_qq_account('1000000001',other['id'])
        missing=self.store.lookup('123456789');self.assertEqual(missing['accounts'],[])
        self.assertIn('关联QQ',missing['registration']['command'])

    def test_admin_qq_registration_uses_real_mention_once(self):
        pending=self.store.lookup('1000000001');code=pending['registration']['command'].split()[1]
        self.store.register_qq_mentioned(self.group,code,{'mentions':[{'id':self.sender}]},'b'*32)
        self.assertEqual(len(self.store.lookup('1000000001')['accounts']),1)
        with self.assertRaises(ValueError):self.store.register_qq_mentioned(self.group,code,{'mentions':[{'id':self.sender}]},'b'*32)

    def test_manual_mention_reuses_identity_and_never_sends_twice(self):
        with self.store.db() as db:db.execute('INSERT INTO qq_identities VALUES(?,?,?,?)',('1000000001',self.sender,self.now,'test'))
        send=Mock(return_value={'accepted':True,'message_id':'test-receipt'})
        value=dict(qq='1000000001',id=self.account['id'],group_id=self.group,request_id='e'*32)
        first=self.store.test_mention(value,send);second=self.store.test_mention(value,send)
        self.assertEqual(first,second);self.assertTrue(first['accepted']);self.assertEqual(send.call_count,1)
        self.assertEqual(self.store.snapshot()['rules'],[])
        with self.assertRaises(ValueError):self.store.test_mention(dict(value,group_id=self.other),send)

    def test_invalid_or_duplicate_times_and_members(self):
        for updates in [dict(times=[]),dict(times=['12:00']*2),dict(times=['12:00','13:00','18:00']),dict(times=['24:00']),dict(threshold=0),dict(members=[dict(uid='100123456789',qq='a')])]:
            with self.assertRaises(ValueError):self.save(**updates)


if __name__=='__main__':unittest.main()
