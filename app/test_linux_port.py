import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch,AsyncMock
import zipfile
from contextlib import closing
from astrbot_plugin_food_fgo.secret_store import seal_portable,open_portable
from astrbot_plugin_food_fgo.account_store import AccountStore
from linux.migrate_state import restore,PURPOSE
from linux.patch_framework import patch_files

class LinuxPortTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.key=os.urandom(32)
        self.key_path=self.root/'state.key'
        self.key_path.write_bytes(self.key);self.key_path.chmod(0o600)

    def test_authenticated_encryption_rejects_tampering_and_wrong_purpose(self):
        raw=b'synthetic-account-and-session'
        blob=seal_portable(raw,self.key,'FGO QQ binding')
        self.assertNotIn(raw,blob)
        self.assertEqual(open_portable(blob,self.key,'FGO QQ binding'),raw)
        for changed,key,purpose in [(blob[:-1]+bytes([blob[-1]^1]),self.key,'FGO QQ binding'),
                                    (blob,os.urandom(32),'FGO QQ binding'),(blob,self.key,'FGO connect')]:
            with self.assertRaises(ValueError): open_portable(changed,key,purpose)

    def test_thirty_portable_bindings_preserve_sessions_and_server(self):
        with patch.dict(os.environ,{'FGO_CREDENTIAL_KEY_FILE':str(self.key_path)}):
            store=AccountStore(self.root/'credentials')
            for index in range(30):
                member='synthetic-qq-'+str(index)
                store.save(member,'synthetic-account-'+str(index),'test-password',server='ios')
                record=store.load(member)
                record['game_session']={'server':'ios','friend_uid':str(index),'params':{'usk':'synthetic-session'}}
                record['capture_sessions']={'android':{'server':'android','friend_uid':'a'+str(index)}}
                store._write(member,record)
                self.assertEqual(AccountStore(self.root/'credentials').load(member),record)
            self.assertEqual(len(list((self.root/'credentials').glob('*.bin'))),30)

    def make_archive(self,files):
        output=io.BytesIO()
        manifest={'format':1,'bindings':1,'files':[]}
        with zipfile.ZipFile(output,'w') as archive:
            for name,value in files.items():
                archive.writestr(name,value)
                manifest['files'].append({'path':name,'sha256':hashlib.sha256(value).hexdigest(),'bytes':len(value)})
            archive.writestr('migration-manifest.json',json.dumps(manifest))
        path=self.root/'migration.enc'
        path.write_bytes(seal_portable(output.getvalue(),self.key,PURPOSE))
        return path

    def test_restore_preserves_binding_and_admin_policy_without_activation(self):
        member='synthetic-qq'
        record={'member':member,'account':'synthetic-account','password':'synthetic-password','server':'ios',
                'game_session':{'friend_uid':'123456789'},'capture_sessions':{'android':{'friend_uid':'987654321'}}}
        filename='data/astrbot/fgo-credentials/'+hashlib.sha256(member.encode()).hexdigest()+'.bin'
        archive=self.make_archive({filename:seal_portable(json.dumps(record).encode(),self.key,'FGO QQ binding'),
                                  'data/astrbot/group-test.json':b'{"enabled":false}',
                                  '.env':b'synthetic-old-env',
                                  'fgo-exporter/source/game-protocol.json':b'{}'})
        destination=self.root/'restored'
        result=restore(archive,self.key_path,destination)
        with patch.dict(os.environ,{'FGO_CREDENTIAL_KEY_FILE':str(self.key_path)}):
            self.assertEqual(AccountStore(destination/'data/astrbot/fgo-credentials').load(member),record)
        self.assertFalse(result['production_enabled'])
        self.assertFalse((destination/'data/cutover-approved.json').exists())
        self.assertTrue((destination/'data/migration-original/.env').is_file())
        self.assertTrue((destination/'data/protocol/game-protocol.json').is_file())

    def test_restore_rejects_traversal_and_nonempty_destination(self):
        archive=self.make_archive({'../escape':b'bad'})
        with self.assertRaises(ValueError): restore(archive,self.key_path,self.root/'destination')
        self.assertFalse((self.root/'escape').exists())
        archive=self.make_archive({'data/test.json':b'{}'})
        destination=self.root/'existing'
        (destination/'data').mkdir(parents=True)
        (destination/'data/existing').write_text('keep')
        with self.assertRaises(ValueError): restore(archive,self.key_path,destination)
        self.assertEqual((destination/'data/existing').read_text(),'keep')

    def test_framework_patch_is_idempotent_and_redacts_private_messages(self):
        root=self.root/'framework'
        stage=root/'core/pipeline/whitelist_check/stage.py'
        stage.parent.mkdir(parents=True)
        stage.write_text('async def process(self,event):\n        # 检查是否在白名单\n        pass\n',encoding='utf-8')
        bus=root/'core/event_bus.py'
        bus.write_text('def log(event):\n    print(event.get_message_outline())\n    print(event.get_message_outline())\n')
        patch_files(root)
        first=stage.read_text(encoding='utf-8')
        patch_files(root)
        self.assertEqual(stage.read_text(encoding='utf-8'),first)
        self.assertIn('QQ live administrator group policy',first)
        self.assertIn('removeprefix',first)
        self.assertIn('[private message]',bus.read_text(encoding='utf-8'))

    def test_linux_browser_and_font_paths_have_no_windows_dependency(self):
        from astrbot_plugin_food_fgo import platform_paths as paths
        with patch.object(paths,'os',SimpleNamespace(name='posix',environ={})):
            self.assertEqual(paths.stat_python(),'/opt/stat-venv/bin/python')
            self.assertIn('NotoSansCJK',paths.font_path().as_posix())
            playwright=Mock()
            paths.launch_browser(playwright)
            playwright.chromium.launch.assert_called_once_with(headless=True)

    def test_posix_lock_contract(self):
        from astrbot_plugin_food_fgo import process_lock as locks
        backend=SimpleNamespace(LOCK_EX=2,LOCK_NB=4,LOCK_UN=8,flock=Mock())
        with patch.object(locks,'os',SimpleNamespace(name='posix')),patch.object(locks,'fcntl',backend,create=True):
            with locks.operation_lock(self.root/'operation.lock'): pass
        self.assertEqual([call.args[1] for call in backend.flock.call_args_list],[6,8])

    def test_linux_verification_dispatches_to_public_relay(self):
        from astrbot_plugin_food_fgo import api_verification as verification
        parameters={'gt':'synthetic-gt','challenge':'synthetic-challenge'}
        notify=Mock()
        with patch.object(verification,'os',SimpleNamespace(name='posix',environ={})),patch.object(verification,'relay_verification',return_value={'validate':'synthetic-proof'}) as relay:
            self.assertEqual(verification.request_verification(parameters,notify,180),{'validate':'synthetic-proof'})
            relay.assert_called_once_with(parameters,notify,180)

    def test_server_config_path_rewrite_preserves_urls(self):
        from linux.launch import replace_paths
        value={'image':'E:\\qq-food-fgo-bot\\images\\help-card.png','endpoint':'https://example.com/api',
               'nested':['E:/FGO-Stat-Exporter/source/src']}
        result=replace_paths(value)
        self.assertEqual(result['image'],'/app/images/help-card.png')
        self.assertEqual(result['endpoint'],value['endpoint'])
        self.assertEqual(result['nested'],['/app/vendor/fgo-stat-exporter/src'])

    def test_restored_database_path_rewrite_keeps_rows(self):
        from linux.prepare_state import prepare
        data=self.root/'restored-data';data.mkdir()
        (data/'migration-receipt.json').write_text('{}')
        with closing(sqlite3.connect(data/'test.sqlite')) as db,db:
            db.execute('CREATE TABLE messages (id INTEGER PRIMARY KEY, content TEXT)')
            db.execute('INSERT INTO messages VALUES (1,?)',(json.dumps({'file':'E:/qq-food-fgo-bot/images/help-card.png'}),))
            db.execute('INSERT INTO messages VALUES (2,?)',('keep history',))
        self.assertTrue(prepare(data)['database_rows_preserved'])
        with closing(sqlite3.connect(data/'test.sqlite')) as db:
            rows=db.execute('SELECT content FROM messages ORDER BY id').fetchall()
            self.assertEqual(len(rows),2)
            self.assertEqual(json.loads(rows[0][0])['file'],'/app/images/help-card.png')
            self.assertEqual(rows[1][0],'keep history')

class ScanAliasTests(unittest.IsolatedAsyncioTestCase):
    async def test_panel_and_spaced_scan_aliases_select_correct_region(self):
        from astrbot_plugin_food_fgo import main
        import re
        with tempfile.TemporaryDirectory() as directory,patch.object(main,'PROJECT',Path(directory)),patch.dict(os.environ,{'ASTRBOT_TEST_GROUP_OPENID':'synthetic-group','ASTRBOT_ADDITIONAL_GROUP_OPENIDS':''}):
            bot=object.__new__(main.FoodFgo)
            bot.capture_qr=AsyncMock()
            for command,server in [('/抓包-扫码安卓','android'),('/抓包-扫码iOS','ios'),('抓包-扫码 安卓','android'),('抓包-扫码 ios','ios')]:
                self.assertIsNotNone(re.fullmatch(main.CAPTURE_COMMAND,command))
                event=Mock()
                event.get_platform_name.return_value='qq_official'
                event.is_private_chat.return_value=False
                event.get_group_id.return_value='synthetic-group'
                event.get_self_id.return_value='bot'
                event.get_messages.return_value=[main.At(qq='bot')]
                event.message_str=command
                event.send=AsyncMock()
                bot.capture_qr.reset_mock()
                await bot.capture_entry(event)
                bot.capture_qr.assert_awaited_once_with(event,server)

if __name__=='__main__': unittest.main()
