from binding_test_fixtures import verified_add
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from astrbot_plugin_food_fgo.account_book import AccountBook

class AccountBookTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.book=AccountBook(self.root)

    def test_migration_preserves_original_bytes_and_all_sessions(self):
        record={'member':'owner','account':'old','password':'test-password','server':'ios','game_session':{'friend_uid':'123','params':{'usk':'private-test'}},'capture_sessions':{'android':{'friend_uid':'456'}}}
        self.book.store._write('owner',record)
        path=self.book.store._path('owner');before=path.read_bytes()
        self.assertEqual(self.book.resolve('owner')['key'],'owner')
        self.assertEqual(self.book.public('owner')[0]['label'],'国服1')
        self.assertEqual(path.read_bytes(),before)
        verified_add(self.book,'owner','android','other','password-two')
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(self.book.store.load('owner'),record)

    def test_three_account_limit_default_and_owner_isolation(self):
        one=verified_add(self.book,'owner','ios','a','test-a')
        two=verified_add(self.book,'owner','android','b','test-b')
        jp=verified_add(self.book,'owner','jp',jp={'userId':'3','authKey':'test-auth-key','secretKey':'test-secret-key'})
        self.assertEqual([x['label'] for x in self.book.public('owner')],['国服1','国服2','日服1'])
        with self.assertRaises(ValueError):verified_add(self.book,'owner','ios','d','test-d')
        self.book.action('owner','default',two['id'])
        self.assertEqual(self.book.resolve('owner')['key'],two['key'])
        self.assertEqual(self.book.resolve('owner','国服1')['key'],one['key'])
        with self.assertRaises(ValueError):self.book.resolve('stranger',two['id'])
        self.book.action('owner','delete',jp['id'])
        self.assertEqual(len(self.book.public('owner')),2)
        self.assertIsNotNone(self.book.store.load(one['key']))

    def test_admin_unbind_shared_uid(self):
        import sqlite3
        from types import SimpleNamespace
        from astrbot_plugin_food_fgo.account_book import admin_binding
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE qq_identities(qq TEXT,owner TEXT)')
        db.execute("INSERT INTO qq_identities VALUES ('123456789','owner')")
        def call(value,remove=False):
            return admin_binding(self.book,SimpleNamespace(db=lambda:db),'test',value,remove)
        one=verified_add(self.book,'owner','ios','same','pw')
        verified_add(self.book,'other','ios','same','pw')
        verified_add(self.book,'owner','android','second','pw')
        uid=self.book.public('owner')[0]['uid']
        rows=call(dict(uid=uid))['rows']
        self.assertEqual(len(rows),2)
        token=next(row['token'] for row in rows if row['qq'].endswith('6789'))
        with self.assertRaises(ValueError):call(dict(uid=uid,token=token),True)
        with self.assertRaises(ValueError):call(dict(uid=uid,token='wrong',confirm=uid),True)
        with self.assertRaises(ValueError):verified_add(self.book,'owner','ios','change','pw',account_id=one['id'])
        request=dict(uid=uid,token=token,confirm=uid)
        self.assertTrue(call(request,True)['removed'])
        self.assertEqual(self.book.resolve('owner')['server'],'android')
        self.assertIsNone(self.book.store.load(one['key']))
        self.assertEqual(self.book.public('other')[0]['uid'],uid)
        with self.assertRaises(ValueError):call(request,True)

    def test_concurrent_additions_cannot_exceed_limit(self):
        def add(n):
            try:verified_add(self.book,'owner','ios',str(n),'password');return True
            except ValueError:return False
        with ThreadPoolExecutor(8) as pool:result=list(pool.map(add,range(8)))
        self.assertEqual(sum(result),3)
        self.assertEqual(len(self.book.public('owner')),3)

    def test_same_credentials_reauthorization_keeps_session(self):
        item=verified_add(self.book,'owner','ios','account','password')
        record=self.book.store.load(item['key']);record['game_session']={'friend_uid':'123','server':'ios','action_ready':True};self.book.store._write(item['key'],record)
        verified_add(self.book,'owner','ios','account','password',account_id=item['id'])
        self.assertEqual(self.book.store.load(item['key'])['game_session'],record['game_session'])
        self.assertEqual(len(self.book.public('owner')),1)

if __name__=='__main__':unittest.main()
