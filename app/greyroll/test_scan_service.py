"""Offline QR service tests. All SDK responses and player data are synthetic."""
import asyncio
import base64
import gzip
import json
import threading
import unittest
from unittest.mock import Mock, patch

from aiohttp.test_utils import TestClient, TestServer

import scan_service
from roll_snapshot import scan_snapshot


ORIGIN = 'https://roll.example'
HEADERS = {'Origin': ORIGIN}


class FakeSDK:
    def __init__(self):
        self.phase = 'preparing'
        self.lock = threading.RLock()
        self.error = ''
        self.export = b'fake-export'
        self.svg = b'<svg/>'
        self.cleared = False

    def start(self, server):
        if self.phase != 'ready':
            raise RuntimeError('not ready')
        self.server = server
        self.phase = 'generating'

    def state(self):
        return {'phase': self.phase, 'remaining_seconds': 99, 'error': self.error,
                'message': 'PRIVATE', 'error_message': 'PRIVATE', 'preview': {'account': 'PRIVATE'}}

    def clear(self):
        self.cleared = True
        self.svg = self.export = b''


class ScanTest(unittest.IsolatedAsyncioTestCase):
    async def test_profile_concurrency_and_cancel(self):
        started, finish = threading.Event(), threading.Event()
        calls = []
        class SDK:
            def statistics(self, user, progress, cancelled):
                calls.append(user)
                started.set()
                finish.wait(3)
                return user
        client = scan_service.limited_client(SDK, limit=1)
        first = asyncio.create_task(asyncio.to_thread(client().statistics, 'a', None, lambda: False))
        try:
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            stop = threading.Event()
            second = asyncio.create_task(asyncio.to_thread(client().statistics, 'b', None, stop.is_set))
            await asyncio.sleep(.05)
            self.assertEqual(calls, ['a'])
            stop.set()
            with self.assertRaises(RuntimeError):
                await second
        finally:
            finish.set()
        self.assertEqual(await first, 'a')
        self.assertEqual(client().statistics('c', None, lambda: False), 'c')
        self.assertEqual(calls, ['a', 'c'])

    async def asyncSetUp(self):
        self.sessions = []
        self.snapshot = Mock(return_value=('mock-private-stats', '测试御主', 123))

        def factory():
            sdk = FakeSDK()
            self.sessions.append(sdk)
            return sdk

        app = scan_service.create_app(factory, self.snapshot, origin=ORIGIN, room_host='127.0.0.1')
        self.client = TestClient(TestServer(app, host='127.0.0.1'))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def post(self, action, data, status=200, headers=HEADERS):
        path = '/claim' if action == 'claim' else '/roll/scan/' + action
        async with self.client.post(path, json=data, headers=headers) as response:
            self.assertEqual(response.status, status)
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            text = await response.text()
            self.assertNotIn('PRIVATE', text)
            if action != 'claim':
                self.assertNotIn('mock-private-stats', text)
            return await response.json()

    async def start(self, server='ios'):
        result = await self.post('start', {'server': server})
        self.assertRegex(result['code'], '^[a-f0-9]{32}$')
        self.assertEqual(result['status'], 'generating')
        self.assertEqual(self.sessions[-1].server, server)
        return {'code': result['code']}

    async def wait_for_result(self, ticket):
        for _ in range(100):
            data = await self.post('state', ticket)
            if data['status'] != 'reading':
                return data
            await asyncio.sleep(.01)
        self.fail('conversion timed out')

    async def test_qr_confirm_read_claim_and_clear(self):
        async with self.client.get('/health') as response:
            self.assertEqual(await response.json(), {'ok': True})
        ticket = await self.start('android')
        sdk = self.sessions[0]
        sdk.phase = 'waiting_scan'
        data = await self.post('state', ticket)
        self.assertEqual(data, {'server': 'android', 'remaining': 99, 'status': 'waiting_scan',
                                'qr': 'data:image/svg+xml;base64,' + base64.b64encode(sdk.svg).decode()})
        self.assertNotIn('qr', await self.post('state', {**ticket, 'haveQr': True}))
        sdk.phase = 'waiting_confirm'
        self.assertEqual(await self.post('state', ticket),
                         {'server': 'android', 'remaining': 99, 'status': 'waiting_confirm'})
        claim = {**ticket, 'accountId': 'scan:android'}
        await self.post('claim', claim, 401, {})
        for sdk.phase in scan_service.READING:
            reading = await self.post('state', ticket)
            self.assertEqual((reading['status'], reading['server']), ('reading','android'))
        sdk.phase = 'complete'
        seen = await self.wait_for_result(ticket)
        self.assertTrue(sdk.cleared)
        self.assertGreater(seen.pop('remaining'), 0)
        self.assertEqual(seen, {'status': 'complete', 'server': 'android', 'name': '测试御主', 'lv': 123})
        self.snapshot.assert_called_once()
        self.assertEqual(self.snapshot.call_args.args[:2], (b'fake-export', 'android'))
        await self.post('claim', {**ticket, 'accountId': 'scan:ios'}, 401, {})
        await self.post('claim', claim, 403)
        await self.post('claim', claim, 403, {'X-Real-IP': '127.0.0.1'})
        with patch.object(asyncio.get_running_loop(), 'getaddrinfo', return_value=[]):
            await self.post('claim', claim, 403, {})
        for _ in range(2):
            self.assertEqual(await self.post('claim', claim, headers={}), {'stats': 'mock-private-stats'})
        await self.post('close', ticket)
        await self.post('close', ticket)
        self.assertEqual((await self.post('state', ticket))['status'], 'expired')
        await self.post('claim', claim, 401, {})

    async def test_reject_credentials_foreign_origin_and_malformed_input(self):
        for headers in ({}, {'Origin': 'null'}, {'Origin': ORIGIN + '.bad'}):
            await self.post('start', {'server': 'ios'}, 403, headers)
        for request in ([], {}, {'server': 'jp'}, {'server': 'ios', 'password': 'PRIVATE'},
                        {'server': 'ios', 'captcha': 'PRIVATE'}):
            await self.post('start', request, 400)
        self.assertFalse(self.sessions)
        await self.post('state', {'code': 'invalid'}, 400)
        await self.post('state', {'code': 'a' * 32, 'haveQr': 1}, 400)
        await self.post('claim', {'code': 'a' * 32, 'accountId': 'scan:ios'}, 401, {})
        async with self.client.post('/roll/scan/claim', json={}, headers=HEADERS) as response:
            self.assertEqual(response.status, 404)

    async def test_real_projection_from_synthetic_export(self):
        self.snapshot.side_effect = scan_snapshot
        ticket = await self.start()
        sdk = self.sessions[-1]
        fake = {'userGame': [{'userId': 123456, 'name': '模拟玩家', 'lv': 150, 'other': 'PRIVATE'}],
                'userSvt': [{'id': 1234, 'svtId': 100100, 'treasureDeviceLv1': 4, 'lv': 101}],
                'userSvtGrand': [{'userSvtId': 1234}], 'userSvtStorage': [{'id': 35, 'svtId': 9300010}]}
        sdk.export = json.dumps({'cache': {'replaced': fake}}).encode()
        sdk.phase = 'complete'
        result = await self.wait_for_result(ticket)
        self.assertEqual(result['name'], '模拟玩家')
        self.assertFalse(result.keys() & {'principal', 'stats', 'units', 'userId'})
        claim = await self.post('claim', {**ticket, 'accountId': 'scan:ios'}, headers={})
        raw = gzip.decompress(base64.b64decode(claim['stats'], validate=True))
        self.assertNotIn(b'PRIVATE', raw)
        doc = json.loads(raw)
        self.assertEqual(set(doc), {'greyRoll', 'principal', 'server', 'players'})
        self.assertRegex(doc['principal'], '^[a-f0-9]{64}$')
        unit = doc['players'][0]['units']['100100']
        self.assertEqual((unit['lv'], unit['np'], unit['grand'], unit['bondCes']), (101, 4, True, [9300010]))

    async def test_errors_never_expose_official_or_local_payload(self):
        for phase in ('error', 'expired', 'complete'):
            ticket = await self.start()
            sdk = self.sessions[-1]
            sdk.phase, sdk.error = phase, 'PRIVATE'
            self.snapshot.side_effect = ValueError('PRIVATE')
            data = await self.wait_for_result(ticket)
            self.assertEqual(data['status'], 'expired' if phase == 'expired' else 'error')
            self.assertTrue(sdk.cleared)
            self.assertNotIn('qr', data)

    async def test_expiry_concurrency_and_rate_limits(self):
        with patch.object(scan_service, 'SCAN_TTL', 0):
            expired = await self.start()
        self.assertEqual((await self.post('state', expired))['status'], 'expired')
        self.assertTrue(self.sessions[0].cleared)
        with patch.object(scan_service, 'MAX_JOBS', 1):
            first = await self.start()
            await self.post('start', {'server': 'ios'}, 429)
            await self.post('close', first)
            self.assertTrue(self.sessions[1].cleared)
        for _ in range(9):
            await self.start()
        await self.post('start', {'server': 'ios'}, 429)
        await self.client.close()
        self.assertTrue(all(s.cleared for s in self.sessions))

    async def test_cancel_during_conversion(self):
        entered, finish = threading.Event(), threading.Event()

        def blocking_snapshot(*args):
            entered.set()
            finish.wait(2)
            return 'mock-private-stats', '测试御主', 123

        self.snapshot.side_effect = blocking_snapshot
        ticket = await self.start()
        self.sessions[-1].phase = 'complete'
        try:
            self.assertEqual((await self.post('state', ticket))['status'], 'reading')
            self.assertTrue(await asyncio.to_thread(entered.wait, 1))
            self.assertTrue(self.sessions[-1].cleared)
            await self.post('close', ticket)
        finally:
            finish.set()
        await self.post('claim', {**ticket, 'accountId': 'scan:ios'}, 401, {})


if __name__ == '__main__':
    unittest.main()
