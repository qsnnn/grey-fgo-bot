import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,AsyncMock
from astrbot_plugin_food_fgo.group_policy import GroupPolicy,classify
class PigTests(unittest.IsolatedAsyncioTestCase):
    async def test_groups(self):
        from astrbot_plugin_food_fgo.main import FoodFgo
        with tempfile.TemporaryDirectory() as tmp:
            policy=GroupPolicy(Path(tmp)/'policy.db')
            bot=object.__new__(FoodFgo)
            bot._services=Mock()
            bot.policy=policy
            bot.context=Mock()
            plugin=bot.context.get_registered_star.return_value.star_cls
            plugin.command_draw=AsyncMock()
            for text in ['/今日猪猪','今日猪猪','@青石小魔头 /今日猪猪','/猪图鉴 2','/猪排行','/群排行','/猪猪改名 小青','/猪猪帮助','pig']:
                self.assertEqual(classify(text),'pig_play')
            for group in ['a','b']:
                policy.observe(group,enabled=True)
            g=policy.group('b')
            policy.update_group('b',dict(label='停用',enabled=True,features={'pig':False},commands={},revision=g['revision']))
            for group in ['a','b','c']:
                e=Mock(message_str='/今日猪猪',is_at_or_wake_command=True,send=AsyncMock())
                e.get_platform_name.return_value='qq_official'
                e.get_group_id.return_value=group
                await bot.group_permissions(e)
                e.stop_event.assert_called_once()
                e.stop_event.reset_mock()
                e.get_button_interaction.return_value.action_id='qqpig_draw'
                await bot.pig_buttons(e)
                self.assertEqual(e.stop_event.called,group!='a')
                e.stop_event.reset_mock()
                e.get_button_interaction.return_value.action_id='other'
                await bot.pig_buttons(e)
                e.stop_event.assert_not_called()
            plugin.command_draw.assert_awaited_once()
