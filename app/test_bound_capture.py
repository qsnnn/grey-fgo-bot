import asyncio
import importlib
import os
import re
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch


class BoundCaptureTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.main = importlib.import_module('astrbot_plugin_food_fgo.main')
        self.project_patch = patch.object(self.main,'PROJECT',Path(self.temp.name))
        self.project_patch.start()

    async def asyncTearDown(self):
        self.project_patch.stop()
        self.temp.cleanup()

    async def test_plugin_initializes_binding_before_any_chat_response(self):
        main = importlib.import_module('astrbot_plugin_food_fgo.main')
        store = Mock()
        with patch.object(main.Star, '__init__', return_value=None), patch.object(main, 'AccountStore', return_value=store), patch.object(main,'FoodCatalog'):
            bot = main.FoodFgo(Mock())
        self.assertIs(bot.account_store, store)
        self.assertIsInstance(bot.capture_lock, asyncio.Lock)
        self.assertIsInstance(bot.apple_lock, asyncio.Lock)

    async def test_copied_binding_mention_uses_real_sender_and_confirmation(self):
        main=self.main
        for text in ('@青石小魔头 确认绑定 123456ABCDEF','@青石小魔头 /确认绑定 123456ABCDEF','/确认绑定 123456ABCDEF','确认绑定123456ABCDEF','@青石小魔头 确认绑定123456ABCDEF'):
            bot=object.__new__(main.FoodFgo);bot._group_allowed=Mock(return_value=True)
            event=Mock(message_str=text);event.get_platform_name.return_value='qq_official'
            event.is_private_chat.return_value=False;event.get_sender_id.return_value='actual-qq-sender'
            event.get_messages.return_value=[];event.send=AsyncMock()
            process=Mock(returncode=0);process.communicate=AsyncMock(return_value=(json.dumps({'message':'QQ 归属确认成功'}).encode(),b''))
            with patch.object(main.asyncio,'create_subprocess_exec',AsyncMock(return_value=process)) as spawn:
                await bot.website_binding(event)
                args=spawn.call_args.args
                self.assertEqual(args[args.index('--member')+1],'actual-qq-sender')
                self.assertEqual(args[args.index('--confirm')+1],'123456ABCDEF')
                event.send.assert_awaited_once();event.stop_event.assert_called_once()

    async def test_roll_commands_use_only_the_roll_verifier(self):
        main=self.main
        bot=object.__new__(main.FoodFgo)
        bot._group_allowed=Mock(return_value=True)
        event=Mock(message_str='@青石小魔头 报菜名')
        event.get_platform_name.return_value='qq_official'
        event.is_private_chat.return_value=False
        event.get_sender_id.return_value='sender'
        event.send=AsyncMock()
        process=Mock(returncode=0)
        process.communicate=AsyncMock(return_value=(b'{}',b''))
        with patch.object(main.asyncio,'create_subprocess_exec',AsyncMock(return_value=process)) as spawn:
            bot._group_allowed.return_value=False
            for raw in ('报菜名','@青石小魔头 /报菜名ABC123ABCDEF'):
                event.message_str=raw
                await bot.website_binding(event)
                event.send.assert_not_awaited()
                spawn.assert_not_awaited()
            bot._group_allowed.return_value=True
            event.message_str='@青石小魔头 报菜名'
            await bot.website_binding(event)
            spawn.assert_not_awaited()
            reply=event.send.call_args.args[0].chain[0].text
            self.assertIn('/roll/',reply)
            self.assertNotIn('管理员',reply)
            self.assertIn('观战',reply)
            for raw in ('报菜名 abc123abcdef','@青石小魔头 /报菜名ABC123ABCDEF'):
                event.message_str=raw
                await bot.website_binding(event)
                self.assertEqual(spawn.call_args.args[2:],('--member','sender','--roll-confirm','ABC123ABCDEF'))

    async def test_roll_confirm_burst_is_bounded_and_replies_to_matching_sender(self):
        main = self.main
        bot = object.__new__(main.FoodFgo)
        bot._group_allowed = Mock(return_value=True)
        active = peak = 0
        async def ticket(args):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep(.01)
                return args[1] + '-' + args[3]
            finally:
                active -= 1
        bot._website_ticket = ticket
        async def confirm(i):
            event = Mock(message_str=f'报菜名 {i:012X}')
            event.get_platform_name.return_value = 'qq_official'
            event.get_sender_id.return_value = str(i)
            event.is_private_chat.return_value = False
            event.send = AsyncMock()
            await bot.website_binding(event)
            event.send.assert_awaited_once()
            self.assertEqual(event.send.call_args.args[0].chain[0].text, f'{i}-{i:012X}')
        await asyncio.gather(*(confirm(i) for i in range(50)))
        self.assertEqual(peak, 10)
        self.assertEqual(bot._roll_confirm_count, 0)

    async def test_copied_binding_mention_respects_disabled_group(self):
        bot=object.__new__(self.main.FoodFgo);bot._group_allowed=Mock(return_value=False)
        event=Mock(message_str='@青石小魔头 绑定账号')
        event.get_platform_name.return_value='qq_official';event.is_private_chat.return_value=False
        with patch.object(self.main.asyncio,'create_subprocess_exec',AsyncMock()) as spawn:
            await bot.website_binding(event)
            spawn.assert_not_awaited()

    async def test_plain_capture_uses_current_qq_binding(self):
        main = importlib.import_module('astrbot_plugin_food_fgo.main')
        bot = object.__new__(main.FoodFgo)
        bot.account_store = Mock()
        bot.account_store.load.return_value = {'account': 'synthetic', 'password': 'synthetic', 'server': 'ios'}
        bot.capture_lock = asyncio.Lock()
        bot.apple_lock = asyncio.Lock()
        bot.capture_bound = AsyncMock()
        event = Mock()
        event.message_str = '抓包'
        event.get_platform_name.return_value = 'qq_official'
        event.is_private_chat.return_value = False
        event.get_group_id.return_value = 'allowed-group'
        event.get_sender_id.return_value = 'qq-owner'
        event.get_self_id.return_value = 'test-bot'
        event.get_messages.return_value = [main.At(qq='test-bot')]
        event.send = AsyncMock()
        with patch.dict(os.environ, {'ASTRBOT_TEST_GROUP_OPENID': 'allowed-group', 'ASTRBOT_ADDITIONAL_GROUP_OPENIDS': ''}):
            await bot.capture_entry(event)
        bot.account_store.load.assert_called_once_with('qq-owner')
        bot.capture_bound.assert_awaited_once_with(event, 'qq-owner')
        event.send.assert_not_awaited()

    async def test_unbound_user_gets_binding_entry_not_old_webpage(self):
        main = importlib.import_module('astrbot_plugin_food_fgo.main')
        bot = object.__new__(main.FoodFgo)
        bot.account_store = Mock()
        bot.account_store.load.return_value = None
        bot.capture_bound = AsyncMock()
        event = Mock()
        event.message_str = '抓包'
        event.get_platform_name.return_value = 'qq_official'
        event.is_private_chat.return_value = False
        event.get_group_id.return_value = 'allowed-group'
        event.get_sender_id.return_value = 'qq-new'
        event.get_self_id.return_value = 'test-bot'
        event.get_messages.return_value = [main.At(qq='test-bot')]
        event.send = AsyncMock()
        with patch.dict(os.environ, {'ASTRBOT_TEST_GROUP_OPENID': 'allowed-group', 'ASTRBOT_ADDITIONAL_GROUP_OPENIDS': ''}):
            await bot.capture_entry(event)
        bot.capture_bound.assert_not_awaited()
        message = event.send.call_args.args[0].chain[0].text
        self.assertIn('绑定账号', message)
        self.assertNotIn('stats.fate-go.top', message)

    async def test_explicit_capture_region_is_forwarded_without_changing_binding(self):
        main = importlib.import_module('astrbot_plugin_food_fgo.main')
        for command, server in [('抓包 安卓', 'android'), ('抓包 iOS', 'ios'), ('抓包 IOS', 'ios'),
                                ('/抓包安卓', 'android'), ('/抓包iOS', 'ios')]:
            with self.subTest(command=command):
                self.assertIsNotNone(re.fullmatch(main.CAPTURE_COMMAND, command))
                bot = object.__new__(main.FoodFgo)
                bot.account_store = Mock()
                bot.account_store.load.return_value = {'account': 'synthetic', 'password': 'synthetic', 'server': 'ios'}
                bot.capture_lock, bot.apple_lock = asyncio.Lock(), asyncio.Lock()
                bot.capture_bound = AsyncMock()
                event = Mock()
                event.message_str = command
                event.get_platform_name.return_value = 'qq_official'
                event.is_private_chat.return_value = False
                event.get_group_id.return_value = 'allowed-group'
                event.get_sender_id.return_value = 'qq-owner'
                event.get_self_id.return_value = 'test-bot'
                event.get_messages.return_value = [main.At(qq='test-bot')]
                event.send = AsyncMock()
                with patch.dict(os.environ, {'ASTRBOT_TEST_GROUP_OPENID': 'allowed-group', 'ASTRBOT_ADDITIONAL_GROUP_OPENIDS': ''}):
                    await bot.capture_entry(event)
                bot.capture_bound.assert_awaited_once_with(event, 'qq-owner', statistics_server=server)
                bot.account_store.choose_server.assert_not_called()
                bot.account_store.save.assert_not_called()

    async def test_all_panel_commands_match_and_normalize(self):
        main = importlib.import_module('astrbot_plugin_food_fgo.main')
        for command in ('/帮助','/今天吃什么','/怎么做','/FGO'):
            self.assertIsNotNone(re.fullmatch(main.FIXED_COMMAND, command))
        for command in ('/抓包','/抓包安卓','/抓包iOS'):
            self.assertIsNotNone(re.fullmatch(main.CAPTURE_COMMAND, command))
        for command in ('/兑换','/兑换1个'):
            self.assertIsNotNone(re.fullmatch(main.APPLE_COMMAND, command))
        self.assertEqual(main.command_text('/绑定账号'), '绑定账号')
        self.assertEqual(main.command_text('/抓包 安卓'), '抓包 安卓')
        self.assertEqual(main.command_text('抓包 iOS'), '抓包 iOS')

    async def test_slash_exchange_preserves_all_and_one_semantics(self):
        main = importlib.import_module('astrbot_plugin_food_fgo.main')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'data/astrbot').mkdir(parents=True)
            (root/'data/astrbot/fgo-apple-config.json').write_text(json.dumps({'accounts':[]}))
            for command, quantity in [('/兑换','all'),('/兑换1个',1)]:
                with self.subTest(command=command):
                    bot = object.__new__(main.FoodFgo)
                    bot.account_store = Mock()
                    bot.account_store.load.return_value = {'account':'synthetic','password':'synthetic','server':'ios'}
                    bot.apple_lock = asyncio.Lock()
                    bot._cn_api_request = AsyncMock(return_value={'kind':'result','message':'synthetic no purchase'})
                    event = Mock()
                    event.message_str = command
                    event.get_platform_name.return_value = 'qq_official'
                    event.is_private_chat.return_value = False
                    event.get_group_id.return_value = 'allowed-group'
                    event.get_sender_id.return_value = 'qq-owner'
                    event.get_self_id.return_value = 'test-bot'
                    event.get_messages.return_value = [main.At(qq='test-bot')]
                    event.message_obj.message_id = 'synthetic-' + command
                    event.send = AsyncMock()
                    with patch.object(main,'PROJECT',root), patch.dict(os.environ,{'ASTRBOT_TEST_GROUP_OPENID':'allowed-group','ASTRBOT_ADDITIONAL_GROUP_OPENIDS':''}):
                        await bot.apple_command(event)
                    bot._cn_api_request.assert_awaited_once_with('qq-owner',event=event,quantity=quantity)

    async def test_slash_food_enters_normal_food_chat(self):
        main = importlib.import_module('astrbot_plugin_food_fgo.main')
        bot = object.__new__(main.FoodFgo)
        bot._request = AsyncMock()
        event = Mock()
        event.message_str = '/今天吃什么'
        event.get_platform_name.return_value = 'qq_official'
        event.is_private_chat.return_value = False
        event.get_group_id.return_value = 'allowed-group'
        event.get_sender_id.return_value = 'qq-owner'
        event.get_self_id.return_value = 'test-bot'
        with patch.dict(os.environ,{'ASTRBOT_TEST_GROUP_OPENID':'allowed-group','ASTRBOT_ADDITIONAL_GROUP_OPENIDS':''}):
            await bot.fixed_command(event)
        self.assertTrue(event.is_at_or_wake_command)
        self.assertEqual(event.message_str,'今天吃什么')
        bot._request.assert_not_awaited()


if __name__ == '__main__':
    unittest.main()
