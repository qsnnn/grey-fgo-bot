import ast
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import Mock
from astrbot_plugin_food_fgo.group_policy import GroupPolicy, classify
from astrbot_plugin_food_fgo.checkin_reminder import deliver_due

ROOT=Path(__file__).resolve().parent

class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.policy=GroupPolicy(Path(self.temp.name)/'policy.sqlite')
        for group in ('a','b'): self.policy.observe(group,enabled=True)

    def configure(self,group,enabled=True,days=3):
        row=self.policy.group(group)
        value={k:row[k] for k in ('label','enabled','features','commands','revision')}
        value['reminder']={'enabled':enabled,'interval_days':days}
        self.policy.update_group(group,value)
        return self.policy.group(group)

    def due(self,group):
        with self.policy.db() as db: db.execute('UPDATE checkin_reminders SET next_at=100 WHERE group_id=?',(group,))

    def test_default_disabled_persistent_schedule_and_no_resend(self):
        self.assertFalse(self.policy.group('a')['reminder']['enabled'])
        self.configure('a');self.due('a')
        restarted=GroupPolicy(self.policy.path);send=Mock()
        self.assertEqual(deliver_due(restarted,ROOT,send,now=101),1)
        self.assertEqual(deliver_due(restarted,ROOT,send,now=102),0)
        send.assert_called_once_with('a')
        self.assertEqual(restarted.reminder('a')['next_at'],101+3*86400)
        self.assertEqual(restarted.reminder('a')['last_sent'],101)

    def test_parallel_ticks_send_only_once(self):
        self.configure('a');self.due('a');send=Mock()
        with ThreadPoolExecutor(2) as pool:
            results=list(pool.map(lambda _:deliver_due(self.policy,ROOT,send,now=101),range(2)))
        self.assertEqual(sum(results),1);send.assert_called_once()

    def test_disable_group_and_reminder_and_failed_delivery(self):
        self.configure('a');self.configure('b',enabled=False);self.due('a');self.due('b')
        with self.policy.db() as db: db.execute("UPDATE groups SET enabled=0 WHERE id='a'")
        send=Mock();self.assertEqual(deliver_due(self.policy,ROOT,send,now=101),0)
        with self.policy.db() as db: db.execute("UPDATE groups SET enabled=1 WHERE id='a'")
        send.side_effect=RuntimeError('QQ OpenAPI HTTP 400，QQ 错误码 22009')
        self.assertEqual(deliver_due(self.policy,ROOT,send,now=101),0)
        self.assertIn('22009',self.policy.reminder('a')['status'])
        self.assertIsNone(self.policy.reminder('a')['last_sent'])
        self.assertEqual(deliver_due(self.policy,ROOT,send,now=102),0)

    def test_interval_validation_and_legacy_save_preserves_schedule(self):
        for days in (0,366,True,1.5):
            with self.assertRaises(ValueError): self.configure('a',days=days)
        self.configure('a',days=5);before=self.policy.reminder('a')
        row=self.policy.group('a')
        self.policy.update_group('a',{k:row[k] for k in ('label','enabled','features','commands','revision')})
        self.assertEqual(self.policy.reminder('a'),before)
        self.assertFalse(self.policy.reminder('b')['enabled'])

    def test_chinese_alias_routes_to_fixed_exchange_and_permissions(self):
        tree=ast.parse((ROOT/'astrbot_plugin_food_fgo/main.py').read_text(encoding='utf-8'))
        pattern=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='APPLE_COMMAND' for t in n.targets))
        for command in ('兑换一个','兑换1个','兑换 一 个','/兑换一个'):
            self.assertRegex(command,pattern);self.assertEqual(classify(command),'exchange_one')
        self.assertIsNone(re.fullmatch(pattern,'兑换一个礼包'))
        self.assertEqual(classify('小程序签到'),'checkin_card')

if __name__=='__main__': unittest.main()
