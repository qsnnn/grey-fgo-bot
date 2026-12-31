import asyncio
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch
from astrbot_plugin_food_fgo.online_tasks import Online,interval
from astrbot_plugin_food_fgo.group_policy import classify

class TestOnline(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        self.enterContext(patch.dict("os.environ", ONLINE_ADMIN_QQ="1000000001"))
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Online(Path(tmp.name))
        (self.store.folder/'data-update-admins.json').write_text(json.dumps({'admins':['admin','other']}))
        db=sqlite3.connect(self.store.folder/'friend-reminders.sqlite')
        db.execute('CREATE TABLE qq_identities(qq TEXT,owner TEXT)')
        db.execute("INSERT INTO qq_identities VALUES('1000000001','admin')")
        db.commit()
        db.close()
        self.seq=0
        self.plugin=Mock()
        self.plugin._cn_api_request=AsyncMock(return_value={'kind':'ready','friend_uid':'123','server':'android'})
        self.store.binding=Mock(return_value=({'key':'test','label':'国服2'},'123','android'))

    def cmd(self,text,owner='u',group='g'):
        self.seq+=1
        return self.store.command(self.plugin,owner,group,str(self.seq),text,1000)

    def test_day_window(self):
        self.cmd('开启预约上线','admin')
        base=86400*10
        reply=self.store.command(self.plugin,'u','g','new','预约上线 3天 08:00-18:00 2小时 国服1',base-3600)
        self.assertIn('共18次',reply)
        self.assertIn('每天 08:00–18:00',self.cmd('预约上线列表'))
        for d in range(3):
            for h in range(0,24):
                now=base+d*86400+3600*h
                job=self.store.claim(now)
                if h>10 or h%2:
                    self.assertIsNone(job)
                    continue
                self.assertEqual(job['slot'],now)
                self.assertIsNone(self.store.claim(now))
                self.plugin._cn_api_request.return_value=({'error_type':'network'} if now==base else {'kind':'ready','friend_uid':'123','server':'android'})
                with patch('time.time',return_value=now):
                    asyncio.run(self.store.execute(self.plugin,job))
        self.assertIn('成功17次',self.cmd('预约上线列表'))
        proc=Mock(returncode=0,communicate=AsyncMock())
        with patch('asyncio.create_subprocess_exec',new=AsyncMock(return_value=proc)):
            for _ in range(2):
                asyncio.run(self.store.notify_one(self.plugin))
        self.assertEqual(proc.communicate.await_count,1)
        self.assertIn('已结束',json.loads(proc.communicate.await_args.args[0])['text'])

    def test_window_edges(self):
        from astrbot_plugin_food_fgo.online_tasks import daily,timely
        base=86400*10
        cmd='预约上线 7天 8:00-18:00 30分钟'
        self.assertEqual(len(daily(cmd,base-1)[1]),147)
        self.assertEqual(daily(cmd,base+1)[1][0],base+1800)
        self.assertEqual(daily(cmd,base+36001)[1][0],base+86400)
        for t in ('8天 8:00-18:00 1小时','1天 18:00-08:00 1小时','1天 8:00-18:00 29分钟','1天 8:66-18:00 1小时'):
            with self.assertRaises(ValueError): daily('预约上线 '+t,base)
        self.cmd('开启预约上线','admin')
        self.store.command(self.plugin,'u','g','win',cmd,base-1)
        self.assertIsNone(self.store.claim(base+36060))
        job=self.store.claim(base+86400)
        self.assertEqual(job['slot'],base+86400)
        self.assertFalse(timely(job,base+86400+601))
        self.plugin._cn_api_request.return_value={'error_type':'verification'}
        with patch('time.time',return_value=job['slot']):
            asyncio.run(self.store.execute(self.plugin,job))
        self.assertIn('需要官方验证',self.cmd('预约上线列表'))
        self.assertIsNone(self.store.claim(base+86400+1800))

    def test_owner(self):
        self.assertIn('已关闭',self.cmd('预约上线一小时'))
        for user in ('u','other','1000000001'):
            self.assertIn('只有',self.cmd('开启预约上线',user))
        self.cmd('开启预约上线','admin')
        self.assertIn('共36次',self.cmd('预约上线 两个小时 国服2'))
        self.assertIn('已有',self.cmd('预约上线1小时',group='g2'))
        self.assertIn('暂无',self.cmd('预约上线列表','other'))
        self.assertIn('取消 0',self.cmd('取消预约上线','other'))
        self.assertIn('只有',self.cmd('关闭预约上线','other'))
        job=self.store.claim(8200)
        self.assertTrue(self.store.current(job))
        self.cmd('关闭预约上线','admin')
        self.cmd('开启预约上线','admin')
        self.assertFalse(self.store.current(job))
        self.assertIsNone(self.store.claim(15400))

    def test_time(self):
        self.cmd('开启预约上线','admin')
        self.assertIn('共72次',self.cmd('预约上线一小时'))
        self.assertIsNone(self.store.claim(4599))
        for i in range(1,73):
            now=1000+i*3600
            job=self.store.claim(now)
            self.assertEqual(job['slot'],now)
            self.assertIsNone(self.store.claim(now))
            with patch('time.time',return_value=now):
                asyncio.run(self.store.execute(self.plugin,job))
        self.assertIn('成功72次',self.cmd('预约上线列表'))
        self.assertIsNone(self.store.claim(1000+73*3600))
        self.assertEqual(self.plugin._cn_api_request.await_count,72)
        for call in self.plugin._cn_api_request.await_args_list:
            self.assertTrue(call.kwargs['check'] and call.kwargs['refresh'])

    def test_missed_and_failure(self):
        self.cmd('开启预约上线','admin')
        self.cmd('预约上线2小时')
        self.assertIsNone(self.store.claim(9000))
        job=self.store.claim(15400)
        self.plugin._cn_api_request.return_value={'kind':'verification_required'}
        with patch('time.time',return_value=15400):
            asyncio.run(self.store.execute(self.plugin,job))
        self.assertIsNone(self.store.claim(22600))
        self.assertIn('已停止',self.cmd('预约上线列表'))

    def test_commands(self):
        for text in ('预约上线一小时','预约上线 每一个小时','预约上线 每隔1小时一次'):
            self.assertEqual(interval(text),1)
        for text in ('预约上线0小时','预约上线73小时','预约上线半小时'):
            with self.assertRaises(ValueError): interval(text)
        self.assertEqual(classify('取消预约上线'),'online_cancel')
        self.assertEqual(classify('取消预约1'),'schedule_cancel')
        self.cmd('开启预约上线','admin')
        self.cmd('预约上线1小时')
        self.assertIn('取消 1',self.cmd('取消预约上线 国服2'))
