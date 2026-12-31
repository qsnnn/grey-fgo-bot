"""Temporary, in-memory QR login for GreyRoll. Only the room service can claim a roster."""
import asyncio
import base64
import os
import re
import secrets
import socket
import threading
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from aiohttp import web


SCAN_TTL = 360
RESULT_TTL = 300
MAX_JOBS = 50
ERRORS = {
    'SDK_QR_POLL_FAILED': '扫码已取消或授权被拒绝，请重新扫码。',
    'GAME_REJECTED_88': '游戏登录未通过，请核对区服后重新扫码。',
    'REMOTE_REQUEST_FAILED': '连接官方服务失败，请稍后重试。',
}
READING = {'game_handoff', 'game_initialization', 'fetching_statistics', 'filtering_statistics'}
EXPIRED = '本次扫码已过期，请重新生成二维码。'
FAILED = '未能完整读取图鉴，请核对区服后重新扫码。'


def limited_client(client_class, limit=3):
    # The SDK runs each QR session on a different thread. Only the large
    # profile fetch and decode need a slot, never the wait for a phone.
    slots = threading.BoundedSemaphore(limit)

    class RoomClient(client_class):
        def statistics(self, user, progress, cancelled):
            while not cancelled():
                if slots.acquire(timeout=.25):
                    try:
                        if not cancelled():
                            return super().statistics(user, progress, cancelled)
                    finally:
                        slots.release()
            raise RuntimeError('Scan cancelled')

    return RoomClient


@dataclass(repr=False)
class Job:
    server: str
    session: object
    deadline: float
    status: str = 'generating'
    message: str = ''
    stats: str = ''
    name: str = ''
    lv: int | str = ''
    conversion: asyncio.Task | None = None

    def release(self):
        if self.session is not None:
            self.session.clear()
            self.session = None

    def stop(self):
        self.release()
        if self.conversion:
            self.conversion.cancel()
        self.stats = self.name = self.lv = ''

    def fail(self, message=FAILED):
        self.release()
        self.status = 'expired' if message == EXPIRED else 'error'
        self.message = message
        self.deadline = time.monotonic() + 25


def error(status, text):
    return web.json_response({'error': text}, status=status)


def create_app(factory, snapshot, *, origin, room_host='greyroll'):
    if not origin or origin == 'null':
        raise ValueError('GREY_ORIGIN is required')
    jobs = {}
    rates = Counter()
    secret = secrets.token_hex(32)
    converting = asyncio.Semaphore(3)

    async def convert(job, raw):
        try:
            async with converting:
                stats, name, lv = await asyncio.to_thread(snapshot, raw, job.server, secret)
            if not stats or not isinstance(name, str) or type(lv) not in (int, str):
                raise ValueError()
            job.stats, job.name, job.lv = stats, name, lv
            job.deadline = time.monotonic() + RESULT_TTL
            job.status = 'complete'
        except Exception:
            job.fail()

    def poll(job, want_qr=False):
        # The SDK runs in its own thread. Read phase and the matching payload atomically.
        session = job.session
        extra = {}
        if session is not None:
            try:
                with session.lock:
                    state = session.state()
                    phase = state['phase']
                    if phase == 'complete':
                        raw = session.export
                        job.release()
                        job.status = 'reading'
                        job.conversion = asyncio.create_task(convert(job, raw))
                    elif phase in READING:
                        job.status = 'reading'
                        if phase == 'game_handoff':
                            extra['message'] = '手机已确认，正在等待读取个人图鉴…'
                    elif phase in ('waiting_scan', 'waiting_confirm', 'generating'):
                        job.status = phase
                        if phase != 'generating':
                            extra['remaining'] = state['remaining_seconds']
                        if phase == 'waiting_scan' and want_qr and session.svg:
                            extra['qr'] = 'data:image/svg+xml;base64,' + base64.b64encode(session.svg).decode('ascii')
                    elif phase in ('expired', 'cleared'):
                        job.fail(EXPIRED)
                    else:
                        job.fail(ERRORS.get(state.get('error'), FAILED))
            except Exception:
                job.fail()
        if job.status == 'complete':
            extra.update(name=job.name, lv=job.lv, remaining=max(0, int(job.deadline - time.monotonic())))
        elif job.message:
            extra['message'] = job.message
        return {'status': job.status, 'server': job.server, **extra}

    def find(code):
        job = jobs.get(code)
        if job and time.monotonic() >= job.deadline:
            jobs.pop(code).stop()
            return None
        return job

    async def sweep():
        reset = time.monotonic() + 60
        while True:
            await asyncio.sleep(1)
            if time.monotonic() >= reset:
                rates.clear()
                reset = time.monotonic() + 60
            # Release credentials and raw exports even when the browser has gone away.
            for code in list(jobs):
                job = find(code)
                if job and job.session is not None:
                    poll(job)

    async def lifetime(app):
        task = asyncio.create_task(sweep())
        try:
            yield
        finally:
            task.cancel()
            tasks = [task]
            for job in jobs.values():
                job.stop()
                if job.conversion:
                    tasks.append(job.conversion)
            jobs.clear()
            await asyncio.gather(*tasks, return_exceptions=True)

    @web.middleware
    async def private(req, handler):
        try:
            response = await handler(req)
        except web.HTTPException as exc:
            response = error(exc.status, '请求无效。')
        except (ValueError, LookupError):
            response = error(400, '输入格式有误。')
        except Exception:
            response = error(503, '暂时无法读取图鉴，请稍后重试。')
        response.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                                 'Referrer-Policy': 'no-referrer', 'Content-Security-Policy': "default-src 'none'"})
        return response

    async def internal(req):
        # Docker network only. Never trust caller-supplied proxy headers on this endpoint.
        if any(h in req.headers for h in ('Origin', 'X-Real-IP', 'X-Forwarded-For', 'Forwarded')):
            return False
        addrs = await asyncio.get_running_loop().getaddrinfo(room_host, None, type=socket.SOCK_STREAM)
        return any(req.remote == addr[4][0] for addr in addrs)

    async def health(req):
        return web.json_response({'ok': True})

    async def api(req):
        action = req.path.rsplit('/', 1)[-1]
        if action == 'claim':
            if not await internal(req):
                return error(403, '不允许访问。')
        elif req.headers.getall('Origin', []) != [origin]:
            return error(403, '请在原网页中操作。')
        if req.content_type != 'application/json' or req.query_string:
            return error(400, '请求无效。')
        ip = req.headers.get('X-Real-IP', req.remote)
        key = (action, ip)
        rates[key] += 1
        if rates[key] > {'start': 12, 'state': 900, 'close': 90, 'claim': 300}[action]:
            return error(429, '请求过于频繁，请稍后重试。')
        data = await req.json()
        if not isinstance(data, dict):
            return error(400, '输入格式有误。')
        if action == 'start':
            server = data.get('server')
            if set(data) != {'server'} or server not in ('ios', 'android'):
                return error(400, '请选择国服 iOS 或安卓。')
            if len(jobs) >= MAX_JOBS:
                return error(429, '扫码人数较多，请稍后重试。')
            job = Job(server, factory(), time.monotonic() + SCAN_TTL)
            job.session.phase = 'ready'
            try:
                job.session.start(server)
            except Exception:
                job.stop()
                return error(503, '暂时无法生成二维码，请稍后重试。')
            code = secrets.token_hex(16)
            jobs[code] = job
            return web.json_response({'code': code, 'status': 'generating'})
        code = data.get('code')
        if not isinstance(code, str) or not re.fullmatch('[a-f0-9]{32}', code):
            return error(400, '请重新扫码。')
        job = find(code)
        if action == 'claim':
            if not job or set(data) != {'code', 'accountId'} or data['accountId'] != 'scan:' + job.server or job.status != 'complete':
                return error(401, '请完成本人扫码并确认区服。')
            # The room server consumes the ticket only after seating succeeds.
            return web.json_response({'stats': job.stats})
        if action == 'close':
            if set(data) != {'code'}:
                return error(400, '输入格式有误。')
            if job:
                jobs.pop(code).stop()
            return web.json_response({'ok': True})
        if data.keys() - {'code', 'haveQr'} or type(data.get('haveQr', False)) is not bool:
            return error(400, '输入格式有误。')
        if not job:
            return web.json_response({'status': 'expired', 'message': EXPIRED})
        return web.json_response(poll(job, not data.get('haveQr')))

    app = web.Application(middlewares=[private], client_max_size=1024)
    app.cleanup_ctx.append(lifetime)
    app.router.add_get('/health', health)
    app.router.add_post('/claim', api)
    app.router.add_post('/roll/scan/{action:start|state|close}', api)
    return app


if __name__ == '__main__':
    from fgo_local_exporter.game_profile import load_profile
    from fgo_local_exporter import login_session
    from roll_snapshot import scan_snapshot

    profile = load_profile(Path(os.environ['FGO_PROTOCOL_FILE']))
    if profile is None:
        raise SystemExit('Missing game profile')
    # The SDK uses a module-level client class. This process serves only GreyRoll.
    login_session.GameClient = limited_client(login_session.GameClient)
    app = create_app(lambda: login_session.LoginSession(profile), scan_snapshot, origin=os.environ['GREY_ORIGIN'],
                     room_host=os.environ.get('GREY_ROOM_HOST', 'greyroll'))
    web.run_app(app, host='0.0.0.0', port=6199, access_log=None, handler_cancellation=True)
