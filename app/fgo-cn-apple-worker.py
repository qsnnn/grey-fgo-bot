"""Exchange one CN bronze apple using this QQ user's encrypted game session."""

import argparse
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
import urllib.parse

from astrbot_plugin_food_fgo.account_store import AccountStore
from astrbot_plugin_food_fgo.login_errors import login_failure
from astrbot_plugin_food_fgo.api_verification import request_verification
from astrbot_plugin_food_fgo.process_lock import account_operation_lock
from astrbot_plugin_food_fgo.platform_paths import exporter_source


PROJECT = Path(__file__).resolve().parent
SOURCE = exporter_source()
sys.path.insert(0, str(SOURCE / 'src'))

from fgo_local_exporter.errors import ExportError
from fgo_local_exporter.game_profile import load_profile
from fgo_local_exporter.protocol import GameClient
from fgo_local_exporter.statistics import decode_response, export_statistics
from astrbot_plugin_food_fgo.cn_password_client import PasswordGameClient


def capture_session(record, statistics_server=None):
    """An explicit cross-region capture must not overwrite the exchange binding."""
    default_server = record.get('server') or record.get('game_session', {}).get('server')
    server = statistics_server or default_server
    isolated = statistics_server is not None and server != default_server
    session = ((record.get('capture_sessions') or {}).get(server, {}) if isolated
               else record.get('game_session', {}))
    return server, session, isolated


def refresh_session(member, notify=None, verification_callback=None, include_statistics=False, statistics_server=None, force_password=False, store_override=None):
    """Authenticate the selected QQ binding directly against the official SDK."""
    store = store_override if store_override is not None else AccountStore(PROJECT / 'data' / 'astrbot' / 'fgo-credentials')
    record = store.load(member)
    if record is None:
        return {'kind': 'no_session', 'message': '请先私聊绑定兑换账号。'}
    user = {}
    sdk_user = {}
    client = None
    started = time.monotonic()
    try:
        if statistics_server is not None and not include_statistics:
            return {'kind': 'result', 'message': '指定区服仅用于抓包，不用于兑换。'}
        server, previous, isolated = capture_session(record, statistics_server)
        if server not in {'ios', 'android'}:
            return {'kind': 'result', 'message': '请先私聊选择国服iOS或国服安卓。'}
        expected_uid = previous.get('friend_uid') if previous.get('server') == server else None

        class BootstrapClient(PasswordGameClient):
            last_sdk = None

            def _password_sdk_candidate(self, path, extra):
                value = super()._password_sdk_candidate(path, extra)
                self.last_sdk = {'step': path, 'code': str(value.get('code')),
                                 'fields': sorted(value.keys())}
                message = value.get('message') or value.get('server_message')
                if isinstance(message, str):
                    for private in (record.get('account'), record.get('password')):
                        if private:
                            message = message.replace(private, '[redacted]')
                    self.last_sdk['message'] = message[:256]
                return value

            def _game(self, path, params):
                result = super()._game(path, params)
                if params.get('key') == 'toplogin':
                    self.session_params = dict(params)
                    self.login_root = result[0]
                return result

        profile = load_profile(Path(os.environ.get('FGO_PROTOCOL_FILE',SOURCE / 'game-protocol.json')))
        if profile is None:
            return {'kind': 'result', 'message': '国服接口配置缺失，本次未兑换。'}
        client = BootstrapClient(profile, server)
        if not record.get('account') or not record.get('password'):
            return {'kind': 'result', 'message': '请先在私聊绑定账号密码。'}
        callback = verification_callback or ((lambda parameters: request_verification(parameters, notify)) if notify else None)
        cached_sdk=(record.get('sdk_session') or {}).get('user')
        login_source='password'
        statistics_body=None
        if (not force_password and isinstance(cached_sdk,dict) and str(cached_sdk.get('uid','')).isdigit()
                and isinstance(cached_sdk.get('access_key'),str) and cached_sdk['access_key']):
            sdk_user=dict(cached_sdk)
            stages=[]
            try:
                statistics_body,_preview=client.statistics(dict(sdk_user),stages.append,lambda:False)
                login_source='sdk_session'
            except ExportError as error:
                # Only an official handoff rejection invalidates the SDK token.
                # Network failures and later game failures do not trigger a CAPTCHA.
                if stages and stages[-1]=='game_handoff' and (
                        error.code.startswith('GAME_REJECTED') or error.code=='GAME_RESPONSE_INVALID'):
                    sdk_user.clear()
                    record.pop('sdk_session',None)
                    store._write(member,record)
                    client=BootstrapClient(profile,server)
                else:
                    raise
        if statistics_body is None:
            user = client.authenticate_password(record['account'], record['password'],
                                                challenge_callback=callback)
            sdk_user=dict(user)
            statistics_body, _preview = client.statistics(user, lambda stage: None, lambda: False)
        root = client.login_root
        game = root['cache']['replaced']['userGame'][0]
        friend_uid = str(game['friendCode'])
        if expected_uid and friend_uid != expected_uid:
            return {'kind': 'result', 'message': '登录角色与当前绑定不一致，本次未兑换。'}
        token = root['response'][0]['usk']
        params = client.session_params
        params['usk'] = hashlib.md5((profile.session_prefix + str(token)).encode()).hexdigest()
        items = root.get('cache', {}).get('replaced', {}).get('userItem', [])
        apple = next((item.get('num') for item in items if str(item.get('itemId')) == '104'), None)
        session = {'server': server, 'friend_uid': friend_uid,
                   'params': params, 'action_ready': True, 'saved_at': time.time(), 'apple_count': apple}
        record['sdk_session']={'user':dict(sdk_user),'saved_at':time.time()}
        if isolated:
            record.setdefault('capture_sessions', {})[server] = session
        else:
            record['server'] = server
            record['game_session'] = session
        store._write(member, record)
        if include_statistics:
            return {'kind': 'statistics', 'server': server, 'friend_uid': friend_uid,
                    'data': base64.b64encode(statistics_body).decode('ascii'), 'transport': 'direct_api'}
        return {'kind': 'ready', 'server': server, 'friend_uid': friend_uid,
                'apple_count': apple, 'login_seconds': round(time.monotonic() - started, 3),
                'login_source':login_source,
                'transport': 'direct_api'}
    except ExportError as error:
        state={'kind':'result','error':error.code,'transport':'direct_api','sdk_diagnostic':getattr(client,'last_sdk',None)}
        state.update(login_failure(state))
        return state
    except Exception:
        state={'kind':'result','error':'LOGIN_INTERRUPTED','transport':'direct_api'}
        state.update(login_failure(state))
        return state
    finally:
        user.clear()
        sdk_user.clear()
        record.clear()


def statistics(member, statistics_server=None):
    """Read the current QQ binding's login tables; never submit a purchase."""
    store = AccountStore(PROJECT / 'data/astrbot/fgo-credentials')
    record = store.load(member)
    params = {}
    if not record:
        return {'kind': 'no_session'}
    try:
        server, session, _isolated = capture_session(record, statistics_server)
        if (not session or session.get('server') != server
                or not all((session.get('params') or {}).get(key) for key in ('userId', 'usk'))):
            return {'kind': 'session_expired'}
        profile = load_profile(Path(os.environ.get('FGO_PROTOCOL_FILE',SOURCE / 'game-protocol.json')))
        if profile is None:
            return {'kind': 'result', 'message': '本机统计接口配置缺失。'}
        client = GameClient(profile, session['server'])
        params = dict(session['params'])
        params.update(key='toplogin', lastAccessTime=str(int(time.time())))
        query = urllib.parse.urlencode({'_userId': params['userId'], '_key': 'toplogin'})
        root = decode_response(client._request(client.game_url + '/rongame_beta/rgfate/60_1001/ac.php?' + query, params))
        rows = root.get('response', [])
        login = next((row for row in rows if row.get('nid') == 'login'), None)
        if not login:
            return {'kind': 'session_expired'}
        if str(login.get('resCode')) not in {'0', '00'} or login.get('fail'):
            return {'kind': 'session_expired'}
        game = root['cache']['replaced']['userGame'][0]
        if str(game['friendCode']) != session['friend_uid']:
            return {'kind': 'result', 'message': '统计返回的角色与当前 QQ 绑定不一致，已停止出图。'}
        if login.get('usk'):
            params['usk'] = hashlib.md5((profile.session_prefix + str(login['usk'])).encode()).hexdigest()
        session['params'] = params
        session['saved_at'] = time.time()
        store._write(member, record)
        body, _preview = export_statistics(root)
        return {'kind': 'statistics', 'server': session['server'], 'friend_uid': session['friend_uid'],
                'data': base64.b64encode(body).decode('ascii'), 'transport': 'direct_api'}
    except ExportError as error:
        return {'kind': 'result', 'message': '国服统计读取未完成，请稍后重试。', 'error': error.code}
    except Exception:
        return {'kind': 'result', 'message': '国服统计读取中断，请稍后重试。'}
    finally:
        params.clear()
        record.clear()


def maximum_exchange(game, items, now):
    maximum = int(game['actMax'])
    recover_at = int(game['actRecoverAt'])
    carry = int(game.get('carryOverActPoint', 0))
    ap = max(0, min(maximum, maximum - math.ceil((recover_at - now) / 300))) + max(0, carry)
    saplings = next((int(item['num']) for item in items if str(item.get('itemId')) == '103'), 0)
    return min(ap // 40, max(0, saplings)), ap, max(0, saplings)


def exchange(member, quantity=1, server_override=None):
    from astrbot_plugin_food_fgo.tree_tasks import ap_resources
    store = AccountStore(PROJECT / 'data' / 'astrbot' / 'fgo-credentials')
    record = store.load(member)
    if server_override is not None and server_override not in {'ios','android'}:
        if record:record.clear()
        return {'kind':'result','message':'兑换测试区服无效，本次未兑换。'}
    selected_server,session,isolated=capture_session(record,server_override) if record else (None,None,False)
    if not session or not all((session.get('params') or {}).get(key) for key in ('userId', 'usk')):
        if record:record.clear()
        return {'kind': 'no_session'}
    params = {}
    submitted = False
    resources = None
    items = []
    try:
        if session.get('server') not in {'android', 'ios'} or not session.get('friend_uid'):
            return {'kind': 'session_expired'}
        if session['server']!=selected_server or (not isolated and record.get('server') and record['server'] != session['server']):
            return {'kind': 'session_expired'}
        profile = load_profile(Path(os.environ.get('FGO_PROTOCOL_FILE',SOURCE / 'game-protocol.json')))
        if profile is None:
            return {'kind': 'result', 'message': '国服接口配置缺失，本次未兑换。'}
        client = GameClient(profile, session['server'])
        params = dict(session['params'])

        def request(action):
            params['key'] = action
            query = urllib.parse.urlencode({'_userId': params['userId'], '_key': action})
            raw = client._request(
                client.game_url + '/rongame_beta/rgfate/60_1001/ac.php?' + query, params,
            )
            return decode_response(raw)

        def save_session(response=None):
            if response and response.get('usk'):
                params['usk'] = hashlib.md5(
                    (profile.session_prefix + str(response['usk'])).encode()
                ).hexdigest()
            session['params'] = {key: value for key, value in params.items()
                                 if key not in {'id', 'num'}}
            session['action_ready'] = True
            session['saved_at'] = time.time()
            store._write(member, record)

        if quantity == 'all' or not session.get('action_ready'):
            params['lastAccessTime'] = str(int(time.time()))
            initial = request('toplogin')
            row = initial['response'][0]
            cache = initial.get('cache', {}).get('replaced', {})
            game = (cache.get('userGame') or [{}])[0]
            if (str(row.get('resCode')) not in {'0', '00'} or row.get('fail')
                    or str(game.get('friendCode')) != session['friend_uid'] or not row.get('usk')):
                return {'kind': 'session_expired'}
            items = cache.get('userItem', [])
            if 'actMax' in game and 'actRecoverAt' in game:
                resources = ap_resources(game,items)
            session['apple_count'] = next((item.get('num') for item in items
                                            if str(item.get('itemId')) == '104'), 0)
            save_session(row)
            if quantity == 'all':
                quantity, ap, saplings = maximum_exchange(game, items, int(time.time()))
                if quantity == 0:
                    reason = (f'当前 AP 不足 40（约 {ap} AP）' if ap < 40
                              else '当前没有青铜树苗')
                    return {'kind': 'result', 'message': reason + '，本次未兑换。', 'exchanged': 0, 'resources':resources}

        if type(quantity) is not int or quantity < 1:
            return {'kind': 'result', 'message': '兑换数量无效，本次未兑换。'}

        params.update(lastAccessTime=str(int(time.time())), id='13000000', num=str(quantity))
        submitted = True
        root = request('shoppurchase')
        rows = root.get('response', [])
        purchases = [value for value in rows if value.get('nid') in {'purchase', 'shoppurchase'}]
        failures = [value for value in rows if value.get('fail') or str(value.get('resCode')) not in {'0', '00'}]
        if len(purchases) == 1:
            row = purchases[0]
        elif failures:
            row = failures[0]
        elif len(rows) == 1:
            row = rows[0]
        else:
            return {'kind': 'result', 'message': '兑换请求已发出，服务器响应无法确认。请先核对游戏库存。'}
        fail = row.get('fail') or {}
        detail = str(fail.get('detail', ''))
        if 'AP不足' in detail or '行动力不足' in detail:
            save_session(row)
            return {'kind': 'result', 'message': '当前 AP 不足 40，本次未兑换。'}
        if str(row.get('resCode')) == '88' or '错误代码（301）' in detail:
            return {'kind': 'session_expired'}
        success = row.get('success') or {}
        if (str(row.get('resCode')) in {'0', '00'} and not fail
                and row.get('nid') in {'purchase', 'shoppurchase'}
                and str(success.get('purchaseNum', success.get('PurchaseNum'))) == str(quantity)):
            save_session(row)
            counts = []
            for section in ('updated', 'replaced'):
                counts.extend(root.get('cache', {}).get(section, {}).get('userItem', []))
            apple = next((item.get('num') for item in counts
                          if str(item.get('itemId')) == '104'), None)
            message = f'国服接口已确认兑换 {quantity} 个青铜果实。'
            if apple is not None and str(apple).isdigit():
                message += '当前持有 ' + str(apple) + ' 个。'
            before = session.get('apple_count')
            if apple is not None:
                session['apple_count'] = apple
                store._write(member, record)
            if resources:
                merged={str(i['itemId']):i for i in items}
                for item in counts:merged[str(item['itemId'])]=item
                games=[]
                for section in ('updated','replaced'):games.extend(root.get('cache',{}).get(section,{}).get('userGame',[]))
                current=next((g for g in games if 'actMax' in g and 'actRecoverAt' in g),None)
                if current:resources=ap_resources(current,list(merged.values()))
                else:
                    after_ap=max(0,resources['ap']-quantity*40);now=time.time()
                    full=(resources['full_at']+quantity*40*300 if resources['ap']<resources['ap_max'] else now+max(0,resources['ap_max']-after_ap)*300)
                    resources.update(ap=after_ap,saplings=max(0,resources['saplings']-quantity),apples=int(apple) if apple is not None else None,full_at=full,next40_at=max(now,full-(resources['ap_max']-40)*300),estimated=True)
            return {'kind': 'result', 'message': message, 'confirmed': True,
                    'exchanged': quantity, 'apple_before': before, 'apple_after': apple,
                    'friend_uid': session['friend_uid'], 'resources':resources}
        if row.get('nid') == 'login':
            return {'kind': 'session_expired'}
        return {'kind': 'result', 'message': '服务器未确认兑换成功。请先核对游戏库存，暂勿重复提交。',
                'game_diagnostic': {'nid': row.get('nid'), 'resCode': row.get('resCode'),
                                    'success_fields': sorted(success.keys())}}
    except ExportError:
        message = ('兑换请求已发出，但网络结果无法确认。请先核对库存，暂勿重复提交。'
                   if submitted else '国服会话读取失败，本次未提交兑换。')
        return {'kind': 'result', 'message': message}
    except Exception:
        message = ('兑换请求已发出，结果无法确认。请先核对库存，暂勿重复提交。'
                   if submitted else '国服会话配置无效，本次未提交兑换。')
        return {'kind': 'result', 'message': message}
    finally:
        params.clear()
        if record:
            record.clear()


class SummonArchive:
    """Private per-binding ledger. Caller holds account_operation_lock."""
    def __init__(self, project, member, server, uid):
        self.key = json.dumps([member, server, str(uid)], separators=(',', ':'))
        self.store = AccountStore(project / 'data/astrbot/summon-history')
        if os.name == 'posix':
            self.store.directory.chmod(0o700)
        self.state = self.store.load(self.key) or {'member': self.key, 'server': server, 'pools': {}}
        self.pools = self.state['pools']

    def save(self):
        self.store._write(self.key, self.state)

    def merge(self, rows, counts, starts, requested):
        # The response is newest batch first. idx includes bonus items and
        # changes after another roll. Never use it as a persistent identifier.
        batches = {}
        ordered = sorted(rows, key=lambda x: int(x['idx']))
        contiguous = all(int(b['idx']) == int(a['idx'])+1 for a,b in zip(ordered,ordered[1:]))
        for r in ordered:
            if int(r['giftType']) != 1 or int(r.get('gachaExtraGiftBonusType') or 0):
                continue
            gid, stamp = str(int(r['gachaId'])), int(r['createdAt'])
            if gid not in counts or not stamp or int(r['num']) != 1:
                continue
            flag = r.get('isHitPickupCollateral')
            pity = 1 if flag in (1,'1',True) else 0 if flag in (0,'0',False) else -1
            batch = str(int(r['userGachaHistoryId']))
            batches.setdefault((gid,stamp,batch), []).append([int(r['objectId']),pity])
        changed = set()
        previous = {}
        for (gid, stamp, batch), cards in reversed(list(batches.items())):
            pool = self.pools.setdefault(gid, {})
            old = pool.setdefault('batches', {})
            k = str(stamp)+'/'+batch
            # If an earlier response cut off the oldest batch, keep the longest version.
            if k not in old or len(old[k]) < len(cards):
                old[k] = cards
            # Only connect consecutive pulls seen together. History IDs are
            # not consecutive, and separate reads may have a gap in between.
            links = pool.setdefault('previousBatch', {})
            if contiguous and len(cards) in (1,2,11) and cards == old[k]:
                if gid in previous:
                    links[k] = previous[gid]
                previous[gid] = k
            else:
                previous.pop(gid,None)
            changed.add(gid)
        for gid in changed | {requested}:
            pool = self.pools.setdefault(gid, {})
            seq = self.sequence(pool)
            if len(seq) == counts[gid] and (not starts.get(gid) or starts[gid] == seq[0][2]):
                pool['verified'] = len(seq)
            if gid == requested:
                pool.update(checked=int(time.time()), seen=counts[gid])
        self.save()

    @staticmethod
    def sequence(pool):
        items = pool.get('batches', {})
        return [[sid,flag,int(k.split('/')[0])] for k in sorted(items,key=lambda k:int(k.split('/')[0]))
                for sid,flag in items[k]]

    def run_starts(self, partial):
        """Export zero-based breaks, never account or batch identifiers."""
        result = []
        for gid,n,_ in partial:
            pool = self.pools[str(gid)]
            if 'previousBatch' not in pool:
                continue  # Legacy snapshot, no proof of continuity.
            items,links = pool['batches'],pool['previousBatch']
            offsets,prev,offset = [],None,0
            for key in sorted(items,key=lambda k:int(k.split('/')[0])):
                if not prev or links.get(key) != prev:
                    offsets.append(offset)
                offset += len(items[key])
                prev = key
            if offset == n:
                result.append([gid,n,offsets])
        return result

    def export(self, counts, *, partial=False):
        out = []
        for gid,n in counts.items():
            pool = self.pools.get(gid, {})
            size = pool.get('verified',0)
            if partial:
                # The archive may have gaps. Keep the whole observed sequence
                # for matching the verified prefix, never assign it positions.
                if size < n and pool.get('batches'):
                    seq = self.sequence(pool)
                    if size < len(seq) <= n:
                        out.append([int(gid),len(seq),seq])
                continue
            if not 0 < size <= n:
                continue
            seq = self.sequence(pool)
            if len(seq) >= size:
                out.append([int(gid),size,seq[:size]])
        return out


def read_summon_history(client, profile, store, record, member, session, gid):
    import uuid
    args = dict(session['params'])
    for k in ('nickname','sgtype','sgtag','try'):
        args.pop(k,None)
    args.update(ac='action', key='gachadrawhistory', lastAccessTime=str(int(time.time())),
                idempotencyKey=str(uuid.uuid4()), gachaId=gid)
    query = urllib.parse.urlencode({'_userId':args['userId'],'_key':args['key'],'_clientLocalTime':f'{time.monotonic()-HISTORY_START:.5f}'})
    root = decode_response(client._request(client.game_url+'/rongame_beta/rgfate/60_1001/ac.php?'+query,args))
    found = False
    for row in root['response']:
        if row.get('usk'):
            session['params']['usk'] = hashlib.md5((profile.session_prefix+str(row['usk'])).encode()).hexdigest()
            session['saved_at'] = time.time()
            store._write(member, record)
        if row.get('fail') or str(row.get('resCode')) not in ('0','00'):
            raise ValueError('history unavailable')
        found |= row.get('nid') == 'gacha_draw_history'
    rows = root['cache']['replaced']['userGachaDrawHistory']
    if not found or not isinstance(rows,list) or any(str(r['userId']) != str(args['userId']) for r in rows):
        raise ValueError('history not verified')
    return rows


HISTORY_START = time.monotonic()
# Priority only. Classification and rate calculations live in the shared engine.
PAID_BANNERS = frozenset([5000331,5000341,5000550,5000551,5000552,5000553,5000554,5000555,5000556,5000713,5000876,5000877,5001130,5001131,5001132,5001133,5001134,5001135,5001136,5001137,5001261,5001413,5001414,5001545,5001546,5001547,5001548,5001549,5001550,5001551,5001552,5001553,5001761,5001762,5001763,5001764,5001765,5001885,5001886,5001887,5001888,5001889,5001890,5001891,5001892,5001893,5002135,5002136,5002137,5002138,5002139,5002140,5002141,5002142,5002143,5002144,5002145,5002146,5002300,5002301,5002302,5002303,5002304,5002305,5002306,5002307,5002308,5002309,5002310,5002311,5002312,5002313,5002430,5002431,5002432,5002433,5002434,5002435,5002436,5002437,5002438,5002439,5002440,5002441,5002442,5002443,5002444,5002445,5002446,5002447,5002448,5002449,5002526,5002527,5002528,5002529,5002530,5002531,5002532,5002533,5002534,5002535,5002536,5002537,5002538,5002539,5002540,5002541,5002542,5002543,5002544,5002545,5002676,5002677,5002678,5002679,5002680,5002681,5002682,5002683,5002684,5002685,5002686,5002687,5002688,5002752,5002753,5002754,5002755,5002756,5002757,5002758,5002759,5002760,5002761,5002762,5002763,5002764,5002765,5002766,5002767,5002768,5002769,5002770,5002771,5002772,5002773,5002774,5002775,5002776,5002777,5002778,5002779,5002780,5002914,5002915,5002916,5002917,5002918,5002919,5002920,5002921,5002922,5002923,5002924,5002925,5002926,5002927,5002928,5002929,5002930,5002931,5003017,5003018,5003019,5003020,5003021,5003022,5003023,5003024,5003025,5003026,5003027,5003028,5003029,5003030,5003031,5003032,5003033,5003034,5003035,5003036,5003037,5003038,5003039,5003040,5003041,5003042,5003043,5003044,5003045,5003046,5003047,5003048,5003049,5003050,5003051,5003388,5003389,5003390,5003391,5003392,5003393,5003394,5003395,5003396,5003397,5003398,5003399,5003400,5003401,5003402,5003403,5003404,5003405,5003406,5003407,5003408,5003409,5003410,5003411,5003412,5003413,5003414,5003415,5003416,5003417,5003418,5003419,5003420,5003421,5003422,5003423,5003424,5003425,5003426,5003427,5004499,5004500,5004501,5004502,5004503,5004504,5004505,5004506,5004507,5004508,5004509,5004510,5004511,5004512,5004513,5004514,5004515,5004516,5004517,5004518,5004519,5004520,5004521,5004522,5004523,5004524,5004525,5004526,5004527,5004528,5004529,5004530,5004531,5004532,5004533,5004534,5004535,5004536,5004537,5004538,5004539,5004540,50000171,59000001,59000002,59000003,59000004])


def history_queue(cache, counts, starts, archive, now):
    """Use pickup counters only to order reads. They do not prove individual hits."""
    touched = dict(starts)
    pickup_times = set()
    for phase in ('replaced','updated'):
        tables = cache.get(phase) or {}
        for r in tables.get('userGachaDrawLog', []):
            gid = str(r.get('gachaId'))
            if gid in counts:
                touched[gid] = max(touched.get(gid,0), int(r.get('drawAt') or 0))
        for r in tables.get('userGachaPickupCollateral', []):
            if str(r.get('type')) == '1' and str(r.get('rarity')) == '5' and int(r.get('getNum') or 0)>0:
                pickup_times.add(int(r.get('createdAt') or 0))
    pickup_times.discard(0)
    priority = {}
    recent = set()
    for gid,n in counts.items():
        old = archive.pools.get(gid,{})
        if old.get('verified') == n:
            continue
        if old.get('seen') == n and now-old.get('checked',0)<7*86400:
            continue
        changed = 0 < old.get('seen',0) < n
        paid = int(gid) in PAID_BANNERS
        stamp = touched.get(gid,0)
        if stamp and stamp<now-120*86400 and not (changed or paid):
            continue
        fresh = stamp >= now-90*86400 or changed
        if fresh:
            recent.add(gid)
        # A few one-off pulls in many rotating banners must not starve
        # earlier banners with UP hits or substantial draw counts.
        signal = starts.get(gid) in pickup_times
        priority[gid] = (fresh, changed, paid, signal, n, stamp, int(gid))
    return sorted(priority,key=priority.get,reverse=True),recent


def with_history(member, result, *, budget=15, limit=16):
    """Enrich a successful CN snapshot. Keep ordinary imports working offline."""
    if result.get('kind') != 'statistics' or result.get('server') not in ('ios','android'):
        return result
    try:
        import logging
        server,uid = result['server'],str(result['friend_uid'])
        if not uid.isdigit():
            return result
        data = json.loads(base64.b64decode(result['data'],validate=True))
        cache = data['cache']
        if str(cache['replaced']['userGame'][0]['friendCode']) != uid:
            return result
        counts, starts = {}, {}
        for phase in ('replaced','updated'):
            for r in (cache.get(phase) or {}).get('userGacha',[]):
                gid = str(int(r['gachaId']))
                if int(gid) >= 100 and int(r['num']) > 0:
                    counts[gid] = int(r['num'])
                    starts[gid] = int(r.get('createdAt') or starts.get(gid,0))
        archive = SummonArchive(PROJECT,member,server,uid)
        recent = set()
        try:
            store = AccountStore(PROJECT/'data/astrbot/fgo-credentials')
            record = store.load(member)
            _,session,_ = capture_session(record,server)
            if session['server'] != server or str(session['friend_uid']) != uid:
                return result
            profile = load_profile(Path(os.environ.get('FGO_PROTOCOL_FILE',SOURCE/'game-protocol.json')))
            client = GameClient(profile,server)
            now = time.time()
            deadline = time.monotonic()+budget
            queue,recent = history_queue(cache,counts,starts,archive,now)
            calls = 0
            empty = 0
            for gid in queue:
                pool = archive.pools.get(gid,{})
                if pool.get('verified') == counts[gid]:
                    continue
                if gid not in recent and (calls>=6 or empty>=4):
                    break
                if calls>=limit or time.monotonic()+(0.65 if calls else 0)>=deadline:
                    break
                if calls:
                    time.sleep(0.65)
                rows = read_summon_history(client,profile,store,record,member,session,gid)
                archive.merge(rows,counts,starts,gid)
                recent.discard(gid)
                calls += 1
                empty = 0 if rows else empty+1
        except Exception as err:
            logging.getLogger(__name__).warning('History refresh stopped (%s)',type(err).__name__)
        history = archive.export(counts)
        partial = archive.export(counts, partial=True)
        if history:
            cache['summonHistory'] = history
        if partial:
            cache['summonPartial'] = partial
            cache['summonRuns'] = archive.run_starts(partial)
        pending = sum(archive.pools.get(g,{}).get('verified') != counts[g] for g in recent)
        if pending:
            cache['summonPending'] = pending
        if history or partial or pending:
            result['data'] = base64.b64encode(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()).decode()
    except Exception as err:
        logging.getLogger(__name__).warning('History snapshot unavailable (%s)',type(err).__name__)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--member', required=True)
    parser.add_argument('--refresh', action='store_true')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--statistics', action='store_true')
    parser.add_argument('--statistics-server', choices=('ios', 'android'))
    parser.add_argument('--quantity', choices=('all', '1'), default='all')
    arguments = parser.parse_args()
    if arguments.statistics_server is not None and not arguments.statistics:
        parser.error('--statistics-server requires --statistics')
    with account_operation_lock(PROJECT / 'data/astrbot', arguments.member):
        run(arguments)


def run(arguments):
    started = time.monotonic()
    def notify(value):
        print(json.dumps(value, ensure_ascii=False), flush=True)
    result = refresh_session(arguments.member, notify, include_statistics=arguments.statistics,
                             statistics_server=arguments.statistics_server) if arguments.refresh else None
    if result is not None and result.get('kind') not in {'ready'}:
        pass
    elif arguments.statistics:
        result = statistics(arguments.member, arguments.statistics_server)
        if result.get('kind') in {'no_session', 'session_expired'}:
            result = refresh_session(arguments.member, notify, include_statistics=True,
                                     statistics_server=arguments.statistics_server)
    elif arguments.check:
        record = AccountStore(PROJECT / 'data/astrbot/fgo-credentials').load(arguments.member) or {}
        session = record.get('game_session', {})
        result = ({'kind': 'ready', 'server': session['server'], 'friend_uid': session['friend_uid'],
                   'apple_count': session.get('apple_count')}
                  if session.get('action_ready') and session.get('server') == record.get('server')
                  else {'kind': 'no_session'})
        record.clear()
    else:
        quantity = 'all' if arguments.quantity == 'all' else 1
        result = exchange(arguments.member, quantity)
        if result.get('kind') in {'no_session', 'session_expired'}:
            result = refresh_session(arguments.member, notify)
            if result.get('kind') == 'ready':
                result = exchange(arguments.member, quantity)
    if arguments.statistics:
        result = with_history(arguments.member,result)
    result['transport'] = 'direct_api'
    result['elapsed_seconds'] = round(time.monotonic() - started, 3)
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
