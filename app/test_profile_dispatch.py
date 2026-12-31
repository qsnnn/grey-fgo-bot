import importlib
import json
from contextlib import asynccontextmanager
from binding_test_fixtures import verified_add
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock,Mock,patch
from astrbot_plugin_food_fgo.account_book import AccountBook

@asynccontextmanager
async def lane(*args):yield

class ProfileDispatchTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.main=importlib.import_module('astrbot_plugin_food_fgo.main')
        self.root=Path(self.temp.name);self.scope=patch.object(self.main,'PROJECT',self.root);self.scope.start();self.addCleanup(self.scope.stop)
        self.book=AccountBook(self.root/'data/astrbot')
        self.one=verified_add(self.book,'owner','ios','a','test-a');self.two=verified_add(self.book,'owner','android','b','test-b')
        self.bot=object.__new__(self.main.FoodFgo);self.bot.account_store=self.book.store
        self.bot._group_allowed=Mock(return_value=True);self.bot.policy=Mock();self.bot.policy.allows.return_value=True
        self.bot.tasks=SimpleNamespace(member=lane)
        self.bot.capture_bound=AsyncMock();self.bot._cn_api_request=AsyncMock(return_value={'message':'成功'})
        (self.root/'data/astrbot/fgo-apple-config.json').write_text('{"accounts":[]}')

    def event(self,text):
        e=Mock(message_str=text);e.get_platform_name.return_value='qq_official';e.is_private_chat.return_value=False
        e.get_sender_id.return_value='owner';e.get_self_id.return_value='bot';e.get_group_id.return_value='group'
        e.get_messages.return_value=[self.main.At(qq='bot')];e.send=AsyncMock();e.message_obj.message_id='message-'+text
        return e

    async def test_named_capture_uses_selected_profile_not_default(self):
        await self.bot.capture_entry(self.event('抓包 国服2'))
        self.bot.capture_bound.assert_awaited_once()
        self.assertEqual(self.bot.capture_bound.call_args.args[1],self.two['key'])
        self.assertEqual(self.book.resolve('owner')['key'],self.one['key'])

    async def test_material_capture_selects_owned_jp_profile_and_preserves_default(self):
        import re
        from astrbot_plugin_food_fgo.group_policy import classify
        jp=verified_add(self.book,'owner','jp',jp={'userId':'123','authKey':'test-key','secretKey':'test-secret'})
        for text in ('抓包-素材 日服1','/抓包－素材 日服1','FGO 抓包-素材 日服1'):
            self.assertRegex(text,self.main.CAPTURE_COMMAND)
            self.assertEqual(classify(text),'capture_materials')
            self.bot.capture_bound.reset_mock();event=self.event(text)
            await self.bot.capture_entry(event)
            self.bot.capture_bound.assert_awaited_once_with(event,jp['key'],statistics_server=None,include_materials=True)
        self.assertEqual(self.book.resolve('owner')['key'],self.one['key'])
        self.assertEqual(classify('抓包-素材 安卓 国服1'),'capture_materials')

    async def test_roster_dispatch(self):
        jp=verified_add(self.book,'owner','jp',jp={'userId':'123','authKey':'test-key','secretKey':'test-secret'})
        for text,profile in [('抓包-图鉴',self.one),('抓包-图鉴 国服2',self.two),('/抓包－图鉴 日服1',jp)]:
            self.assertRegex(text,self.main.CAPTURE_COMMAND)
            event=self.event(text)
            self.bot.capture_bound.reset_mock()
            await self.bot.capture_entry(event)
            self.bot.capture_bound.assert_awaited_once_with(event,profile['key'],statistics_server=None,roster=True)

    async def test_strength_dispatch(self):
        jp=verified_add(self.book,'owner','jp',jp={'userId':'123','authKey':'test-key','secretKey':'test-secret'})
        for text,profile in [('抓包-强度',self.one),('抓包-强度5星',self.one),('抓包-强度5星 国服2',self.two),('/抓包－强度五星 日服1',jp),('抓包-强度 国服2',self.two),('/抓包－强度 日服1',jp)]:
            self.assertRegex(text,self.main.CAPTURE_COMMAND)
            event=self.event(text)
            self.bot.capture_bound.reset_mock()
            await self.bot.capture_entry(event)
            self.bot.capture_bound.assert_awaited_once_with(event,profile['key'],statistics_server=None,strength='five' if '星' in text else True)

    async def test_named_exchange_and_default_switch_choose_correct_target(self):
        await self.bot._apple_command(self.event('兑换一个 国服2'))
        self.assertEqual(self.bot._cn_api_request.call_args.args[0],self.two['key'])
        self.assertEqual(self.bot._cn_api_request.call_args.kwargs['quantity'],1)
        self.book.action('owner','default',self.two['id'])
        await self.bot._apple_command(self.event('兑换'))
        self.assertEqual(self.bot._cn_api_request.call_args.args[0],self.two['key'])
        self.assertEqual(self.bot._cn_api_request.call_args.kwargs['quantity'],'all')

    async def test_bond_aliases_use_selected_account_without_changing_default(self):
        from astrbot_plugin_food_fgo.group_policy import classify
        jp=verified_add(self.book,'owner','jp',jp={'userId':'123','authKey':'test-key','secretKey':'test-secret'})
        for command in ('羁绊圣晶石 日服1','抓包-羁绊 日服1','/FGO 羁绊圣晶石 日服1'):
            self.assertRegex(command,self.main.CAPTURE_COMMAND);self.assertEqual(classify(command),'capture_bond')
            event=self.event(command);self.bot.capture_bound.reset_mock()
            await self.bot.capture_entry(event)
            self.bot.capture_bound.assert_awaited_once_with(event,jp['key'],statistics_server=None,bond_quartz=True)
        self.assertEqual(self.book.resolve('owner')['key'],self.one['key'])

    async def test_unknown_or_other_qq_profile_never_executes(self):
        event=self.event('兑换 国服3');await self.bot._apple_command(event)
        self.bot._cn_api_request.assert_not_awaited();event.send.assert_awaited()
        event=self.event('抓包 国服2');event.get_sender_id.return_value='other-qq'
        await self.bot.capture_entry(event);self.bot.capture_bound.assert_not_awaited()

    async def test_tree_reservation_uses_named_account_without_logging_in(self):
        from astrbot_plugin_food_fgo.tree_tasks import TreeTasks
        event=self.event('/fgo tree 明天 18:00 国服2')
        await self.bot.tree_command(event)
        rows=TreeTasks(self.root).listing('owner')
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['account_key'],self.two['key'])
        self.bot._cn_api_request.assert_not_awaited()
        await self.bot.tree_command(self.event('/fgo 定时'))
        await self.bot.tree_command(self.event('/fgo tree cancel '+rows[0]['id']))
        self.assertEqual(TreeTasks(self.root).listing('owner')[0]['status'],'cancelled')

    async def test_tree_immediate_reuses_existing_exchange_path(self):
        await self.bot.tree_command(self.event('/fgo tree 国服2'))
        self.assertEqual(self.bot._cn_api_request.call_args.args[0],self.two['key'])
        self.assertEqual(self.bot._cn_api_request.call_args.kwargs['quantity'],'all')


    async def test_natural_reservations_list_and_cancel_batch(self):
        from astrbot_plugin_food_fgo.tree_tasks import TreeTasks
        from astrbot_plugin_food_fgo.group_policy import classify
        event=self.event('预约 7天 8:00 国服2')
        await self.bot.tree_command(event)
        rows=TreeTasks(self.root).listing('owner')
        self.assertEqual(len(rows),7)
        self.assertTrue(all(r['account_key']==self.two['key'] for r in rows))
        self.bot._cn_api_request.assert_not_awaited()
        self.assertNotIn('/fgo',str(event.send.call_args))
        await self.bot.tree_command(self.event('预约列表'))
        await self.bot.tree_command(self.event('取消预约1,2,3'))
        self.assertEqual([r['status'] for r in TreeTasks(self.root).listing('owner')][:4],['cancelled']*3+['pending'])
        for text,permission in [('预约 7天 8:00 国服2','schedule_create'),('预约列表','schedule_list'),('取消预约1，2、3','schedule_cancel')]:
            self.assertEqual(classify(text),permission)

if __name__=='__main__':unittest.main()
