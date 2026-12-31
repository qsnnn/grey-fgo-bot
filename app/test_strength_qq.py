import base64
import gzip
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from contextlib import closing, nullcontext

from test_connect_agent import agent,tickets


class StrengthQQ(unittest.TestCase):
    @patch.object(agent, '_roll_bond_ids', return_value={'100100': (9300010,)})
    def test_grey_roll_verified_export(self, _mapping):
        book=Mock()
        job={'accountId':'cn1','hash':'b'*64,'operation':'roll','preset':'greyRoll'}
        ticket={'member':'synthetic-member','scope':'roll','expires':time.time()+90}
        settings={'token':'synthetic-internal-token'}
        base={
            'userGame':[dict(name='测试',lv=159,userId='private')],
            'userSvt':[dict(id=90101111,svtId=100100,lv=120,treasureDeviceLv1=5),
                       dict(id=90102222,svtId=100100,lv=100,treasureDeviceLv1=3,skillLv1=9),
                       dict(id=90103333,svtId=1100100,lv=65,treasureDeviceLv1=2),
                       dict(id=90104444,svtId=99999999,lv=1,treasureDeviceLv1=1)],
            'userSvtStorage':[dict(id=90105555,svtId=100200,lv=80)],
            'userSvtGrand':[dict(grandGraphId=1,userSvtId=90101111)],
            'userSvtCollection':[dict(svtId=100100,friendshipRank=14)],
            'userSvtAppendPassiveSkill':[dict(svtId=100100,unlockNums=[100,101])],
            'userSvtAppendPassiveSkillLv':[dict(userSvtId=90102222,appendPassiveSkillNums=[101],
                                                appendPassiveSkillLvs=[7])],
            'userGacha':[dict(gachaId=2,num=10)]}
        changed={'userSvtGrand':[dict(grandGraphId=1,userSvtId=90102222)]}
        raw={'cache':{'replaced':base,'updated':changed},'response':[{'usk':'private'}]}
        encoded=base64.b64encode(json.dumps(raw).encode()).decode()
        identity=None
        for server in ('ios','android','jp'):
            book.resolve.return_value={'key':'profile','server':server,'id':'cn1'}
            snap=dict(kind='statistics',server=server,data=encoded)
            with patch.object(agent,'account_operation_lock',return_value=nullcontext()), \
                 patch.object(agent.common,'relay') as relay, patch.object(agent.worker,'with_history') as history, \
                 patch.object(agent.worker,'statistics',return_value=snap),patch.object(agent.jp_worker,'operate',return_value=snap):
                agent.export_account_snapshot(settings,job,ticket,book)
                history.assert_not_called()
                result=relay.call_args.args[-1]
                self.assertEqual((result['status'],result['preset']),('complete','greyRoll'))
                self.assertIn('报菜名',result['message'])
                self.assertNotIn('强度',result['message'])
                data=gzip.decompress(base64.b64decode(result['stats']))
                for private in (b'private',b'synthetic-',b'userGacha',b'90102222'):
                    self.assertNotIn(private,data)
                projection=json.loads(data)
                self.assertEqual(set(projection),{'server','principal','greyRoll','players'})
                self.assertEqual((projection['server'],projection['greyRoll']),(server,1))
                self.assertRegex(projection['principal'],r'^[0-9a-f]{64}$')
                identity=identity or projection['principal']
                self.assertEqual(projection['principal'],identity)
                player,=projection['players']
                self.assertEqual(set(player),{'name','lv','units'})
                self.assertEqual((player['name'],player['lv']),('测试',159))
                self.assertEqual(set(player['units']),{'100100','1100100','100200'})
                self.assertEqual(player['units']['100100'],{
                    'lv':100,'grand':True,'np':3,'sk':[9,'?','?'],'bond':14,'ap':[1,7,'–','–','–'],
                    'bondCes':[]})
                self.assertEqual(player['units']['100200']['ap'], ['–']*5)
                self.assertFalse(player['units']['1100100']['grand'])
                agent.export_account_snapshot(settings,job,dict(ticket,member='different-owner'),book)
                other=json.loads(gzip.decompress(base64.b64decode(relay.call_args.args[-1]['stats'])))
                self.assertNotEqual(identity,other['principal'])
                agent.export_account_snapshot(settings,job,dict(ticket,scope='friends'),book)
                self.assertEqual(relay.call_args.args[-1]['status'],'error')

    def test_roll_bond_equipment_and_unknowns(self):
        base = {
            'userGame': [dict(name='测试', lv=160)],
            'userSvt': [dict(id=1, svtId=301300), dict(id=2, svtId=800100),
                        dict(id=3, svtId=100100), dict(id=4, svtId='9309050')],
            'userSvtCollection': [dict(svtId=100100, friendshipRank=15),
                                  dict(svtId=9300010, status=2, totalGetNum=1)],
        }
        changes = {'userSvt': [dict(id=1, lv=120)]}
        def project():
            raw = {'cache': {'replaced': base, 'updated': changes}}
            payload = base64.b64encode(json.dumps(raw).encode())
            data = agent.grey_roll_snapshot(payload, server='ios', member='test', token='test')
            return json.loads(gzip.decompress(base64.b64decode(data)))['players'][0]['units']

        with tempfile.TemporaryDirectory() as tmp, patch.object(agent, 'ROOT', Path(tmp)):
            master = Path(tmp)/'astrbot_plugin_food_fgo'/'bond-master.json'
            master.parent.mkdir()
            master.write_text(json.dumps({'servants': {k:{} for k in ('301300','800100','100100')}}))
            self.assertNotIn('bondCes', project()['800100'])
            mapping = Path(tmp)/'greyroll'/'bonds.json'
            mapping.parent.mkdir()
            mapping.write_text(json.dumps({
                '301300': [dict(id=9300440, name='面临魔境', icon=0)],
                '800100': [dict(id=9309050), dict(id=9311670)],
                '100100': [dict(id=9300010)],
            }))
            partial = project()
            self.assertEqual(partial['800100']['bondCes'], [9309050])
            self.assertNotIn('bondCes', partial['100100'])
            self.assertEqual(partial['301300']['lv'], 120)
            self.assertEqual(partial['301300']['ap'], ['?']*5)
            base['userSvtStorage'] = [dict(id=5, svtId=9300440), dict(id=6, svtId=9311670),
                                      dict(id=7, svtId=9300440), dict(id=8, svtId=9301420)]
            base['userSvtAppendPassiveSkill'] = [dict(svtId=301300, unlockNums=[100,101])]
            base['userSvtAppendPassiveSkillLv'] = [dict(userSvtId=1, appendPassiveSkillNums=[100,101],
                                                        appendPassiveSkillLvs=[8])]
            full = project()
            self.assertEqual(set(full), {'301300','800100','100100'})
            self.assertEqual(full['800100']['bondCes'], [9309050,9311670])
            self.assertEqual(full['301300']['bondCes'], [9300440])
            self.assertEqual(full['100100']['bondCes'], [])
            self.assertEqual(full['301300']['ap'], [8,'?','?','?','?'])

    def test_roll_requires_own_scope_operation_and_preset(self):
        ticket=dict(member='synthetic-owner',scope='roll',expires=time.time()+90)
        job=dict(accountId='cn1',hash='a'*64,operation='roll',preset='greyRoll')
        with patch.object(agent.common,'read_secret',return_value=ticket) as read, \
             patch.object(agent,'AccountBook') as accounts,patch.object(agent,'export_account_snapshot') as export, \
             patch.object(agent.common,'relay') as relay:
            agent.process({},job)
            export.assert_called_once_with({},job,ticket,accounts.return_value)
            export.reset_mock()
            accounts.reset_mock()
            for scope,op,preset in [('roll','strength',None),('roll','strength','greyRoll'),
                                    ('roll','friends',None),('roll','roll',None),
                                    ('strength','strength','greyRoll'),('strength','roll','greyRoll'),
                                    ('friends','roll','greyRoll'),(None,'roll','greyRoll')]:
                with self.subTest(scope=scope,op=op,preset=preset):
                    read.return_value=dict(ticket,scope=scope)
                    agent.process_claimed({},dict(job,operation=op,preset=preset))
                    result=relay.call_args.args[-1]
                    self.assertEqual(result['status'],'error')
                    self.assertNotIn('stats',result)
                    if op=='roll':
                        self.assertEqual(result['preset'],'greyRoll')
                        self.assertIn('报菜名',result['message'])
                        self.assertNotIn('强度',result['message'])
            export.assert_not_called()
            accounts.assert_not_called()

    def test_roll_confirmation_is_separate(self):
        code='ABCD12345678'
        found={'hash':'b'*64,'expires':int(time.time())+200,'qq':'12345678','scope':'roll'}
        with tempfile.TemporaryDirectory() as tmp, patch.object(tickets.common,'DATA',Path(tmp)/'connect'), \
             patch.object(tickets.common,'config',return_value={}), \
             patch.object(tickets.common,'relay',return_value=found) as relay, \
             patch.object(tickets.common,'write_secret') as write,patch.object(tickets,'AccountBook') as book:
            book.return_value.public.return_value=[]
            admin=Path(tmp)/'admin'
            admin.mkdir()
            self.assertIn('尚未绑定',tickets.roll_confirm('owner',code)['message'])
            book.return_value.public.assert_called_once_with('owner')
            book.reset_mock()
            write.assert_not_called()
            with closing(sqlite3.connect(admin/'friend-reminders.sqlite')) as conn, conn:
                conn.execute('create table qq_identities(qq text,owner text)')
                conn.execute("insert into qq_identities values('12345678','owner')")
            self.assertIn('无法确认',tickets.roll_confirm('other',code)['message'])
            book.assert_not_called()
            write.assert_not_called()
            self.assertIn('尚未绑定',tickets.roll_confirm('owner',code)['message'])
            self.assertEqual(relay.call_args.args[-1]['accounts'],[])
            write.assert_not_called()
            relay.reset_mock()
            book.return_value.public.reset_mock()
            account={'id':'cn1','server':'ios','label':'国服1','default':True}
            book.return_value.public.return_value=[dict(account,uid='private',status='private')]
            reply=tickets.roll_confirm('owner',code.lower())['message']
            self.assertIn('报菜名验证完成',reply)
            self.assertNotIn('强度',reply)
            book.return_value.public.assert_called_once_with('owner')
            self.assertEqual([c.args[1] for c in relay.call_args_list],['roll-lookup','roll-lookup','confirm'])
            self.assertEqual(relay.call_args.args[-1],{'hash':found['hash'],'scope':'roll','numberMatched':True,'accounts':[account]})
            self.assertEqual(write.call_args.args[1]['scope'],'roll')
            write.reset_mock()
            found['scope']='strength'
            for bad in (code,'invalid'):
                reply=tickets.roll_confirm('owner',bad)['message']
                self.assertIn('报菜名',reply)
                self.assertNotIn('强度',reply)
            write.assert_not_called()

    def test_unregistered_roll_uses_only_qq_sender(self):
        code='ABC123ABC123'
        lookup={'hash':'c'*64,'expires':int(time.time())+200,'qq':'12345678','scope':'roll'}
        account={'id':'cn1','label':'国服1','server':'android','default':True}
        with tempfile.TemporaryDirectory() as tmp, patch.object(tickets.common,'DATA',Path(tmp)/'connect'), \
             patch.object(tickets.common,'config',return_value={}), \
             patch.object(tickets.common,'relay',return_value=lookup) as relay, \
             patch.object(tickets.common,'write_secret') as write,patch.object(tickets,'AccountBook') as book:
            admin=Path(tmp)/'admin'
            admin.mkdir()
            db=admin/'friend-reminders.sqlite'
            with closing(sqlite3.connect(db)) as conn, conn:
                conn.execute('create table qq_identities(qq text,owner text)')
                conn.execute("insert into qq_identities values('98765432','another')")
            book.return_value.public.return_value=[dict(account,uid='hidden')]
            self.assertIn('无法确认',tickets.roll_confirm('another',code)['message'])
            self.assertIn('失效',tickets.roll_confirm('',code)['message'])
            book.assert_not_called()
            write.assert_not_called()
            self.assertIn('报菜名验证完成',tickets.roll_confirm('ordinary-member',code.lower())['message'])
            book.return_value.public.assert_called_once_with('ordinary-member')
            self.assertEqual(write.call_args.args[1]['member'],'ordinary-member')
            self.assertEqual(relay.call_args.args[1:],
                ('confirm',dict(hash=lookup['hash'],scope='roll',accounts=[account],
                                numberMatched=False,senderVerified=True,senderConfirmation=code)))
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute('select * from qq_identities').fetchall(),[('98765432','another')])

    def test_owner_sender_and_minimal_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'admin').mkdir()
            db=sqlite3.connect(root/'admin'/'friend-reminders.sqlite')
            db.execute('create table qq_identities(qq text,owner text)')
            db.execute("insert into qq_identities values('12345678','owner')")
            db.commit()
            db.close()
            found={'hash':'b'*64,'expires':int(time.time())+200,'qq':'12345678','scope':'strength'}
            account={'id':'cn1','server':'ios','label':'国服1','default':True,'uid':'private','status':'private'}
            relay=Mock(return_value=found)
            with patch.object(tickets.common,'DATA',root/'connect'),patch.object(tickets.common,'config',return_value={}),patch.object(tickets.common,'relay',relay),patch.object(tickets.common,'write_secret') as write,patch.object(tickets,'AccountBook') as book:
                book.return_value.public.return_value=[account]
                tickets.strength_confirm('other','ABCDEF456789')
                book.assert_not_called()
                write.assert_not_called()
                tickets.strength_confirm('owner','ABCDEF456789')
                book.return_value.public.assert_called_once_with('owner')
                payload=relay.call_args.args[-1]
                self.assertTrue(payload['numberMatched'])
                self.assertNotIn('uid',payload['accounts'][0])
                self.assertNotIn('status',payload['accounts'][0])
                self.assertEqual(write.call_args.args[1]['scope'],'strength')
                found['qq']='5555555'
                tickets.strength_confirm('unmapped','ABCDEF456789')
                self.assertFalse(relay.call_args.args[-1]['numberMatched'])
                self.assertEqual(write.call_args.args[1]['member'],'unmapped')

    def test_strength_export(self):
        book=Mock()
        job={'accountId':'cn1','hash':'b'*64,'operation':'strength'}
        t={'member':'owner','scope':'strength','expires':time.time()+90}
        raw={'cache':{'replaced':{'userGame':[{'userId':'secret','name':'test'}],'userGacha':[{'gachaId':1,'num':31}],'userItem':[{'itemId':1}]}},'response':[{'usk':'secret'}]}
        for server in ('ios','jp'):
            book.resolve.return_value={'key':'profile','server':server,'id':'cn1'}
            snap={'kind':'statistics','server':server,'data':base64.b64encode(json.dumps(raw).encode()).decode()}
            with patch.object(agent,'account_operation_lock',return_value=nullcontext()), \
                 patch.object(agent.common,'relay') as relay, \
                 patch.object(agent.worker,'statistics',return_value=snap) as cn, \
                 patch.object(agent.worker,'with_history',return_value=snap) as history, \
                 patch.object(agent.jp_worker,'operate',return_value=snap) as jp:
                agent.export_account_snapshot({},job,t,book)
                if server=='jp':
                    jp.assert_called_once_with('profile',statistics=True)
                    history.assert_not_called()
                else:
                    cn.assert_called_once_with('profile')
                    history.assert_called_once_with('profile',snap)
                result=relay.call_args.args[-1]
                self.assertEqual(result['status'],'complete')
                self.assertNotIn('preset',result)
                data=gzip.decompress(base64.b64decode(result['stats']))
                self.assertNotIn(b'secret',data)
                self.assertNotIn(b'userItem',data)
                self.assertIn(b'userGacha',data)
