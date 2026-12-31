import unittest
import test_profile_dispatch as dispatch

class FiveStarCaptureTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = dispatch.ProfileDispatchTests.asyncSetUp
    event = dispatch.ProfileDispatchTests.event

    async def test_five_star_capture(self):
        from astrbot_plugin_food_fgo.group_policy import classify
        for text, profile, server in [
            ('抓包-5星细明', self.one, None),
            ('抓包-5星明细 国服2', self.two, None),
            ('/抓包－五星明细 iOS 国服1', self.one, 'ios'),
            ('FGO 抓包-五星细明 国服2 安卓', self.two, 'android'),
        ]:
            self.assertRegex(text, self.main.CAPTURE_COMMAND)
            self.assertEqual(classify(text),'capture_five_detail')
            e=self.event(text)
            self.bot.capture_bound.reset_mock()
            await self.bot.capture_entry(e)
            self.bot.capture_bound.assert_awaited_once_with(e,profile['key'],statistics_server=server,five_detail=True)
        self.assertNotRegex('抓包-4星细明',self.main.CAPTURE_COMMAND)
        self.bot.capture_bound.reset_mock()
        self.bot.policy.allows.return_value=False
        await self.bot.capture_entry(self.event('抓包-5星细明'))
        self.bot.capture_bound.assert_not_awaited()
