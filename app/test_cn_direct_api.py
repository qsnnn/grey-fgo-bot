import ast
import copy
import importlib.util
import json
import re
from pathlib import Path
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('cn_worker', ROOT / 'fgo-cn-apple-worker.py')
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class DirectApiTests(unittest.TestCase):
    def test_cached_sdk_rebuilds_game_session_without_password_login(self):
        for failure,force in ((None,False),('GAME_REJECTED_88',False),('REMOTE_TIMEOUT',False),(None,True)):
            with self.subTest(failure=failure,force=force):
                record={'account':'synthetic','password':'synthetic','server':'ios',
                        'sdk_session':{'user':{'uid':'123','access_key':'cached-sdk'}}}
                writes=[];auth=[]
                class Store:
                    def __init__(self,_path):pass
                    def load(self,_member):return copy.deepcopy(record)
                    def _write(self,_member,value):writes.append(copy.deepcopy(value))
                class Client:
                    def __init__(self,_profile,_server):pass
                    def authenticate_password(self,*_args,**_kwargs):
                        auth.append(True)
                        return {'uid':'123','access_key':'fresh-sdk'}
                    def statistics(self,user,progress,_cancelled):
                        progress('game_handoff')
                        token=user['access_key'];user.clear()
                        if token=='cached-sdk' and failure:
                            raise worker.ExportError(failure)
                        self.session_params={'userId':'123'}
                        self.login_root={'response':[{'usk':'synthetic'}],'cache':{'replaced':{
                            'userGame':[{'friendCode':'123456'}],'userItem':[]}}}
                        return b'{}',{}
                with patch.object(worker,'AccountStore',Store),patch.object(worker,'PasswordGameClient',Client), \
                     patch.object(worker,'load_profile',return_value=SimpleNamespace(session_prefix='synthetic')):
                    result=worker.refresh_session('synthetic-member',force_password=force)
                if failure=='REMOTE_TIMEOUT':
                    self.assertEqual(result['error'],'REMOTE_TIMEOUT')
                    self.assertEqual(auth,[])
                    self.assertEqual(writes,[])
                else:
                    self.assertEqual(result['kind'],'ready')
                    self.assertEqual(result['login_source'],'password' if failure or force else 'sdk_session')
                    self.assertEqual(auth,[True] if failure or force else [])
                    self.assertEqual(writes[-1]['sdk_session']['user']['access_key'],
                                     'fresh-sdk' if failure or force else 'cached-sdk')

    def test_refresh_uses_selected_binding_and_server(self):
        record = {'account': 'test-account', 'password': 'test-password', 'server': 'ios'}
        calls = []
        writes = []

        class Store:
            def __init__(self, _path): pass
            def load(self, member): return dict(record)
            def _write(self, member, value):
                writes.append(json.loads(json.dumps(value)))

        class Client:
            def __init__(self, profile, server): calls.append(('server', server))
            def authenticate_password(self, account, password, **kwargs):
                calls.append(('login', account, password))
                return {'uid': '123', 'access_key': 'test-session'}
            def _game(self, path, params):
                return {'response': [{'usk': 'test-usk'}], 'cache': {
                    'replaced': {'userGame': [{'friendCode': '123456'}]}}}, {}
            def statistics(self, user, progress, cancelled):
                self._game('test-toplogin', {'key': 'toplogin', 'userId': '123'})
                return b'{}', {}

        with patch.object(worker, 'AccountStore', Store), patch.object(worker, 'PasswordGameClient', Client), \
             patch.object(worker, 'load_profile', return_value=SimpleNamespace(session_prefix='test-prefix')):
            result = worker.refresh_session('qq-test')
        self.assertEqual(result['kind'], 'ready')
        self.assertEqual(result['friend_uid'], '123456')
        self.assertIn(('login', 'test-account', 'test-password'), calls)
        self.assertEqual(writes[0]['game_session']['server'], 'ios')

    def test_verification_stops_without_emulator(self):
        class Client:
            def __init__(self, *_args): pass
            def authenticate_password(self, *_args, **_kwargs):
                raise worker.ExportError('PASSWORD_VERIFICATION_REQUIRED')
        with patch.object(worker, 'AccountStore') as store, patch.object(worker, 'PasswordGameClient', Client), \
             patch.object(worker, 'load_profile', return_value=object()):
            store.return_value.load.return_value = {
                'account': 'test', 'password': 'test', 'server': 'ios'}
            result = worker.refresh_session('qq-test')
        self.assertEqual(result['error'], 'PASSWORD_VERIFICATION_REQUIRED')
        store.return_value._write.assert_not_called()

    def test_exchange_paths_have_no_ui_dependencies(self):
        tree = ast.parse((ROOT / 'astrbot_plugin_food_fgo/main.py').read_text(encoding='utf-8'))
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        self.assertNotIn('EmulatorLogin', names)
        self.assertNotIn('exchange', names)
        source = (ROOT / 'fgo-cn-apple-worker.py').read_text(encoding='utf-8')
        self.assertNotIn('subprocess', source)
        self.assertNotIn('logcat', source)

    def test_sdk_rsa_key_refresh_preserves_official_verification(self):
        import base64
        from Crypto.Cipher import PKCS1_v1_5
        from Crypto.PublicKey import RSA
        from astrbot_plugin_food_fgo.cn_password_client import PasswordGameClient
        first, second = RSA.generate(1024), RSA.generate(1024)
        client = PasswordGameClient(SimpleNamespace(), 'ios')
        submits = []
        def sdk(path, fields):
            if path.endswith('/cipher/v3'):
                return {'code': 0, 'cipher_key': first.public_key().export_key().decode(), 'hash': 'first'}
            submits.append(dict(fields))
            if len(submits) == 1:
                return {'code': '200007'}
            if len(submits) == 2:
                return {'code': -662, 'rsa_key': second.public_key().export_key().decode(), 'hash': 'second'}
            self.assertEqual(fields['validate'], 'test-proof')
            decrypted = PKCS1_v1_5.new(second).decrypt(base64.b64decode(fields['pwd']), b'bad')
            self.assertEqual(decrypted, b'secondtest-password')
            return {'code': 0, 'uid': '123', 'access_key': 'test-token'}
        with patch.object(client, '_password_sdk_candidate', side_effect=sdk), \
             patch.object(client, '_password_geetest_candidate', return_value={'validate': 'test-proof'}):
            result = client.authenticate_password('test-account', 'test-password', challenge_callback=lambda _: {})
        self.assertEqual(result['uid'], '123')
        self.assertEqual(len(submits), 3)

    def test_verification_loopback_requires_same_origin(self):
        from astrbot_plugin_food_fgo.api_verification import request_loopback_verification as request_verification
        emitted = []
        ready = threading.Event()
        results = []
        def notify(value):
            emitted.append(value)
            ready.set()
        thread = threading.Thread(target=lambda: results.append(request_verification(
            {'gt': 'test-gt', 'challenge': 'test-challenge'}, notify, timeout=5)))
        thread.start()
        self.assertTrue(ready.wait(3))
        url = emitted[0]['url']
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        page = opener.open(url).read().decode()
        self.assertNotIn('test-password', page)
        payload = json.dumps({'challenge': 'test-challenge', 'validate': 'test-validate',
                              'seccode': 'test-seccode'}).encode()
        with self.assertRaises(urllib.error.HTTPError) as error:
            opener.open(urllib.request.Request(url, payload, {'Origin': 'http://untrusted.invalid'}))
        self.assertEqual(error.exception.code, 403)
        origin = urllib.parse.urlsplit(url)
        request = urllib.request.Request(url, payload, {'Origin': f'{origin.scheme}://{origin.netloc}'})
        self.assertEqual(opener.open(request).status, 200)
        thread.join(3)
        self.assertEqual(results[0]['validate'], 'test-validate')

    def test_verification_retry_after_rsa_refresh_is_bounded(self):
        from astrbot_plugin_food_fgo.cn_password_client import PasswordGameClient
        client = PasswordGameClient(SimpleNamespace(), 'ios')
        calls = []
        responses = iter([{'code': 200007}, {'code': -662}, {'code': 200005},
                          {'code': 0, 'uid': '123', 'access_key': 'test-token'}])
        def login(account, cipher, canceled, proof):
            calls.append(dict(proof or {}))
            return next(responses)
        with patch.object(client, '_password_cipher_candidate', return_value='test-cipher'), \
             patch.object(client, '_password_encrypt_candidate', return_value='new-test-cipher'), \
             patch.object(client, '_password_login_candidate', side_effect=login), \
             patch.object(client, '_password_geetest_candidate', side_effect=[{'validate': 'first'}, {'validate': 'second'}]):
            self.assertEqual(client.authenticate_password('test', 'test', challenge_callback=lambda _: {})['uid'], '123')
        self.assertEqual(calls, [{}, {'validate': 'first'}, {'validate': 'first'}, {'validate': 'second'}])
        with patch.object(client, '_password_cipher_candidate', return_value='test-cipher'), \
             patch.object(client, '_password_login_candidate', return_value={'code': 200005}) as submit, \
             patch.object(client, '_password_geetest_candidate', side_effect=lambda *_: {'validate': 'test'}):
            with self.assertRaises(worker.ExportError):
                client.authenticate_password('test', 'test', challenge_callback=lambda _: {})
            self.assertEqual(submit.call_count, 3)

    def test_new_rsa_version_after_second_verification(self):
        from astrbot_plugin_food_fgo.cn_password_client import PasswordGameClient
        client = PasswordGameClient(SimpleNamespace(), 'ios')
        responses = iter([{'code': 200007}, {'code': -662, 'rsa_key': 'key-a', 'hash': 'a'},
                          {'code': 200005}, {'code': -662, 'rsa_key': 'key-b', 'hash': 'b'},
                          {'code': 0, 'uid': '123', 'access_key': 'synthetic'}])
        proofs = []
        def login(_account, _cipher, _cancelled, proof):
            proofs.append(dict(proof or {}))
            return next(responses)
        with patch.object(client, '_password_cipher_candidate', return_value='synthetic'), \
             patch.object(client, '_password_encrypt_candidate', return_value='updated') as encrypt, \
             patch.object(client, '_password_login_candidate', side_effect=login), \
             patch.object(client, '_password_geetest_candidate', side_effect=[{'validate': 'one'}, {'validate': 'two'}]):
            self.assertEqual(client.authenticate_password('test', 'test', challenge_callback=lambda _: {})['uid'], '123')
        self.assertEqual(encrypt.call_count, 2)
        self.assertEqual(proofs[-1], {'validate': 'two'})
        with patch.object(client, '_password_cipher_candidate', return_value='synthetic'), \
             patch.object(client, '_password_encrypt_candidate', return_value='updated'), \
             patch.object(client, '_password_login_candidate', return_value={'code': -662, 'rsa_key': 'same', 'hash': 'same'}) as login:
            with self.assertRaises(worker.ExportError) as error:
                client.authenticate_password('test', 'test')
            self.assertEqual(error.exception.code, 'PASSWORD_CIPHER_FAILED')
            self.assertEqual(login.call_count, 2)

    def test_human_verification_refreshes_cipher_before_proof_submission(self):
        from astrbot_plugin_food_fgo.cn_password_client import PasswordGameClient
        client = PasswordGameClient(SimpleNamespace(), 'ios')
        events = []
        def cipher(*_args):
            events.append('cipher')
            return 'fresh-' + str(events.count('cipher'))
        def challenge(*_args):
            events.append('human-verification')
            return {'validate': 'synthetic-proof'}
        def login(_account, encrypted, _cancelled, proof):
            events.append(('login', encrypted, bool(proof)))
            return {'code': 0, 'uid': '123', 'access_key': 'synthetic'} if proof else {'code': 200007}
        with patch.object(client, '_password_cipher_candidate', side_effect=cipher), \
             patch.object(client, '_password_login_candidate', side_effect=login), \
             patch.object(client, '_password_geetest_candidate', side_effect=challenge):
            self.assertEqual(client.authenticate_password('test', 'test', challenge_callback=lambda _: {})['uid'], '123')
        self.assertEqual(events, ['cipher', ('login', 'fresh-1', False), 'human-verification',
                                  'cipher', ('login', 'fresh-2', True)])

    def test_manual_fallback_gets_new_official_challenge_and_token(self):
        from astrbot_plugin_food_fgo.cn_password_client import PasswordGameClient
        from astrbot_plugin_food_fgo.api_verification import FreshVerificationChallengeRequired
        client=PasswordGameClient(SimpleNamespace(),'ios')
        issued=[]
        def sdk(_path,_extra):
            issued.append(len(issued)+1)
            return {'code':0,'captcha_type':1,'gs':1,'gt':'synthetic',
                    'challenge':'challenge-'+str(len(issued)),'gt_user_id':'token-'+str(len(issued))}
        def manual(parameters):
            self.assertEqual(parameters['challenge'],'challenge-2')
            return {'challenge':'challenge-2','validate':'synthetic-proof','seccode':'synthetic-secret'}
        def automatic(_parameters):
            raise FreshVerificationChallengeRequired(manual)
        def login(_account,_cipher,_cancelled,proof):
            if not proof:return {'code':200007}
            self.assertEqual(proof['ctoken'],'token-2')
            self.assertEqual(proof['gt_user_id'],'token-2')
            return {'code':0,'uid':'123','access_key':'synthetic'}
        with patch.object(client,'_password_sdk_candidate',side_effect=sdk), \
             patch.object(client,'_password_cipher_candidate',return_value='synthetic'), \
             patch.object(client,'_password_login_candidate',side_effect=login):
            result=client.authenticate_password('test','test',challenge_callback=automatic)
        self.assertEqual(result['uid'],'123')
        self.assertEqual(issued,[1,2])

    def test_real_purchase_shape_with_mission_notification(self):
        record = {'server': 'ios', 'game_session': {
            'server': 'ios', 'friend_uid': '123456', 'action_ready': True,
            'params': {'userId': '123', 'usk': 'test-session'}, 'apple_count': 213}}
        payload = {'response': [
            {'nid': 'purchase', 'resCode': '00', 'usk': 'test-new-session',
             'success': {'purchaseName': 'test-item', 'PurchaseNum': 1}},
            {'nid': 'event_mission_notify', 'resCode': '00', 'success': {}}],
            'cache': {'updated': {'userItem': [{'itemId': 104, 'num': 214}]}}}
        with patch.object(worker, 'AccountStore') as store, patch.object(worker, 'GameClient') as client, \
             patch.object(worker, 'load_profile', return_value=SimpleNamespace(session_prefix='test-prefix')), \
             patch.object(worker, 'decode_response', return_value=payload):
            store.return_value.load.return_value = record
            client.return_value.game_url = 'https://test.invalid'
            sent = []
            def request(url, params):
                sent.append(dict(params))
                return b'test-response'
            client.return_value._request.side_effect = request
            result = worker.exchange('qq-test')
            self.assertTrue(result['confirmed'])
            self.assertEqual((result['apple_before'], result['apple_after']), (213, 214))
            client.return_value._request.assert_called_once()
            params = sent[0]
            self.assertEqual((params['id'], params['num']), ('13000000', '1'))

    def test_uncertain_purchase_is_not_repeated(self):
        record = {'server': 'ios', 'game_session': {
            'server': 'ios', 'friend_uid': '123456', 'action_ready': True,
            'params': {'userId': '123', 'usk': 'test-session'}}}
        with patch.object(worker, 'AccountStore') as store, patch.object(worker, 'GameClient') as client, \
             patch.object(worker, 'load_profile', return_value=SimpleNamespace(session_prefix='test-prefix')):
            store.return_value.load.return_value = record
            client.return_value.game_url = 'https://test.invalid'
            client.return_value._request.side_effect = worker.ExportError('REMOTE_TIMEOUT')
            result = worker.exchange('qq-test')
            self.assertNotIn('confirmed', result)
            self.assertEqual(result['kind'], 'result')
            client.return_value._request.assert_called_once()

    def test_temporary_android_exchange_keeps_ios_binding(self):
        baseline={'server':'ios','game_session':{'server':'ios','friend_uid':'111111111111',
                    'params':{'userId':'111','usk':'ios-synthetic'},'apple_count':10},
                  'capture_sessions':{'android':{'server':'android','friend_uid':'222222222222',
                    'params':{'userId':'222','usk':'android-synthetic'},'action_ready':True,'apple_count':20}}}
        payload={'response':[{'nid':'purchase','resCode':'00','usk':'new-synthetic',
                             'success':{'PurchaseNum':1}}],
                 'cache':{'updated':{'userItem':[{'itemId':104,'num':21}]}}}
        with patch.object(worker,'AccountStore') as store,patch.object(worker,'GameClient') as client, \
             patch.object(worker,'load_profile',return_value=SimpleNamespace(session_prefix='synthetic')), \
             patch.object(worker,'decode_response',return_value=payload):
            writes=[]
            store.return_value.load.return_value=copy.deepcopy(baseline)
            store.return_value._write.side_effect=lambda _member,value:writes.append(copy.deepcopy(value))
            client.return_value.game_url='https://synthetic.invalid'
            client.return_value._request.return_value=b'synthetic'
            result=worker.exchange('synthetic-member',1,server_override='android')
            self.assertTrue(result['confirmed'])
            self.assertEqual(result['friend_uid'],'222222222222')
            self.assertEqual(client.call_args.args[1],'android')
            self.assertEqual(writes[-1]['server'],'ios')
            self.assertEqual(writes[-1]['game_session'],baseline['game_session'])
            self.assertEqual(writes[-1]['capture_sessions']['android']['apple_count'],21)

    def test_temporary_android_exchange_never_uses_ios_session(self):
        with patch.object(worker,'AccountStore') as store,patch.object(worker,'GameClient') as client:
            store.return_value.load.return_value={'server':'ios','game_session':{'server':'ios','params':{}}}
            self.assertEqual(worker.exchange('synthetic-member',1,server_override='android')['kind'],'no_session')
            client.assert_not_called()

    def test_all_quantity_respects_ap_and_saplings(self):
        now = 1000000
        game = {'actMax': 129, 'actRecoverAt': now, 'carryOverActPoint': 0}
        self.assertEqual(worker.maximum_exchange(game, [{'itemId': 103, 'num': 20}], now), (3, 129, 20))
        self.assertEqual(worker.maximum_exchange(game, [{'itemId': 103, 'num': 2}], now), (2, 129, 2))
        game['actRecoverAt'] = now + 90 * 300
        self.assertEqual(worker.maximum_exchange(game, [{'itemId': 103, 'num': 20}], now)[0], 0)
        game['carryOverActPoint'] = 81
        self.assertEqual(worker.maximum_exchange(game, [{'itemId': 103, 'num': 20}], now)[0], 3)
        self.assertEqual(worker.maximum_exchange(game, [], now)[0], 0)

    def test_all_exchanges_batch_after_fresh_inventory_read(self):
        now = 1000000
        record = {'server': 'ios', 'game_session': {
            'server': 'ios', 'friend_uid': '123456', 'action_ready': True,
            'params': {'userId': '123', 'usk': 'test-session'}, 'apple_count': 216}}
        inventory = {'response': [{'nid': 'login', 'resCode': '00', 'usk': 'test-read-session'}],
                     'cache': {'replaced': {'userGame': [{'friendCode': '123456', 'actMax': 129,
                         'actRecoverAt': now, 'carryOverActPoint': 0}],
                         'userItem': [{'itemId': 103, 'num': 20}, {'itemId': 104, 'num': 216}]}}}
        purchase = {'response': [{'nid': 'purchase', 'resCode': '00', 'usk': 'test-purchased',
                                  'success': {'PurchaseNum': 3}}],
                    'cache': {'updated': {'userItem': [{'itemId': 104, 'num': 219}]}}}
        with patch.object(worker, 'AccountStore') as store, patch.object(worker, 'GameClient') as client, \
             patch.object(worker, 'load_profile', return_value=SimpleNamespace(session_prefix='test-prefix')), \
             patch.object(worker.time, 'time', return_value=now), \
             patch.object(worker, 'decode_response', side_effect=[inventory, purchase]):
            store.return_value.load.return_value = record
            client.return_value.game_url = 'https://test.invalid'
            sent = []
            client.return_value._request.side_effect = lambda url, params: sent.append(dict(params)) or b'test'
            result = worker.exchange('qq-test', 'all')
            self.assertEqual(result['exchanged'], 3)
            self.assertEqual((result['apple_before'], result['apple_after']), (216, 219))
            self.assertEqual([p['key'] for p in sent], ['toplogin', 'shoppurchase'])
            self.assertEqual(sent[1]['num'], '3')

    def test_group_commands_accept_all_and_exactly_one(self):
        tree = ast.parse((ROOT / 'astrbot_plugin_food_fgo/main.py').read_text(encoding='utf-8'))
        pattern = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == 'APPLE_COMMAND' for target in node.targets))
        for command in ('兑换', '兑换1个', '兑换 1 个', '兑换状态'):
            self.assertIsNotNone(re.fullmatch(pattern, command))

    def test_statistics_reuses_binding_and_never_purchases(self):
        record = {'server': 'ios', 'game_session': {
            'server': 'ios', 'friend_uid': '123456789012', 'action_ready': True,
            'params': {'userId': '123', 'usk': 'test-session'}}}
        payload = {'response': [{'nid': 'login', 'resCode': '00', 'success': {}, 'usk': 'new-test-session'}],
                   'cache': {'replaced': {'userGame': [{'friendCode': '123456789012'}]}}}
        with patch.object(worker, 'AccountStore') as store, patch.object(worker, 'GameClient') as client, \
             patch.object(worker, 'load_profile', return_value=SimpleNamespace(session_prefix='test-prefix')), \
             patch.object(worker, 'decode_response', return_value=payload), \
             patch.object(worker, 'export_statistics', return_value=(b'filtered-statistics', {})):
            store.return_value.load.return_value = record
            client.return_value.game_url = 'https://test.invalid'
            actions = []
            client.return_value._request.side_effect = lambda url, params: actions.append(params['key']) or b'test'
            result = worker.statistics('qq-owner')
            self.assertEqual(result['kind'], 'statistics')
            self.assertEqual(result['server'], 'ios')
            self.assertEqual(actions, ['toplogin'])
            self.assertNotIn('password', result)
            store.return_value._write.assert_called_once()

    def test_statistics_rejects_other_qq_role(self):
        record = {'server': 'ios', 'game_session': {
            'server': 'ios', 'friend_uid': '123456789012',
            'params': {'userId': '123', 'usk': 'test-session'}}}
        payload = {'response': [{'nid': 'login', 'resCode': '00', 'success': {}}],
                   'cache': {'replaced': {'userGame': [{'friendCode': '999999999999'}]}}}
        with patch.object(worker, 'AccountStore') as store, patch.object(worker, 'GameClient') as client, \
             patch.object(worker, 'load_profile', return_value=SimpleNamespace(session_prefix='test-prefix')), \
             patch.object(worker, 'decode_response', return_value=payload), patch.object(worker, 'export_statistics') as export:
            store.return_value.load.return_value = record
            client.return_value.game_url = 'https://test.invalid'
            self.assertEqual(worker.statistics('qq-owner')['kind'], 'result')
            export.assert_not_called()

    def test_cross_region_cached_capture_preserves_exchange_binding(self):
        baseline = {'account': 'synthetic', 'password': 'synthetic', 'server': 'ios',
                    'game_session': {'server': 'ios', 'friend_uid': '111111111111',
                                     'params': {'userId': '111', 'usk': 'ios-test-session'}},
                    'capture_sessions': {'android': {'server': 'android', 'friend_uid': '222222222222',
                                                    'params': {'userId': '222', 'usk': 'android-test-session'}}}}
        payload = {'response': [{'nid': 'login', 'resCode': '00', 'success': {}, 'usk': 'new-android-test-session'}],
                   'cache': {'replaced': {'userGame': [{'friendCode': '222222222222'}]}}}
        saved = []
        with patch.object(worker, 'AccountStore') as store, patch.object(worker, 'GameClient') as client, \
             patch.object(worker, 'load_profile', return_value=SimpleNamespace(session_prefix='test-prefix')), \
             patch.object(worker, 'decode_response', return_value=payload), \
             patch.object(worker, 'export_statistics', return_value=(b'filtered-statistics', {})):
            store.return_value.load.side_effect = lambda _: copy.deepcopy(baseline)
            store.return_value._write.side_effect = lambda _, value: saved.append(copy.deepcopy(value))
            client.return_value.game_url = 'https://test.invalid'
            result = worker.statistics('qq-owner', 'android')
            self.assertEqual(result['server'], 'android')
            self.assertEqual(result['friend_uid'], '222222222222')
            self.assertEqual(saved[0]['server'], 'ios')
            self.assertEqual(saved[0]['game_session'], baseline['game_session'])
            self.assertNotEqual(saved[0]['capture_sessions']['android']['params']['usk'], 'android-test-session')
            self.assertEqual(worker.capture_session(saved[0])[0], 'ios')

    def test_cross_region_password_login_preserves_exchange_binding(self):
        baseline = {'account': 'synthetic-account', 'password': 'synthetic-password', 'server': 'ios',
                    'game_session': {'server': 'ios', 'friend_uid': '111111111111',
                                     'params': {'userId': '111', 'usk': 'ios-test-session'}}}
        calls, saved = [], []
        class Client:
            def __init__(self, profile, server): calls.append(('server', server))
            def authenticate_password(self, account, password, **kwargs):
                calls.append(('credentials', account, password))
                return {'uid': '222', 'access_key': 'synthetic-token'}
            def _game(self, path, params):
                return {'response': [{'usk': 'test-usk'}], 'cache': {
                    'replaced': {'userGame': [{'friendCode': '222222222222'}]}}}, {}
            def statistics(self, user, progress, cancelled):
                self._game('synthetic', {'key': 'toplogin', 'userId': '222'})
                return b'filtered-statistics', {}
        with patch.object(worker, 'AccountStore') as store, patch.object(worker, 'PasswordGameClient', Client), \
             patch.object(worker, 'load_profile', return_value=SimpleNamespace(session_prefix='test-prefix')):
            store.return_value.load.side_effect = lambda _: copy.deepcopy(baseline)
            store.return_value._write.side_effect = lambda _, value: saved.append(copy.deepcopy(value))
            result = worker.refresh_session('qq-owner', include_statistics=True, statistics_server='android')
        self.assertEqual(result['kind'], 'statistics')
        self.assertIn(('credentials', 'synthetic-account', 'synthetic-password'), calls)
        self.assertIn(('server', 'android'), calls)
        self.assertEqual(saved[0]['server'], 'ios')
        self.assertEqual(saved[0]['game_session'], baseline['game_session'])
        self.assertEqual(saved[0]['capture_sessions']['android']['friend_uid'], '222222222222')

    def test_ios_capture_does_not_change_android_default(self):
        record = {'server': 'android', 'game_session': {'server': 'android'},
                  'capture_sessions': {'ios': {'server': 'ios', 'friend_uid': '333333333333'}}}
        target, session, isolated = worker.capture_session(record, 'ios')
        self.assertEqual((target, session['friend_uid'], isolated), ('ios', '333333333333', True))
        self.assertEqual(record['server'], 'android')


if __name__ == '__main__':
    unittest.main()
