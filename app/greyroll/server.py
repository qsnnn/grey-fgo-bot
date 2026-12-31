"""A single-process, invitation-only GreyRoll server. No access or payload logging."""
import asyncio
import base64
import gzip
import io
import json
import os
import re
import time
from collections import defaultdict
from pathlib import Path
from aiohttp import web, ClientSession, ClientTimeout, ClientError
from room_core import Rooms, RoomError

PUBLIC = Path(__file__).resolve().parent / 'public'
ORIGIN = os.environ.get('GREY_ORIGIN', 'http://127.0.0.1:18757')
RELAY = os.environ.get('GREY_RELAY', 'http://127.0.0.1:6192')
SCAN = os.environ.get('GREY_SCAN', 'http://roll-scan:6199')
CATALOG = json.loads((PUBLIC/'catalog.json').read_bytes())
ACTIONS = {'create','join','mine','state','watch','replay','seat','kick','start','next','end','leave','upload','skip','fallback','invite','reveal','pace'}

async def claim(client, data):
    # Never accept a roster, QQ identity, or host flag from the browser.
    code, account = data.get('ticket'), data.get('accountId')
    if not isinstance(code,str) or not re.fullmatch('[a-f0-9]{32}',code) or not isinstance(account,str) or not 1<=len(account)<=120:
        raise RoomError('VERIFY','请先用本人 QQ 验证或哔哩哔哩扫码。',401)
    scan = account in ('scan:ios','scan:android')
    if account.startswith('scan:') and not scan:
        raise RoomError('VERIFY','扫码仅支持国服 iOS 和安卓。',401)
    url = SCAN+'/claim' if scan else RELAY+'/api/roll/result'
    async with client.post(url,json={'code':code,'accountId':account},
                           headers={} if scan else {'Origin':ORIGIN},allow_redirects=False) as resp:
        if resp.status!=200:
            raise RoomError('VERIFY','图鉴已过期，请重新读取。',401)
        result=await resp.json()
    buf=base64.b64decode(result['stats'],validate=True)
    with gzip.GzipFile(fileobj=io.BytesIO(buf)) as stream:
        doc=json.loads(stream.read(1024*1024))
    principal=doc['principal']
    if (doc.get('greyRoll')!=1 or not re.fullmatch('[a-f0-9]{64}',principal)
            or doc.get('server') not in ('jp','android','ios') or len(doc['players'])!=1
            or (scan and account!='scan:'+doc['server'])):
        raise RoomError('VERIFY','请重新验证图鉴。',401)
    return principal,doc['players'][0],('JP' if doc['server']=='jp' else 'CN')

def create_app(claim_profile=claim):
    rooms=Rooms(CATALOG)
    events={}
    rates=defaultdict(int)
    used={}
    pending=set()
    claims=asyncio.Semaphore(12)
    in_flight=defaultdict(int)
    def wake(code):
        batch=events.pop(code,None)
        if batch:batch[0].set()

    async def timers():
        # A single clock for all rooms, including clients asleep in background tabs.
        while True:
            await asyncio.sleep(.05)
            for code in rooms.tick():
                wake(code)
    @web.middleware
    async def headers(request, handler):
        try:
            r=await handler(request)
        except RoomError as e:
            r=web.json_response({'error':str(e),'kind':e.code},status=e.status)
        except web.HTTPException as exc:
            r=web.json_response({'error':'请求无效'},status=exc.status)
        except (ClientError,TimeoutError):
            r=web.json_response({'error':'暂时无法读取账号，请稍后重试。'},status=503)
        except Exception:
            r=web.json_response({'error':'数据不完整，请稍后重试。'},status=400)
        r.headers.update({'X-Robots-Tag':'noindex, nofollow','Cache-Control':'no-store',
                          'X-Content-Type-Options':'nosniff','Referrer-Policy':'strict-origin',
                          'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
        if r.status==200 and request.path.endswith('.webp'):
            r.headers['Cache-Control']='public,max-age=86400'
        return r

    app=web.Application(middlewares=[headers],client_max_size=2048)

    async def cleanup():
        while True:
            await asyncio.sleep(30)
            rooms.expire()
            for k,t in list(used.items()):
                if t<time.monotonic():used.pop(k,None)
            rates.clear()
    async def lifetime(app):
        nonlocal client
        async with ClientSession(timeout=ClientTimeout(total=8),trust_env=False) as client:
            tasks=(asyncio.create_task(cleanup()),asyncio.create_task(timers()))
            try: yield
            finally:
                for task in tasks:task.cancel()
                await asyncio.gather(*tasks,return_exceptions=True)
    client=None
    app.cleanup_ctx.append(lifetime)

    async def page(request):
        name=request.match_info.get('name','index.html')
        if name not in ('index.html','cards.webp','bonds.webp','catalog.json','app.js','style.css','fx.js',
                        'replay.js','replay.css','video.js'):
            raise web.HTTPNotFound()
        return web.FileResponse(PUBLIC/name)
    async def api(req):
        act=req.match_info['action']
        if act not in ACTIONS or req.headers.get('Origin')!=ORIGIN or req.content_type!='application/json':
            raise RoomError('ORIGIN','请在原网页中操作。',403)
        data=await req.json()
        if not isinstance(data,dict):
            raise RoomError('INVALID','输入格式有误。')
        ip=req.headers.get('X-Real-IP',req.remote)
        if act in ('create','join'):
            rates[ip]+=1
            if rates[ip]>100 or len(pending)>=200:
                raise RoomError('LIMIT','加入请求较多，请稍后重试。',429)
            code=data.get('ticket')
            if not isinstance(code,str) or len(code)>80 or code in pending or code in used:
                raise RoomError('VERIFY','本次验证已使用，请重新确认。',401)
            pending.add(code)
            try:
                await asyncio.wait_for(claims.acquire(),timeout=10)
                try:
                    principal,player,region=await claim_profile(client,data)
                finally:
                    claims.release()
                data['region']=region
                out=rooms.call(act,data,principal,player)
                used[code]=time.monotonic()+910
            finally:
                pending.discard(code)
        elif act=='replay':
            # A read-only, paginated host download. Never wake long polls for
            # it, and keep its request budget separate from live gameplay.
            rates['replay',ip]+=1
            if rates['replay',ip]>480:
                raise RoomError('LIMIT','回放同步较频繁，请稍后重试。',429)
            result=rooms.call(act,data)
            response=web.json_response(result,dumps=lambda v:json.dumps(v,ensure_ascii=False,separators=(',',':')))
            response.enable_compression()
            return response
        elif act=='watch':
            # Separate 30-second budgets for public reads, failed invites and admin logins.
            rates['watch',ip]+=1
            if rates['watch',ip]>1800 or rates['miss',ip]>=30:
                raise RoomError('LIMIT','参观请求较多，请稍后重试。',429)
            if data.keys()-{'code','since'} or ('since' in data and type(data['since']) is not int):
                raise RoomError('INVALID','参观只需输入房间邀请码。')
            try:
                out=rooms.call(act,data)
            except RoomError:
                rates['miss',ip]+=1
                raise
        else:
            out=rooms.call(act,data)
        if act in ('state','watch') and out['version']==data.get('since') and out['phase']!='ended':
            # Share the room's wake-up event, but reserve separate polling capacity for spectators.
            key=out['code']
            if act=='watch':
                limits=((('watch-ip',ip),64),(('watch-room',key),128),('watch-total',500))
                message='当前参观人数较多，请稍后重试。'
            else:
                limits=(((key,out['seat']),3),)
                message='请关闭重复打开的页面。'
            if any(in_flight.get(k,0)>=limit for k,limit in limits):
                raise RoomError('LIMIT',message,429)
            batch=events.setdefault(key,[asyncio.Event(),0])
            batch[1]+=1
            for k,_ in limits:in_flight[k]+=1
            try:
                try:await asyncio.wait_for(batch[0].wait(),timeout=11)
                except asyncio.TimeoutError:pass
                out=rooms.call(act,data)
            finally:
                for k,_ in limits:
                    in_flight[k]-=1
                    if not in_flight[k]:del in_flight[k]
                batch[1]-=1
                if not batch[1] and events.get(key) is batch:
                    events.pop(key,None)
            if out['version']==data.get('since'):
                out={'unchanged':True}
        elif act not in ('state','watch','mine'):
            wake(out['code'])
        # Aggregate test counters only. Never print player details, room codes or tickets.
        if out.get('practice') and out.get('seats'):
            seats=[s for s in out['seats'] if s['status']!='empty']
            done=sum(s['status']!='waiting' for s in seats)
            if act in ('create','start','next','upload','skip','fallback','reveal') or (
                act=='state' and out['phase']=='playing' and done==len(seats)):
                print('roll-practice',act,'round',out['round'],'responses',done,'of',len(seats),
                      'timed',out['timedCount'],flush=True)
        return web.json_response(out)

    app.router.add_get('/roll/',page)
    app.router.add_get('/roll/{name}',page)
    app.router.add_post('/roll/api/{action}',api)
    return app

if __name__=='__main__':
    production=ORIGIN.startswith('https://')
    web.run_app(create_app(),host='0.0.0.0' if production else '127.0.0.1',
                port=6198 if production else 18757,access_log=None,handler_cancellation=True)
