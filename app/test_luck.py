import unittest
import test_profile_dispatch as dispatch

class LuckCommand(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = dispatch.ProfileDispatchTests.asyncSetUp
    event = dispatch.ProfileDispatchTests.event

    async def test_profiles(self):
        from astrbot_plugin_food_fgo.group_policy import classify
        for cmd, profile, minimum, server in [
            ('抓包-最欧卡池', self.one,5,None),
            ('抓包-最非卡池',self.one,5,None),
            ('/抓包－最非卡池 全部 国服2',self.two,1,None),
            ('FGO 抓包-最非卡池 三宝 国服1 安卓',self.one,3,'android'),
            ('抓包-最非卡池 2宝 iOS 国服2',self.two,2,'ios'),
            ('/抓包－最欧卡池 全部 国服2',self.two,1,None),
            ('FGO 抓包-最欧卡池 3宝 国服1 安卓',self.one,3,'android'),
            ('抓包-最欧卡池 二宝 iOS 国服2',self.two,2,'ios')]:
            self.assertRegex(cmd,self.main.CAPTURE_COMMAND)
            self.assertEqual(classify(cmd),'capture_luck')
            e=self.event(cmd)
            self.bot.capture_bound.reset_mock()
            await self.bot.capture_entry(e)
            self.bot.capture_bound.assert_awaited_once_with(e,profile['key'],statistics_server=server,luck=minimum,worst="最非卡池" in cmd)
        self.assertEqual(self.book.resolve('owner')['key'],self.one['key'])
        self.bot.capture_bound.reset_mock()
        self.bot.policy.allows.return_value=False
        await self.bot.capture_entry(self.event('抓包-最欧卡池'))
        self.bot.capture_bound.assert_not_awaited()
        await self.bot.capture_entry(self.event('抓包-最非卡池'))
        self.bot.capture_bound.assert_not_awaited()
