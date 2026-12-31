"""Poll encrypted binding requests; only this PC decrypts and stores credentials."""
import base64
import importlib.util
import json
import os
import threading
import signal
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from contextlib import contextmanager
import hashlib
import hmac
from pathlib import Path
import sys
import time
from Crypto.Cipher import AES, PKCS1_OAEP
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
common = module('connect_common', 'connect-common.py')
worker = module('cn_worker', 'fgo-cn-apple-worker.py')
jp_worker = module('jp_worker', 'fgo-jp-worker.py')
from astrbot_plugin_food_fgo.account_store import AccountStore
from astrbot_plugin_food_fgo.account_book import AccountBook
from astrbot_plugin_food_fgo.validated_binding import binding_attempt
from astrbot_plugin_food_fgo.process_lock import account_operation_lock,operation_lock
from astrbot_plugin_food_fgo.api_verification import request_verification
from fgo_local_exporter.errors import ExportError
from greyroll.roll_snapshot import pack_roster, roll_bond_ids


def decrypt(settings, envelope):
    if set(envelope) != {'key', 'iv', 'ciphertext'}:
        raise ValueError('Invalid envelope')
    decode = lambda key: base64.b64decode(envelope[key], validate=True)
    key = PKCS1_OAEP.new(RSA.import_key(settings['private_key']), hashAlgo=SHA256).decrypt(decode('key'))
    iv, encrypted = decode('iv'), decode('ciphertext')
    if len(iv) != 12 or not 16 <= len(encrypted) <= 6000:
        raise ValueError('Invalid payload')
    raw = AES.new(key, AES.MODE_GCM, nonce=iv).decrypt_and_verify(encrypted[:-16], encrypted[-16:])
    value = json.loads(raw)
    if value.get('server')=='jp':
        if set(value) not in ({'server','file'},{'server','file','accountId'}) or not isinstance(value.get('file'),str):raise ValueError('日服文件提交无效')
        from astrbot_plugin_food_fgo.jp_client import decode_account
        return {'server':'jp','jp':decode_account(base64.b64decode(value['file'],validate=True)),'accountId':value.get('accountId')}
    if (set(value) not in ({'account','password','server'},{'account','password','server','accountId'}) or value['server'] not in {'ios', 'android'}
            or not all(isinstance(value[k], str) and 1 <= len(value[k]) <= 256 for k in ('account', 'password'))):
        raise ValueError('Invalid credentials')
    return value


def export_friends(settings,job,ticket,book):
    """Only a QQ-confirmed ticket can choose a profile from its own catalogue."""
    digest=job['hash'];profile=book.resolve(ticket['member'],job.get('accountId'))
    if profile['server'] not in ('ios','android'):raise ValueError('好友导出目前支持国服安卓和 iOS。')
    with account_operation_lock(ROOT/'data/astrbot',profile['key']):
        def challenge(parameters):
            identifier=__import__('secrets').token_hex(16)
            common.relay(settings,'challenge',{'hash':digest,'challenge':{'id':identifier,'parameters':parameters,'expires':int(time.time())+180}})
            until=time.monotonic()+180
            while time.monotonic()<until:
                state=common.relay(settings,'verification',{'hash':digest,'id':identifier})
                if state.get('result'):return state['result']
                time.sleep(1.5)
            raise ExportError('PASSWORD_VERIFICATION_REQUIRED')
        exporter=module('friend_export','friend-export.py')
        store=book.store;record=None;params={};client=None
        try:
            # Query the friend endpoint directly with the saved session. A full
            # toplogin/statistics export is unnecessary for reading friends.
            for attempt in range(2):
                record=store.load(profile['key']) or {};session=record.get('game_session') or {}
                if session:
                    if session.get('server')!=profile['server'] or not session.get('friend_uid'):raise ValueError('绑定会话区服不一致，已停止导出。')
                    uid=str(session['friend_uid']);params=dict(session['params']);params['lastAccessTime']=str(int(time.time()))
                    config=worker.load_profile(Path(os.environ.get('FGO_PROTOCOL_FILE',worker.SOURCE/'game-protocol.json')))
                    client=worker.GameClient(config,session['server'])
                    root=exporter.fetch_friend_response(client,params)
                    reply=(root.get('response') or [{}])[0]
                    if str(reply.get('resCode')) in ('0','00') and not reply.get('fail'):
                        report=exporter.friend_report(root,uid)
                        break
                    detail=str((reply.get('fail') or {}).get('detail',''))
                    if str(reply.get('resCode'))!='88' and '301' not in detail:raise ValueError('官方好友接口未返回成功结果，请稍后重试。')
                if attempt:raise ValueError('游戏会话已失效，请重新授权所选账号。')
                state=worker.refresh_session(profile['key'],verification_callback=challenge,include_statistics=False)
                if state.get('kind')!='ready':raise ValueError(exporter.login_error_message(state))
            common.relay(settings,'finish',{'hash':digest,'status':'complete','message':profile['label']+'好友档案已就绪。','uid':uid,'server':profile['server'],'accounts':book.public(ticket['member']),'friendExport':{'data':base64.b64encode(exporter.workbook(report)).decode(),'uid':uid,'count':len(report['friends']),'other_count':len(report['other']),'capture_time':report['capture_time'],'rows':report['friends']+report['other']}})
        finally:
            params.clear()
            if record:record.clear()
            if client:client.__dict__.clear()


def strength_snapshot(payload):
    """Only pass the fields consumed by the web analysis, never login data."""
    import gzip
    root=json.loads(base64.b64decode(payload,validate=True))
    cache=root['cache']
    keep={
        'userGame':'name',
        'userSvt':'id svtId createdAt treasureDeviceLv1',
        'userSvtStorage':'id svtId createdAt treasureDeviceLv1',
        'userSvtCollection':'svtId totalGetNum status',
        'userGacha':'gachaId num createdAt',
        'userGachaDrawLog':'gachaId idx drawAt',
        'userGachaPickupCollateral':'gachaPickupCollateralGroupId type rarity getNum stackLoseNum createdAt updatedAt',
        'userSvtFirstGetTime':'svtId getTime',
        'userSvtCoin':'svtId updatedAt',
    }
    clean={'serverTime':cache.get('serverTime')}
    for phase in ('replaced','updated'):
        tables=cache.get(phase) or {}
        clean[phase]={}
        for table,names in keep.items():
            if table not in tables:continue
            fields=names.split()
            clean[phase][table]=[{k:r[k] for k in fields if k in r and isinstance(r[k],(int,str))}
                                 for r in tables[table]]
    # Only validated numeric tuples. Never forward raw history/user identifiers.
    pending=cache.get('summonPending')
    if type(pending) is int and pending>0:
        clean['summonPending']=pending
    for field in ('summonHistory','summonPartial'):
        history=[]
        for gid,n,seq in cache.get(field,[]):
            if type(gid) is int and type(n) is int and isinstance(seq,list) and len(seq)==n and all(
                isinstance(r,list) and len(r)==3 and all(type(v) is int for v in r) for r in seq):
                history.append([gid,n,seq])
        if history:
            clean[field]=history
    runs=[]
    for gid,n,offsets in cache.get('summonRuns',[]):
        if (type(gid) is int and type(n) is int and isinstance(offsets,list)
            and offsets and offsets[0]==0 and all(type(i) is int and 0<=i<n for i in offsets)
            and all(a<b for a,b in zip(offsets,offsets[1:]))):
            runs.append([gid,n,offsets])
    if runs:
        clean['summonRuns']=runs
    data=json.dumps({'cache':clean},separators=(',',':'),ensure_ascii=False).encode()
    if len(data)>16000000:raise ValueError('Snapshot too large')
    packed=base64.b64encode(gzip.compress(data,compresslevel=5)).decode()
    if len(packed)>460000:raise ValueError('Snapshot too large')
    return packed


def _roll_bond_ids():
    return roll_bond_ids(ROOT)


def grey_roll_snapshot(payload, *, server, member, token):
    cache = json.loads(base64.b64decode(payload, validate=True))['cache']
    return pack_roster(cache, server=server, member=member, token=token,
                       root=ROOT, bond_ids=_roll_bond_ids())[0]


def _read_allowed(job, ticket):
    # A preset must never change which data a QQ confirmation authorized.
    return (ticket.get('scope'), job.get('operation'), job.get('preset')) in (
        ('strength', 'strength', None), ('roll', 'roll', 'greyRoll'))


def _roll_error(job):
    return {'hash':job['hash'], 'status':'error', 'preset':'greyRoll',
            'message':'报菜名暂时无法读取图鉴，请回到报菜名页重新验证。'}


def export_account_snapshot(settings,job,ticket,book):
    roll = job.get('operation') == 'roll'
    state = _roll_error(job) if roll else {
        'hash':job['hash'],'status':'error','message':'暂时无法读取统计，请稍后重试。若需要游戏验证，请先在 QQ 发送「抓包」。'}
    try:
        selector=job.get('accountId')
        if not selector or not _read_allowed(job, ticket):raise ValueError()
        profile=book.resolve(ticket['member'],selector)
        if profile['id']!=selector:raise ValueError()
        key=profile['key']
        with account_operation_lock(ROOT/'data/astrbot',key):
            if ticket['expires']<=time.time() or book.resolve(ticket['member'],selector)['key']!=key:
                raise ValueError()
            if profile['server']=='jp':
                result=jp_worker.operate(key,statistics=True)
            elif profile['server'] in ('ios','android'):
                result=worker.statistics(key)
                if result.get('kind') in ('no_session','session_expired'):
                    result=worker.refresh_session(key,include_statistics=True)
            else:raise ValueError()
            if result.get('kind')=='statistics' and result.get('server')==profile['server']:
                if roll:
                    stats=grey_roll_snapshot(result['data'],server=profile['server'],
                                             member=ticket['member'],token=settings['token'])
                    state.update(message='报菜名图鉴已就绪。')
                else:
                    if profile['server'] in ('ios','android'):
                        result=worker.with_history(key,result)
                    stats=strength_snapshot(result['data'])
                    state.update(message='分析记录已就绪。')
                state.update(status='complete',accountId=selector,stats=stats)
    except Exception:
        pass  # Never expose account or game API diagnostics on a public page.
    common.relay(settings,'finish',state)


def process(settings, job):
    digest = job['hash']
    if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('Invalid ticket')
    path = common.DATA / 'tickets' / (digest + '.bin')
    ticket = common.read_secret(path)
    if ticket['expires'] < time.time():
        raise ValueError('Expired ticket')
    read = (ticket.get('scope') in ('strength', 'roll')
            or job.get('operation') in ('strength', 'roll') or job.get('preset') == 'greyRoll')
    if read:
        if not _read_allowed(job, ticket):
            raise ValueError('验证用途不符')
        export_account_snapshot(settings,job,ticket,AccountBook(ROOT/'data/astrbot'))
        return
    book=AccountBook(ROOT/'data/astrbot')
    if job.get('operation')=='friends':
        export_friends(settings,job,ticket,book)
        return
    if job.get('operation'):
        try:
            if job['operation']!='default':raise ValueError('仅管理员可解绑。')
            profile=book.resolve(ticket['member'],job.get('accountId'))
            with account_operation_lock(ROOT/'data/astrbot',profile['key']):
                book.action(ticket['member'],job['operation'],profile['id'])
            common.relay(settings,'finish',{'hash':digest,'status':'complete','message':'账号设置已更新。','accounts':book.public(ticket['member'])})
        except ValueError as error:
            common.relay(settings,'finish',{'hash':digest,'status':'error','message':str(error),'accounts':book.public(ticket['member'])})
        return
    value = decrypt(settings, job['envelope'])
    try:
        # Keep the candidate in memory. Active QQ bindings are committed only
        # after game login succeeds and a verified UID/session are available.
        with binding_attempt(book,ticket['member'],value) as attempt:
            store=attempt.store
            target=attempt.key
            value.clear()
            def challenge(parameters):
                identifier = __import__('secrets').token_hex(16)
                common.relay(settings, 'challenge', {'hash': digest, 'challenge': {
                    'id': identifier, 'parameters': parameters, 'expires': int(time.time()) + 180}})
                store.set_status(target, '等待绑定网页上的官方账号验证。')
                until = time.monotonic() + 180
                while time.monotonic() < until:
                    state = common.relay(settings, 'verification', {'hash': digest, 'id': identifier})
                    if state.get('result'):
                        return state['result']
                    time.sleep(1.5)
                raise ExportError('PASSWORD_VERIFICATION_REQUIRED')
            result = (jp_worker if attempt.value['server']=='jp' else worker).refresh_session(target, verification_callback=challenge, store_override=store, force_password=True)
            if result.get('kind') == 'ready':
                profile=attempt.commit(result)
                message = profile['label']+'绑定成功。回到 QQ 群 @青石小魔头 发送「兑换 '+profile['label']+'」即可。'
                state = {'status': 'complete', 'message': message, 'uid': result['friend_uid'],
                         'server': result['server'],'accountId':profile['id']}
            else:
                message = result.get('message', '接口登录未完成，请重新绑定。')
                state = {'status': 'error', 'message': message}
            store.set_status(target, message)
            common.relay(settings, 'finish', {'hash': digest, **state,'accounts':book.public(ticket['member'])})
    finally:
        value.clear()


def process_claimed(settings, job):
    try:
        process(settings, job)
    except Exception as error:
        try:
            state = _roll_error(job) if job.get('operation') == 'roll' else {
                'hash': job['hash'], 'status': 'error',
                'message': str(error) if isinstance(error,ValueError) else '绑定处理未完成，请重新获取绑定链接。'}
            common.relay(settings, 'finish', state)
        except Exception:
            print('Binding result relay unavailable.', flush=True)
    finally:
        job.clear()


def run_agent(settings, workers=10, stop=None):
    if not 1 <= workers <= 32:
        raise ValueError('CONNECT_BINDING_WORKERS must be between 1 and 32')
    stop = stop or threading.Event()
    active = set()
    # Only the dispatcher claims jobs; it never claims beyond available capacity.
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix='fgo-binding') as pool:
        while not stop.is_set():
            done = {future for future in active if future.done()}
            for future in done:
                future.result()
            active.difference_update(done)
            if len(active) >= workers:
                wait(active, timeout=.25, return_when=FIRST_COMPLETED)
                continue
            try:
                job = common.relay(settings, 'next', {})
                if job.get('hash'):
                    active.add(pool.submit(process_claimed, settings, job))
                else:
                    stop.wait(.5)
            except Exception:
                print('Binding relay temporarily unavailable; retrying.', flush=True)
                stop.wait(8)


if __name__ == '__main__':
    count = int(os.environ.get('CONNECT_BINDING_WORKERS', '10'))
    print(f'FGO connect agent started; binding workers={count}.', flush=True)
    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    signal.signal(signal.SIGINT, lambda *_: stopping.set())
    run_agent(common.config(), count, stopping)
