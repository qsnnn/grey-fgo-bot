import unittest
from unittest.mock import AsyncMock, Mock

from astrbot.core.event_bus import EventBus
from astrbot.core.platform.astr_message_event import AstrMessageEvent
from astrbot.core.platform.astrbot_message import AstrBotMessage, MessageMember
from astrbot.core.platform.message_type import MessageType
from astrbot.core.platform.platform_metadata import PlatformMetadata
from astrbot_plugin_food_fgo.food_scope import food_origin
from astrbot_plugin_food_fgo.main import FoodFgo


def event(member, group='food-group', text='今天吃了多少'):
    message = AstrBotMessage()
    message.type = MessageType.GROUP_MESSAGE
    message.group_id = group
    message.sender = MessageMember(member)
    message.self_id = 'bot'
    message.message_id = 'test-message'
    message.message = []
    result = AstrMessageEvent(text, message,
                             PlatformMetadata('qq_official', 'test', 'food_fgo_qq'), group)
    result.send = AsyncMock()
    return result


class FoodScopeTests(unittest.IsolatedAsyncioTestCase):
    def test_thirty_users_have_separate_ai_histories_and_stable_legacy_food_scope(self):
        bus = object.__new__(EventBus)
        sessions = set()
        for index in range(30):
            message = event('qq-' + str(index))
            original = message.unified_msg_origin
            bus._apply_session_isolation(message, {'platform_settings': {'unique_session': True}})
            sessions.add(message.unified_msg_origin)
            self.assertTrue(message.get_extra('_session_isolated'))
            self.assertEqual(food_origin(message), original)
            self.assertEqual(message.get_group_id(), 'food-group')
        self.assertEqual(len(sessions), 30)

    async def test_actual_fixed_command_preserves_member_and_old_database_namespace(self):
        bot = object.__new__(FoodFgo)
        bot._group_allowed = Mock(return_value=True)
        bot._request = AsyncMock(return_value={'text': 'test reply'})
        bus = object.__new__(EventBus)
        for member in ['alice', 'bob']:
            message = event(member)
            legacy_scope = message.unified_msg_origin
            bus._apply_session_isolation(message, {'platform_settings': {'unique_session': True}})
            await bot.fixed_command(message)
            payload = bot._request.call_args.args[0]
            self.assertEqual(payload['member'], member)
            self.assertEqual(payload['group'], legacy_scope)
            self.assertNotEqual(payload['group'], message.unified_msg_origin)
            message.send.assert_awaited_once()


if __name__ == '__main__':
    unittest.main()
