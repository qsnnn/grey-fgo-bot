import base64
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
from Crypto.Cipher import DES3
from Crypto.PublicKey import RSA
from astrbot_plugin_food_fgo.jp_client import PARAMS,decode_account,inventory
from astrbot_plugin_food_fgo.account_store import AccountStore

spec=importlib.util.spec_from_file_location('jp_worker_test',Path(__file__).with_name('fgo-jp-worker.py'))
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)

def game(ap=120,apples=5,uid='123456789'):
    return {'response':[{'resCode':'00','success':{}}],'cache':{'serverTime':1000,'replaced':{'userGame':[{'friendCode':uid,'actRecoverAt':1000,'actMax':ap,'carryOverActPoint':0}],'userItem':[{'itemId':103,'num':10},{'itemId':104,'num':apples}]}}}

class JpTests(unittest.TestCase):
    def test_auth_file_length_prefix_and_key_normalization(self):
        import secrets
        self.enterContext(patch.dict(PARAMS, des_key=secrets.token_hex(12), des_iv=secrets.token_hex(4),
                                     application_signer=RSA.generate(2048).export_key().decode()))
        raw=json.dumps({'userId':'123','authKey':'test-auth-key','secretKey':'test-secret-key'}).encode();pad=8-len(raw)%8
        cipher=DES3.new(PARAMS['des_key'].encode(),DES3.MODE_CBC,PARAMS['des_iv'].encode()).encrypt(raw+bytes([pad])*pad)
        file=base64.b64encode(cipher)
        self.assertEqual(decode_account(len(file).to_bytes(2,'little')+file)['userId'],'123')
        self.assertTrue(RSA.import_key(PARAMS['application_signer']).has_private())
        for raw in (b'invalid',b'x'*5000):
            with self.assertRaises(ValueError):decode_account(raw)

    def test_jp_only_exchange_all_and_exactly_one_confirm_inventory(self):
        for quantity,count in [('all',3),('1',1)]:
            with tempfile.TemporaryDirectory() as directory,patch.object(worker,'ROOT',Path(directory)):
                store=AccountStore(Path(directory)/'data/astrbot/fgo-credentials')
                store._write('profile',{'member':'profile','server':'jp','jp':{'userId':'123','authKey':'test-auth-key','secretKey':'test-secret-key'},'game_session':{'friend_uid':'123456789'}})
                client=Mock();client.post.side_effect=[game(),{'response':[{'resCode':'00'}]},game(120-40*count,5+count)]
                with patch.object(worker,'JpClient',return_value=client):result=worker.operate('profile',quantity)
                self.assertEqual(result['exchanged'],count)
                self.assertEqual(client.post.call_args_list[1].args,('shop/purchase',{'id':'13000000','num':count}))
                self.assertEqual(store.load('profile')['game_session']['apple_count'],5+count)

    def test_no_purchase_on_uid_mismatch_or_insufficient_ap(self):
        for data in (game(uid='999999999'),game(ap=20)):
            with tempfile.TemporaryDirectory() as directory,patch.object(worker,'ROOT',Path(directory)):
                store=AccountStore(Path(directory)/'data/astrbot/fgo-credentials');store._write('profile',{'member':'profile','server':'jp','jp':{'userId':'123','authKey':'test-auth','secretKey':'test-secret'},'game_session':{'friend_uid':'123456789'}})
                client=Mock();client.post.return_value=data
                with patch.object(worker,'JpClient',return_value=client):worker.operate('profile')
                self.assertEqual(client.post.call_count,1)

if __name__=='__main__':unittest.main()
