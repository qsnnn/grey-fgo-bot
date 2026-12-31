import asyncio,os,tempfile,unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from pathlib import Path
from astrbot_plugin_food_fgo.group_discovery import record_membership
from astrbot_plugin_food_fgo.group_policy import GroupPolicy

class MembershipTests(unittest.TestCase):
    def test_join_default_denied_and_repeated_events_preserve_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);row=record_membership(root,'synthetic-group',True)
            self.assertFalse(row['enabled'])
            policy=GroupPolicy(root/'data/astrbot/group-policy.sqlite')
            value={k:row[k] for k in ('label','enabled','features','commands','revision')}
            value.update(label='my group',enabled=True,commands={'chat':False})
            policy.update_group(row['id'],value)
            before=policy.group(row['id'])
            self.assertEqual(record_membership(root,row['id'],True),before)
            self.assertFalse(policy.allows(row['id'],'chat'))
            self.assertEqual(len(policy.snapshot()['groups']),1)

    def test_leave_disables_and_invalidates_stale_admin_save(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);record_membership(root,'synthetic-group',True)
            policy=GroupPolicy(root/'data/astrbot/group-policy.sqlite')
            row=policy.group('synthetic-group')
            stale={k:row[k] for k in ('label','enabled','features','commands','revision')}
            stale['enabled']=True
            record_membership(root,row['id'],False)
            with self.assertRaises(ValueError):policy.update_group(row['id'],stale)
            self.assertFalse(record_membership(root,row['id'],True)['enabled'])

    def test_framework_membership_hook_is_idempotent(self):
        from linux.patch_framework import patch_files
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);stage=root/'core/pipeline/whitelist_check/stage.py'
            stage.parent.mkdir(parents=True);stage.write_text('async def process(self,event):\n        # 检查是否在白名单\n        pass\n',encoding='utf-8')
            (root/'core/event_bus.py').write_text('def log(event):\n    print(event.get_message_outline())\n    print(event.get_message_outline())\n')
            adapter=root/'core/platform/sources/qqofficial/qqofficial_platform_adapter.py';adapter.parent.mkdir(parents=True)
            adapter.write_text('import asyncio\nclass botClient:\n    # 收到群消息\n    pass\n',encoding='utf-8')
            patch_files(root);first=adapter.read_text(encoding='utf-8');patch_files(root)
            self.assertEqual(adapter.read_text(encoding='utf-8'),first)
            self.assertEqual(first.count('async def on_group_add_robot'),1)
            self.assertIn('async def on_group_del_robot',first)

class MembershipCallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_injected_callbacks_record_join_and_revoke_on_leave(self):
        from linux.patch_framework import MEMBERSHIP_CODE
        namespace={'asyncio':asyncio,'logger':Mock()}
        exec('class TestClient:\n'+MEMBERSHIP_CODE,namespace)
        with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{'FOOD_FGO_ROOT':directory}):
            client=namespace['TestClient']();event=SimpleNamespace(group_openid='synthetic-callback')
            await client.on_group_add_robot(event)
            policy=GroupPolicy(Path(directory)/'data/astrbot/group-policy.sqlite')
            row=policy.group(event.group_openid);self.assertIsNotNone(row);self.assertFalse(row['enabled'])
            value={k:row[k] for k in ('label','enabled','features','commands','revision')};value['enabled']=True
            policy.update_group(row['id'],value)
            await client.on_group_del_robot(event)
            self.assertFalse(policy.allows(row['id']))

if __name__=='__main__':unittest.main()
