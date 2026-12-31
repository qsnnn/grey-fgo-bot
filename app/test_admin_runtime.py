import asyncio
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import subprocess
import time
import unittest
import urllib.request
from unittest.mock import AsyncMock, Mock, patch

from astrbot_plugin_food_fgo.group_policy import GroupPolicy, classify, DEFAULT_LIMITS
from astrbot_plugin_food_fgo.task_runtime import TaskRuntime, QueueFull

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('admin_server', ROOT/'admin-server.py')
admin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(admin)

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.policy = GroupPolicy(Path(self.temp.name)/'policy.sqlite')
        self.policy.observe('group-a','甲群',enabled=True)
        self.policy.observe('group-b','乙群',enabled=True)

    def update(self, group, **change):
        row = self.policy.group(group)
        value = {k:row[k] for k in ('label','enabled','features','commands','revision')}
        value.update(change)
        self.policy.update_group(group,value)
        return value

    def test_categories_and_commands_are_isolated_between_groups(self):
        self.update('group-a',features={'capture':False},commands={'exchange_all':False})
        for command in ('抓包','/抓包安卓','抓包 iOS','抓包-账号密码','FGO 抓包','抓包-扫码 安卓'):
            self.assertFalse(self.policy.allows('group-a',classify(command)))
            self.assertTrue(self.policy.allows('group-b',classify(command)))
        self.assertFalse(self.policy.allows('group-a',classify('兑换')))
        self.assertTrue(self.policy.allows('group-a',classify('/兑换1个')))
        self.assertTrue(self.policy.allows('group-a','help'))

    def test_copied_binding_mention_is_not_chat_or_exchange(self):
        for text in ('@青石小魔头 /绑定账号','@青石小魔头 确认绑定 123456ABCDEF','@小馆联调 /绑定网站'):
            self.assertEqual(classify(text),'binding')
        self.update('group-a',features={'chat':False})
        self.assertTrue(self.policy.allows('group-a',classify('@青石小魔头 /绑定账号')))
        self.update('group-a',features={'binding':False})
        self.assertFalse(self.policy.allows('group-a',classify('@青石小魔头 /绑定账号')))
        self.assertEqual(classify('@青石小魔头 兑换'),'chat')

    def test_disabled_and_new_groups_fail_closed_and_persist(self):
        self.policy.observe('new-group')
        self.assertFalse(self.policy.allows('new-group','help'))
        self.update('group-a',enabled=False)
        self.policy.observe('group-a',enabled=True)
        self.assertFalse(GroupPolicy(self.policy.path).allows('group-a','exchange_all'))
        self.assertFalse(self.policy.allows('not-seen','chat'))

    def test_revision_prevents_lost_edits(self):
        stale=self.update('group-a',commands={'capture_ios':False})
        with self.assertRaises(ValueError): self.policy.update_group('group-a',stale)
        self.assertFalse(self.policy.allows('group-a','capture_ios'))

    def test_all_lane_limits(self):
        for lane in ('api','render','bridge','qr'):
            self.assertEqual(self.policy.snapshot()['max_limits'][lane],10)
            self.policy.update_limits({**DEFAULT_LIMITS,lane:10})
            with self.assertRaises(ValueError):
                self.policy.update_limits({**DEFAULT_LIMITS,lane:11})
            self.assertEqual(self.policy.limits(),{**DEFAULT_LIMITS,lane:10})

    def test_invalid_limits_and_unknown_commands_rejected(self):
        for value in ({'api':99}, {**DEFAULT_LIMITS,'api':True}, {**DEFAULT_LIMITS,'render':11}):
            with self.assertRaises(ValueError): self.policy.update_limits(value)
        with self.assertRaises(ValueError): self.update('group-a',commands={'arbitrary':False})
        self.assertEqual(self.policy.limits(),DEFAULT_LIMITS)

class HttpTests(PolicyTests):
    def setUp(self):
        super().setUp()
        self.server=admin.make_server(self.policy,'synthetic-admin-key',('127.0.0.1',0))
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base='http://127.0.0.1:'+str(self.server.server_port)

    def request(self,path,key='synthetic-admin-key',body=None,origin=None,host=None):
        headers={'Authorization':'Bearer '+key}
        if body is not None: headers['Content-Type']='application/json'
        if origin: headers['Origin']=origin
        if host: headers['Host']=host
        request=urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        try:
            with urllib.request.urlopen(request) as response: return response.status,response.read()
        except urllib.error.HTTPError as error: return error.code,error.read()

    def test_auth_csrf_host_and_secret_absence(self):
        self.assertEqual(self.request('/api/state',key='wrong')[0],401)
        self.assertEqual(self.request('/api/limits',body=DEFAULT_LIMITS,origin='https://example.com')[0],403)
        self.assertEqual(self.request('/api/state',host='evil.example')[0],403)
        code,body=self.request('/api/state')
        self.assertEqual(code,200)
        self.assertNotIn(b'synthetic-admin-key',body)
        self.assertNotIn(b'password',body)

    def test_save_live_group_and_limits(self):
        row=self.policy.group('group-b')
        value={k:row[k] for k in ('label','enabled','features','commands','revision')}
        value['commands']={'exchange_one':False}
        self.assertEqual(self.request('/api/groups/group-b',body=value,origin=self.base)[0],200)
        self.assertFalse(self.policy.allows('group-b','exchange_one'))
        self.assertTrue(self.policy.allows('group-a','exchange_one'))
        self.assertEqual(self.request('/api/limits',body={**DEFAULT_LIMITS,'api':2})[0],200)
        self.assertEqual(self.policy.limits()['api'],2)

    def test_reminder_admin_api_validates_and_keeps_other_group_disabled(self):
        row=self.policy.group('group-a')
        value={k:row[k] for k in ('label','enabled','features','commands','revision')}
        value['reminder']={'enabled':True,'interval_days':3}
        self.assertEqual(self.request('/api/groups/group-a',body=value,origin=self.base)[0],200)
        snapshot=json.loads(self.request('/api/state')[1])
        groups={g['id']:g for g in snapshot['groups']}
        self.assertTrue(groups['group-a']['reminder']['enabled'])
        self.assertIsNotNone(groups['group-a']['reminder']['next_at'])
        self.assertFalse(groups['group-b']['reminder']['enabled'])
        value['revision']+=1;value['reminder']['interval_days']=0
        self.assertEqual(self.request('/api/groups/group-a',body=value,origin=self.base)[0],400)

class PublicAdminTests(HttpTests):
    def setUp(self):
        super().setUp()
        # Explicitly enable the external origin on the already private listener.
        self.server.shutdown();self.server.server_close()
        self.server=admin.make_server(self.policy,'synthetic-admin-key',('127.0.0.1',0),'https://example.org')
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.base='http://127.0.0.1:'+str(self.server.server_port)

    def test_public_origin_requires_key_and_rejects_other_origins(self):
        self.assertEqual(self.request('/api/limits',key='wrong',body=DEFAULT_LIMITS,origin='https://example.org')[0],403)
        self.assertEqual(self.request('/api/limits',body=DEFAULT_LIMITS,origin='https://attacker.example')[0],403)
        self.assertEqual(self.request('/api/limits',body=DEFAULT_LIMITS,origin='https://example.org')[0],200)

class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.policy=GroupPolicy(Path(self.temp.name)/'policy.sqlite')
        self.runtime=TaskRuntime(self.policy)
    async def asyncTearDown(self): self.temp.cleanup()

    async def test_parallel_capacity_fifo_and_cancellation(self):
        self.policy.update_limits({**DEFAULT_LIMITS,'api':2})
        entered=[]
        release=asyncio.Event()
        async def job(index):
            async with self.runtime.slot('api'):
                entered.append(index)
                await release.wait()
        tasks=[asyncio.create_task(job(i)) for i in range(5)]
        await asyncio.sleep(.1)
        self.assertEqual(entered,[0,1])
        self.assertEqual(self.runtime.waiting['api'],3)
        tasks[2].cancel()
        with self.assertRaises(asyncio.CancelledError): await tasks[2]
        release.set()
        await asyncio.gather(*[t for i,t in enumerate(tasks) if i!=2])
        self.assertEqual(entered,[0,1,3,4])
        self.assertEqual(self.runtime.running['api'],0)
        self.assertEqual(self.runtime.waiting['api'],0)

    async def test_live_limit_changes_do_not_cancel_inflight(self):
        self.policy.update_limits({**DEFAULT_LIMITS,'render':1})
        release=asyncio.Event()
        entered=[]
        async def job(i):
            async with self.runtime.slot('render'):
                entered.append(i)
                await release.wait()
        tasks=[asyncio.create_task(job(i)) for i in range(2)]
        await asyncio.sleep(.1)
        self.assertEqual(entered,[0])
        self.policy.update_limits({**DEFAULT_LIMITS,'render':2})
        await asyncio.sleep(.25)
        self.assertEqual(entered,[0,1])
        release.set()
        await asyncio.gather(*tasks)

    async def test_thirty_members_parallel_but_each_member_serial(self):
        active=set()
        peak=0
        async def job(member):
            nonlocal peak
            async with self.runtime.member(member):
                self.assertNotIn(member,active)
                active.add(member)
                peak=max(peak,len(active))
                await asyncio.sleep(.02)
                active.remove(member)
        await asyncio.gather(*[job(str(i)) for i in range(30) for _ in range(2)])
        self.assertEqual(peak,30)
        self.assertFalse(self.runtime.members)

    async def test_ten_api_slots(self):
        before=self.policy.limits()
        self.policy.update_limits({**before, 'api':10})
        with self.assertRaises(ValueError):
            self.policy.update_limits({**before, 'api':11})
        self.assertEqual(self.policy.limits(), {**before, 'api':10})
        release=asyncio.Event()
        async def request():
            async with self.runtime.slot('api'):
                await release.wait()
        tasks=[asyncio.create_task(request()) for _ in range(11)]
        try:
            await asyncio.sleep(0)
            self.assertEqual(self.runtime.running['api'],10)
            self.assertEqual(self.runtime.waiting['api'],1)
        finally:
            release.set()
            await asyncio.gather(*tasks)
        self.assertEqual(self.runtime.running['api'],0)

    async def test_capacity_rollout(self):
        with self.policy.db() as db:
            db.execute('UPDATE settings SET value=?',(json.dumps({k:v for k,v in DEFAULT_LIMITS.items() if k!='capacity'}),))
        self.assertEqual(self.policy.limits()['capacity'],500)
        for value in (0, True, 2001):
            with self.assertRaises(ValueError):
                self.policy.update_limits({**DEFAULT_LIMITS,'capacity':value})
        hold=asyncio.Event()
        async def job(i):
            async with self.runtime.member(str(i)), self.runtime.member('game:'+str(i)), self.runtime.slot('api'):
                await hold.wait()
        jobs=[asyncio.create_task(job(i)) for i in range(500)]
        try:
            async with asyncio.timeout(25):
                while self.runtime.waiting['api']!=496:
                    if any(t.done() for t in jobs): self.fail('unexpected rejection')
                    await asyncio.sleep(.05)
            self.assertEqual(self.runtime.running['api'],4)
            with self.assertRaises(QueueFull): await job(500)
            self.policy.update_limits({**DEFAULT_LIMITS,'capacity':1})
            self.assertEqual(len(self.runtime.admitted),500)
            with self.assertRaises(QueueFull): await job(501)
        finally:
            for t in jobs: t.cancel()
            await asyncio.gather(*jobs,return_exceptions=True)
        self.assertFalse(self.runtime.admitted)
        self.assertFalse(self.runtime.members)
        hold.set()
        await job(502)

    async def test_queue_is_bounded(self):
        self.policy.update_limits({**DEFAULT_LIMITS,'qr':1})
        self.runtime.max_waiting=1
        async with self.runtime.slot('qr'):
            pending=asyncio.create_task(self.wait_qr())
            await asyncio.sleep(.05)
            with self.assertRaises(QueueFull):
                async with self.runtime.slot('qr'): pass
            pending.cancel()
            with self.assertRaises(asyncio.CancelledError): await pending
        self.assertEqual(self.runtime.waiting['qr'],0)
    async def wait_qr(self):
        async with self.runtime.slot('qr'): pass

    async def test_group_gate_stops_disabled_aliased_commands_before_handlers(self):
        from astrbot_plugin_food_fgo import main
        bot=object.__new__(main.FoodFgo)
        bot.policy=self.policy
        bot.tasks=self.runtime
        self.policy.observe('test-group',enabled=True)
        row=self.policy.group('test-group')
        self.policy.update_group('test-group',{k:({'capture':False} if k=='features' else row[k]) for k in ('label','enabled','features','commands','revision')})
        for text in ('/抓包安卓','FGO 抓包','抓包-扫码'):
            event=Mock()
            event.get_platform_name.return_value='qq_official'
            event.get_group_id.return_value='test-group'
            event.message_str=text
            event.is_at_or_wake_command=True
            event.send=AsyncMock()
            await bot.group_permissions(event)
            event.stop_event.assert_called_once()
            event.send.assert_awaited_once()

    async def test_api_lane_parallelizes_accounts_without_same_account_overlap(self):
        from astrbot_plugin_food_fgo import main
        bot=object.__new__(main.FoodFgo)
        bot.policy,bot.tasks=self.policy,self.runtime
        bot.account_store=Mock()
        bot.account_store.load.side_effect=lambda member:{'account':'synthetic-'+str(int(member)%5)}
        active=set()
        peak=0
        async def request(member,*args):
            nonlocal peak
            account=int(member)%5
            self.assertNotIn(account,active)
            active.add(account)
            peak=max(peak,len(active))
            await asyncio.sleep(.025)
            active.remove(account)
            return {'kind':'synthetic','member':member}
        bot._cn_api_request_unlimited=request
        results=await asyncio.gather(*[bot._cn_api_request(str(i)) for i in range(30)])
        self.assertEqual([r['member'] for r in results],[str(i) for i in range(30)])
        self.assertEqual(peak,4)
        self.assertFalse(self.runtime.members)

    async def test_bridge_pool_correlates_twelve_real_subprocess_replies(self):
        from astrbot_plugin_food_fgo import main
        bot=object.__new__(main.FoodFgo)
        bot.policy,bot.tasks=self.policy,self.runtime
        self.policy.update_limits({**DEFAULT_LIMITS,'bridge':10})
        bot.bridges=[None]*main.MAX_LIMITS['bridge']
        bot.bridge_slots=asyncio.LifoQueue()
        for i in range(len(bot.bridges)): bot.bridge_slots.put_nowait(i)
        bot.bridge=None
        bot.bridge_lock=asyncio.Lock()
        root=Path(self.temp.name)
        (root/'astrbot-bridge.mjs').write_text("import {createInterface} from 'node:readline'; for await(const line of createInterface({input:process.stdin})){const p=JSON.parse(line);await new Promise(r=>setTimeout(r,Number(p.id)%3*10));console.log(JSON.stringify({text:p.content,id:p.id}));}")
        try:
            with patch.object(main,'PROJECT',root):
                results=await asyncio.gather(*[bot._request({'id':str(i),'content':'request-'+str(i)}) for i in range(12)])
            self.assertEqual(results,[{'text':'request-'+str(i),'id':str(i)} for i in range(12)])
            self.assertEqual(sum(p is not None for p in bot.bridges),10)
        finally:
            await bot.terminate()

class GameLockTests(unittest.TestCase):
    def test_same_underlying_account_across_two_qqs_is_serial(self):
        from astrbot_plugin_food_fgo.account_store import AccountStore
        from astrbot_plugin_food_fgo.process_lock import account_operation_lock
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            store=AccountStore(root/'fgo-credentials')
            for member,account in [('qq-a','same-account'),('qq-b','same-account'),('qq-c','other-account')]:
                store.save(member,account,'synthetic',server='ios')
            active=set()
            overlap=threading.Event()
            errors=[]
            barrier=threading.Barrier(3)
            def run(member):
                try:
                    barrier.wait()
                    with account_operation_lock(root,member):
                        account='same' if member!='qq-c' else 'other'
                        if account in active: errors.append('same account overlapped')
                        active.add(account)
                        if len(active)>1: overlap.set()
                        time.sleep(.25)
                        active.remove(account)
                except Exception as error: errors.append(type(error).__name__)
            threads=[threading.Thread(target=run,args=(m,)) for m in ('qq-a','qq-b','qq-c')]
            for thread in threads: thread.start()
            for thread in threads: thread.join(5)
            self.assertFalse(any(t.is_alive() for t in threads))
            self.assertEqual(errors,[])
            self.assertTrue(overlap.is_set())
            self.assertFalse(any('same-account' in p.name for p in (root/'game-locks').iterdir()))

class PushPolicyTests(unittest.TestCase):
    def test_disabled_bili_push_keeps_pending_posts_and_does_not_call_qq(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            queue=root/'data/bili-preview/qq-queue'
            queue.mkdir(parents=True)
            pending=queue/'123.json'
            content=json.dumps({'timestamp':time.time(),'text':'synthetic pending post'})
            pending.write_text(content)
            (root/'data/bili-preview/qq-send.json').write_text(json.dumps({'group':'disabled-group-synthetic','platform':'test'}))
            runtime=root/'data/astrbot/runtime/data'
            runtime.mkdir(parents=True)
            (runtime/'cmd_config.json').write_text(json.dumps({'platform':[{'id':'test','type':'qq_official','enable':True,'appid':'synthetic','secret':'synthetic'}]}))
            policy=GroupPolicy(root/'data/astrbot/group-policy.sqlite')
            policy.observe('disabled-group-synthetic',enabled=False)
            (root/'send-bili-preview.mjs').write_bytes((ROOT/'send-bili-preview.mjs').read_bytes())
            (root/'bili-delivery.mjs').write_bytes((ROOT/'bili-delivery.mjs').read_bytes())
            (root/'qq.mjs').write_text("export function qqApi(){return ()=>{throw Error('QQ must not be called');};}")
            (root/'bili-card.mjs').write_text("export function prepareBiliReply(){throw Error('Renderer must not be called');} export function sendBiliParts(){throw Error('QQ must not be called');}")
            result=subprocess.run(['node',str(root/'send-bili-preview.mjs')],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(pending.read_text(),content)

if __name__=='__main__': unittest.main()
