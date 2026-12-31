"""Cross-service verification using a fake phone and the real HTTP room API."""
import asyncio
import json
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

import scan_service
import server
from roll_snapshot import scan_snapshot
from test_scan_service import FakeSDK


class ScanRoomTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.sessions = []

        def factory():
            session = FakeSDK()
            self.sessions.append(session)
            return session

        app = scan_service.create_app(factory, scan_snapshot, origin=server.ORIGIN, room_host='127.0.0.1')
        self.scan = TestClient(TestServer(app))
        self.room = TestClient(TestServer(server.create_app()))
        for client in (self.scan, self.room):
            await client.start_server()
            self.addAsyncCleanup(client.close)
        self.enterContext(patch.object(server, 'SCAN', str(self.scan.make_url('/')).rstrip('/')))

    async def post(self, client, path, data, status=200):
        async with client.post('/roll/' + path, json=data, headers={'Origin':server.ORIGIN}) as resp:
            result = await resp.json()
            self.assertEqual(resp.status, status, result)
            return result

    async def authorize(self, platform, uid):
        code = (await self.post(self.scan, 'scan/start', {'server':platform}))['code']
        game = {'userGame':[{'userId':uid,'name':'测试玩家','lv':160}],
                'userSvt':[{'id':1000,'svtId':100100,'lv':120,'treasureDeviceLv1':4}]}
        self.sessions[-1].export = json.dumps({'cache':{'replaced':game}}).encode()
        self.sessions[-1].phase = 'complete'
        for _ in range(100):
            state = await self.post(self.scan, 'scan/state', {'code':code})
            if state['status']=='complete':
                break
            self.assertEqual(state['status'], 'reading')
            await asyncio.sleep(.01)
        self.assertEqual(state['status'], 'complete')
        return {'ticket':code,'accountId':'scan:'+platform}

    async def test_confirm_region_create_join_one_time_and_warehouse(self):
        host = await self.authorize('ios', 500000001)
        for wrong in ('scan:jp','scan:android'):
            await self.post(self.room, 'api/create', {**host,'accountId':wrong}, 401)
        await self.post(self.room, 'api/create', {**host,'ticket':'b'*32}, 401)
        result = await self.post(self.room, 'api/create', {**host,'region':'JP','player':{'name':'伪造'}})
        await self.post(self.room, 'api/create', host, 401)
        room = {'code':result['code']}
        profile = await self.post(self.room, 'api/mine', {**room,'token':result['token']})
        self.assertEqual(profile['player']['name'], '测试玩家')
        self.assertEqual(profile['player']['units']['100100']['np'], 4)
        player = await self.authorize('android', 500000002)
        await self.post(self.room, 'api/join', {**player,'code':'00000000'}, 404)
        joined = await self.post(self.room, 'api/join', {**player,**room})
        self.assertFalse(joined['host'])
        self.assertNotEqual(result['seat'], joined['seat'])
        watch = await self.post(self.room, 'api/watch', room)
        for text in ('units','principal','500000001','500000002',result['token'],joined['token']):
            self.assertNotIn(text, json.dumps(watch))

    def test_snapshot_requires_game_identity_and_preserves_own_seat(self):
        def identity(uid, server_name):
            base = {'userGame':[{'userId':uid}], 'userSvt':[{'id':1,'svtId':100100}]}
            data = json.dumps({'cache':{'replaced':base}}).encode()
            stats, _, _ = scan_snapshot(data,server_name,'synthetic')
            import gzip, base64
            return json.loads(gzip.decompress(base64.b64decode(stats)))['principal']
        for uid in (0, None, 'bad'):
            with self.assertRaises(ValueError):
                identity(uid,'ios')
        self.assertEqual(identity(10,'ios'), identity('10','ios'))
        self.assertNotEqual(identity(10,'ios'), identity('10','android'))
        self.assertNotEqual(identity(10,'ios'), identity(11,'ios'))
