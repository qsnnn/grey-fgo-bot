from binding_test_fixtures import verified_add
import base64
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import unittest
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from Crypto.Cipher import AES, PKCS1_OAEP
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA
from Crypto.Random import get_random_bytes

ROOT = Path(__file__).resolve().parent
def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
agent = module('connect_agent', 'connect-agent.py')
tickets = module('connect_ticket', 'connect-ticket.py')


class ConnectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = RSA.generate(2048)

    def envelope(self, value):
        key, iv = get_random_bytes(32), get_random_bytes(12)
        cipher, tag = AES.new(key, AES.MODE_GCM, nonce=iv).encrypt_and_digest(json.dumps(value).encode())
        encode = lambda data: base64.b64encode(data).decode()
        return {'key': encode(PKCS1_OAEP.new(self.key.public_key(), hashAlgo=SHA256).encrypt(key)),
                'iv': encode(iv), 'ciphertext': encode(cipher + tag)}

    def test_encrypted_binding_and_tamper_rejection(self):
        value = {'account': 'synthetic-account', 'password': 'synthetic-password', 'server': 'ios'}
        envelope = self.envelope(value)
        config = {'private_key': self.key.export_key().decode()}
        self.assertEqual(agent.decrypt(config, envelope), value)
        raw = bytearray(base64.b64decode(envelope['ciphertext'])); raw[0] ^= 1
        envelope['ciphertext'] = base64.b64encode(raw).decode()
        with self.assertRaises(ValueError):
            agent.decrypt(config, envelope)

    def test_confirmation_requires_original_qq(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(tickets.common, 'DATA', Path(directory)/'connect'), \
             patch.object(tickets.common, 'config', return_value={}), patch.object(tickets.common, 'relay') as relay:
            code = '123456ABCDEF'
            path = tickets.common.DATA / 'confirmations' / (code + '.bin')
            tickets.common.write_secret(path, {'member': 'qq-owner', 'hash': 'a' * 64, 'expires': time.time() + 60})
            result = tickets.confirm('qq-other', code)
            self.assertIn('同一个 QQ', result['message'])
            relay.assert_not_called()
            self.assertTrue(path.exists())
            result = tickets.confirm('qq-owner', code)
            self.assertIn('确认成功', result['message'])
            relay.assert_called_once()
            self.assertFalse(path.exists())

    def test_ten_parallel_bindings_do_not_block_behind_verification(self):
        jobs=deque({'hash':str(n)} for n in range(11))
        guard=threading.Lock();stop=threading.Event()
        all_started=threading.Event();others_release=threading.Event()
        verification_release=threading.Event();eleventh_done=threading.Event()
        started=set();active=0;peak=0
        def relay(_settings, action, _body):
            self.assertEqual(action,'next')
            with guard:
                return jobs.popleft() if jobs else {}
        def process(_settings, job):
            nonlocal active,peak
            number=job['hash']
            with guard:
                active+=1;peak=max(peak,active);started.add(number)
                if len(started)>=10:all_started.set()
            try:
                if number=='0':verification_release.wait(5)
                elif number!='10':others_release.wait(5)
                else:eleventh_done.set()
            finally:
                with guard:active-=1
        with patch.object(agent.common,'relay',side_effect=relay),patch.object(agent,'process',side_effect=process):
            dispatcher=threading.Thread(target=agent.run_agent,args=({},10,stop))
            dispatcher.start()
            try:
                self.assertTrue(all_started.wait(3),'All ten users should start together')
                with guard:self.assertEqual(peak,10)
                self.assertFalse(eleventh_done.is_set(),'An eleventh request must wait for a slot')
                others_release.set()
                self.assertTrue(eleventh_done.wait(3),'Waiting verification must not block other users')
                self.assertFalse(verification_release.is_set())
                with guard:self.assertLessEqual(peak,10)
            finally:
                stop.set();others_release.set();verification_release.set();dispatcher.join(5)
            self.assertFalse(dispatcher.is_alive())

    def test_binding_locks_incoming_account_and_qq(self):
        from astrbot_plugin_food_fgo.process_lock import account_operation_lock
        first_entered=threading.Event();release=threading.Event()
        same_qq=threading.Event();same_game=threading.Event();other=threading.Event()
        with tempfile.TemporaryDirectory() as directory,ThreadPoolExecutor(max_workers=4) as pool:
            def first():
                with account_operation_lock(Path(directory),'qq-one',account=' Game-One '):
                    first_entered.set();release.wait(4)
            def attempt(qq,account,entered):
                with account_operation_lock(Path(directory),qq,account=account):entered.set()
            pending=[pool.submit(first)]
            try:
                self.assertTrue(first_entered.wait(2))
                pending += [pool.submit(attempt,'qq-one','game-two',same_qq),
                            pool.submit(attempt,'qq-two','game-one',same_game),
                            pool.submit(attempt,'qq-three','game-three',other)]
                self.assertTrue(other.wait(2),'Unrelated accounts should run in parallel')
                self.assertFalse(same_qq.wait(.15))
                self.assertFalse(same_game.wait(.15))
            finally:release.set()
            for future in pending:future.result(timeout=3)
            self.assertTrue(same_qq.is_set());self.assertTrue(same_game.is_set())

    def test_concurrent_encrypted_bindings_keep_credentials_separate(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);barrier=threading.Barrier(10,timeout=4)
            tickets={str(n)*64:{'member':f'qq-{n}','expires':time.time()+60} for n in range(10)}
            results={};guard=threading.Lock()
            def refresh(member,**_kwargs):
                store=_kwargs['store_override'];record=store.load(member)
                number=record['account'].split('-')[1]
                self.assertEqual(record['account'],'synthetic-'+number)
                self.assertEqual(record['password'],'test-password-'+number)
                record['game_session']={'server':'ios','friend_uid':'10000000'+number,'params':{'userId':number,'usk':'test'}};store._write(member,record)
                record.clear();barrier.wait()
                return {'kind':'ready','friend_uid':'10000000'+number,'server':'ios'}
            def relay(_settings,action,value):
                self.assertEqual(action,'finish')
                with guard:results[value['hash']]=dict(value)
                return {}
            jobs=[{'hash':str(n)*64,'envelope':self.envelope({'account':f'synthetic-{n}','password':f'test-password-{n}','server':'ios'})} for n in range(10)]
            with patch.object(agent,'ROOT',root),patch.object(agent.common,'read_secret',side_effect=lambda path:tickets[path.stem]),patch.object(agent.common,'relay',side_effect=relay),patch.object(agent.worker,'refresh_session',side_effect=refresh),ThreadPoolExecutor(max_workers=10) as pool:
                futures=[pool.submit(agent.process,{'private_key':self.key.export_key().decode()},job) for job in jobs]
                for future in futures:future.result(timeout=8)
            self.assertEqual(len(results),10)
            for n in range(10):self.assertEqual(results[str(n)*64]['uid'],'10000000'+str(n))

    def test_web_binding_waits_for_manual_verification_without_persisting_draft(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);digest='a'*64;ticket={'member':'synthetic-qq','expires':time.time()+60}
            def relay(_settings,action,body):
                if action=='verification':return {'result':{'proof':'human'}}
                return {}
            def refresh(member,verification_callback,store_override,**kwargs):
                self.assertEqual(list((root/'data/astrbot/fgo-credentials').glob('*.bin')),[])
                self.assertEqual(verification_callback({'gt':'test','challenge':'synthetic'}),{'proof':'human'})
                record=store_override.load(member);record['game_session']={'server':'ios','friend_uid':'100000000001'};store_override._write(member,record)
                return {'kind':'ready','friend_uid':'100000000001','server':'ios'}
            with patch.object(agent,'ROOT',root),patch.object(agent.common,'read_secret',return_value=ticket),patch.object(agent.common,'relay',side_effect=relay),patch.object(agent.worker,'refresh_session',side_effect=refresh):
                agent.process({'private_key':self.key.export_key().decode()},{'hash':digest,'envelope':self.envelope({'account':'synthetic','password':'synthetic-password','server':'ios'})})
            self.assertEqual(len(agent.AccountBook(root/'data/astrbot').public('synthetic-qq')),1)

    def test_reauthorization_waits_for_target_worker_before_replacing_credentials(self):
        from astrbot_plugin_food_fgo.account_book import AccountBook
        from astrbot_plugin_food_fgo.process_lock import account_operation_lock
        with tempfile.TemporaryDirectory() as directory,patch.object(agent,'ROOT',Path(directory)):
            root=Path(directory)/'data/astrbot';book=AccountBook(root)
            item=verified_add(book,'owner','ios','same-account','old-password')
            entered=threading.Event();release=threading.Event();saved=threading.Event()
            def worker():
                with account_operation_lock(root,item['key']):
                    old=book.store.load(item['key']);entered.set();release.wait(5)
                    old['status']='old worker complete';book.store._write(item['key'],old)
            def reauthorize():
                with agent.binding_attempt(book,'owner',{'accountId':item['id'],'server':'ios','account':'same-account','password':'new-password'}) as attempt:
                    record=attempt.store.load(attempt.key);record['game_session']={'server':'ios','friend_uid':book.store.load(item['key'])['game_session']['friend_uid']};attempt.store._write(attempt.key,record)
                    attempt.commit({'kind':'ready','friend_uid':record['game_session']['friend_uid']});saved.set()
            with ThreadPoolExecutor(2) as pool:
                first=pool.submit(worker);self.assertTrue(entered.wait(2));second=pool.submit(reauthorize)
                try:self.assertFalse(saved.wait(.2))
                finally:release.set()
                first.result(timeout=4);second.result(timeout=4)
            self.assertTrue(saved.is_set())
            self.assertEqual(book.store.load(item['key'])['password'],'new-password')


if __name__ == '__main__':
    unittest.main()
