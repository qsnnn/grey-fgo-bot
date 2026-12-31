import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from astrbot_plugin_food_fgo.account_book import AccountBook
from astrbot_plugin_food_fgo.validated_binding import binding_attempt
from binding_test_fixtures import verified_add

class ValidatedBindingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.book=AccountBook(Path(self.temp.name));self.value={'server':'ios','account':'candidate','password':'candidate-password'}
    def successful(self,attempt,uid='123456789012'):
        record=attempt.store.load(attempt.key);record['game_session']={'server':attempt.value['server'],'friend_uid':uid,'params':{'usk':'new-session','userId':'test'}}
        attempt.store._write(attempt.key,record);return {'kind':'ready','server':attempt.value['server'],'friend_uid':uid}
    def test_failed_new_credentials_never_touch_credentials_or_catalogue(self):
        with binding_attempt(self.book,'qq',self.value) as attempt:
            attempt.store.set_status(attempt.key,'awaiting verification')
            attempt.store._write(attempt.key,attempt.store.load(attempt.key))
            self.assertEqual(list(self.book.store.directory.glob('*.bin')),[])
            self.assertFalse(self.book._path('qq').exists())
            with self.assertRaises(ValueError):attempt.commit({'kind':'result','error':'PASSWORD_LOGIN_FAILED'})
        self.assertEqual(self.book.public('qq'),[])
        self.assertEqual(list(self.book.store.directory.glob('*.bin')),[])
    def test_success_commits_complete_session_once(self):
        with binding_attempt(self.book,'qq',self.value) as attempt:
            result=self.successful(attempt);profile=attempt.commit(result)
        record=self.book.store.load(profile['key'])
        self.assertEqual(record['password'],self.value['password']);self.assertEqual(record['game_session']['friend_uid'],'123456789012')
        self.assertEqual(record['member'],profile['key']);self.assertEqual(len(self.book.public('qq')),1)
    def test_failed_reauthorization_preserves_original_encrypted_bytes(self):
        profile=verified_add(self.book,'qq','ios','candidate','old-password');path=self.book.store._path(profile['key']);before=path.read_bytes();catalogue=self.book._path('qq').read_bytes()
        candidate={**self.value,'accountId':profile['id']}
        with self.assertRaises(TimeoutError):
            with binding_attempt(self.book,'qq',candidate) as attempt:
                attempt.store.set_status(attempt.key,'timeout');raise TimeoutError()
        self.assertEqual(path.read_bytes(),before);self.assertEqual(self.book._path('qq').read_bytes(),catalogue)
    def test_uid_mismatch_cannot_commit(self):
        with binding_attempt(self.book,'qq',self.value) as attempt:
            self.successful(attempt)
            with self.assertRaises(ValueError):attempt.commit({'kind':'ready','friend_uid':'999'})
        self.assertEqual(self.book.public('qq'),[])
    def test_successful_reauthorization_preserves_account_id_default_and_other_accounts(self):
        one=verified_add(self.book,'qq','ios','candidate','old-password');two=verified_add(self.book,'qq','android','other','other-password')
        other=self.book.store._path(two['key']).read_bytes();candidate={**self.value,'accountId':one['id']}
        with binding_attempt(self.book,'qq',candidate) as attempt:
            result=self.successful(attempt, self.book.store.load(one['key'])['game_session']['friend_uid']);new=attempt.commit(result)
        self.assertEqual(new['id'],one['id']);self.assertEqual(new['key'],one['key']);self.assertEqual(self.book.resolve('qq')['id'],one['id'])
        self.assertEqual(self.book.store._path(two['key']).read_bytes(),other);self.assertEqual(len(self.book.public('qq')),2)
    def test_catalogue_write_failure_rolls_back_credentials(self):
        one=verified_add(self.book,'qq','ios','candidate','old-password');before=self.book.store._path(one['key']).read_bytes()
        with binding_attempt(self.book,'qq',{**self.value,'accountId':one['id']}) as attempt:
            result=self.successful(attempt, self.book.store.load(one['key'])['game_session']['friend_uid'])
            with patch.object(self.book,'_write',side_effect=OSError('disk error')):
                with self.assertRaises(OSError):attempt.commit(result)
        self.assertEqual(self.book.store._path(one['key']).read_bytes(),before)
    def test_unverified_add_api_is_rejected(self):
        with self.assertRaises(ValueError):self.book.add('qq','ios','bad','bad')
        self.assertEqual(list(self.book.store.directory.glob('*.bin')),[])
    def test_jp_failed_draft_not_persisted_and_success_commits(self):
        value={'server':'jp','jp':{'userId':'42','authKey':'test-auth','secretKey':'test-secret'}}
        with binding_attempt(self.book,'qq',value):pass
        self.assertEqual(self.book.public('qq'),[])
        with binding_attempt(self.book,'qq',value) as attempt:
            profile=attempt.commit(self.successful(attempt,'42'))
        self.assertEqual(self.book.store.load(profile['key'])['jp'],value['jp'])

    def test_cleanup_only_removes_unverified_legacy_entries(self):
        good=verified_add(self.book,'qq','ios','valid','old-password');before=self.book.store._path(good['key']).read_bytes()
        value=self.book._read('qq');value['accounts'].append({'id':'cn2','key':'bad-profile','server':'ios','region':'cn','label':'国服2'});value['counters']['cn']=2;self.book._write(value)
        self.book.store._write('bad-profile',{'member':'bad-profile','server':'ios','account':'invalid','password':'bad'})
        self.assertEqual(self.book.prune_unverified('qq'),['cn2']);self.assertFalse(self.book.store._path('bad-profile').exists())
        self.assertEqual(self.book.store._path(good['key']).read_bytes(),before);self.assertEqual(self.book.resolve('qq')['id'],good['id'])
        self.assertEqual(self.book._read('qq')['counters']['cn'],1)

if __name__=='__main__':unittest.main()
