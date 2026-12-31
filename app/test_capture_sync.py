"""All public capture routes must stay in the release check, including aliases."""
from pathlib import Path
import ast
import re
import unittest

from astrbot_plugin_food_fgo.group_policy import COMMANDS, classify, binding_command_text

ROOT = Path(__file__).resolve().parent
ROUTES = {
    "default": ["抓包"],
    "materials": ["抓包-素材"],
    "bond": ["抓包-羁绊", "羁绊圣晶石"],
    "luck": ["抓包-最欧卡池", "抓包-最非卡池", "抓包-最欧卡池 全部", "抓包-最非卡池 五宝"],
    "five_detail": ["抓包-五星明细", "抓包-5星细明"],
    "strength": ["抓包-强度", "抓包-强度5星"],
    "roster": ["抓包-图鉴"],
    "android": ["抓包 安卓"],
    "ios": ["抓包 iOS"],
    "qr": ["抓包-扫码", "抓包-扫码 安卓"],
}


class CaptureCoverage(unittest.TestCase):
    def test_roll_replay_is_in_release(self):
        from sync_capture import ROLL, ROLL_FILES
        page=(ROLL/'public/index.html').read_text('utf8')
        server=(ROLL/'server.py').read_text('utf8')
        for name in ('video.js','replay.js','replay.css'):
            self.assertIn('public/'+name,ROLL_FILES)
            self.assertTrue((ROLL/'public'/name).is_file())
            self.assertIn('"'+name+'"',page)
            self.assertIn("'"+name+"'",server)
        for name in ('roomReplay','replays','replayExport','replayScope'):
            self.assertIn('id="'+name+'"',page)
        self.assertIn("post('api/replay'", (ROLL/'public/replay.js').read_text('utf8'))
        self.assertIn("act=='replay'", server)

    def test_grey_roll_scope_and_catalog(self):
        import json
        from greyroll.room_core import Rooms
        catalog=json.loads((ROOT/'greyroll/public/catalog.json').read_bytes())
        server=Rooms(catalog)
        master=json.loads((ROOT/'astrbot_plugin_food_fgo/bond-master.json').read_bytes())
        self.assertEqual(set(catalog), set(master['servants']))
        for region in ('CN','JP'):
            self.assertEqual(set(server._order[region]),
                             {k for k,v in master['servants'].items() if v['rarity']==5
                              and (region=='JP' or k not in master['jpOnly'])})
        self.assertTrue(any(v['rarity']==4 for v in catalog.values()))
        for path in ('greyroll/public/app.js','connect-agent.py','sites/qsnnn-connect/worker/server.js'):
            self.assertIn('greyRoll',(ROOT/path).read_text('utf8'))

    def test_roll_verification_is_independent(self):
        for command in ('报菜名', '/报菜名ABC123ABC123', '@青石小魔头 报菜名 abc123abc123'):
            self.assertEqual(classify(command),'qq_verify')
        self.assertEqual(classify('强度分析 abc123abc123'),'capture_strength')
        self.assertIsNone(binding_command_text('报菜名 123'))
        for path in ('public/index.html','public/app.js','server.py','build_catalog.py','room_core.py'):
            source=(ROOT/'greyroll'/path).read_text('utf8')
            self.assertNotRegex(source,r'强度分析|/api/strength/|strength-data')
        self.assertIn("txt('command','报菜名 '",(ROOT/'greyroll/public/app.js').read_text('utf8'))
        self.assertNotIn('报菜名',(ROOT/'astrbot-bridge.mjs').read_text('utf8'))

    def test_roll_open_to_verified_players(self):
        conf=(ROOT/'linux/nginx.conf').read_text('utf8')
        api=conf.split('location ^~ /roll/api/ {',1)[1].split('\n    }',1)[0]
        self.assertIn('limit_except POST { deny all; }',api)
        self.assertIn('proxy_pass http://qs_roll;',api)
        self.assertNotIn('_roll_acl',conf)
        self.assertNotIn('roll_create_denied',conf)
        self.assertIn('location = /api/roll/result {access_log off;return 403;}',conf)
        for path in ('greyroll/public/app.js','greyroll/public/index.html'):
            self.assertNotIn('管理员',(ROOT/path).read_text('utf8'))

    def test_roll_scan_is_separate_and_internal_claim_is_private(self):
        conf=(ROOT/'linux/nginx.conf').read_text('utf8')
        route=conf.split('location ^~ /roll/scan/ {',1)[1].split('\n    }',1)[0]
        self.assertIn('^/roll/scan/(start|state|close)$',route)
        self.assertIn('limit_except POST { deny all; }',route)
        self.assertIn('proxy_set_header Cookie "";',route)
        self.assertIn('proxy_pass http://qs_roll_scan/roll/scan/;',route)
        page=(ROOT/'greyroll/public/index.html').read_text('utf8')
        js=(ROOT/'greyroll/public/app.js').read_text('utf8')
        for name in ('authQQ','authScan','scanServer','scanStart','scanCancel','scanProfile'):
            self.assertIn(f'id="{name}"',page)
        for action in ('start','state','close'):
            self.assertIn('/roll/scan/'+action,js)
        self.assertNotIn('/claim',js)
        for path in ('scan_service.py','roll_snapshot.py'):
            self.assertNotRegex((ROOT/'greyroll'/path).read_text('utf8'),r'/api/strength/|strength-data|AccountStore')

    def test_roll_watch_is_read_only(self):
        conf=(ROOT/'linux/nginx.conf').read_text('utf8')
        watch=conf.split('location = /roll/api/watch {',1)[1].split('\n    }',1)[0]
        self.assertIn('limit_except POST { deny all; }',watch)
        self.assertIn('proxy_pass http://qs_roll/roll/api/watch;',watch)
        self.assertIn('proxy_set_header Cookie "";',watch)
        self.assertNotIn('auth_request /_roll_acl',watch)
        fallback=conf.split('location ^~ /roll/ {',1)[1].split('\n    }',1)[0]
        self.assertIn('limit_except GET { deny all; }',fallback)
        page=(ROOT/'greyroll/public/index.html').read_text('utf8')
        js=(ROOT/'greyroll/public/app.js').read_text('utf8')
        for name in ('spectator','participant','watch'):
            self.assertIn(f'id="{name}"',page)
        self.assertIn("post('api/watch',{code:invite()})",js)
        self.assertIn("post('api/watch',{code:session.code,since:data.since})",js)

    def test_registered_commands(self):
        self.assertEqual({"capture_"+key for key in ROUTES},
                         {key for key in COMMANDS if key.startswith("capture_")})

    def test_entry_and_permissions(self):
        tree=ast.parse((ROOT/'astrbot_plugin_food_fgo/main.py').read_bytes())
        pattern=''
        for stmt in tree.body:
            if isinstance(stmt, (ast.Assign, ast.AugAssign)):
                target=stmt.targets[0] if isinstance(stmt,ast.Assign) else stmt.target
                if isinstance(target, ast.Name) and target.id=='CAPTURE_COMMAND':
                    pattern+=ast.literal_eval(stmt.value)
        self.assertTrue(pattern)
        for key,texts in ROUTES.items():
            for text in texts:
                with self.subTest(command=text):
                    self.assertRegex(text,pattern)
                    self.assertEqual(classify(text),'capture_'+key)

    def test_missing_solo_dialog(self):
        web=ROOT/'sites/qsnnn-connect/strength'
        self.assertIn('id="openMissed"',(web/'index.html').read_text('utf8'))
        self.assertIn("data.missed",(web/'app.js').read_text('utf8'))
        self.assertIn('soloExtras',(web/'catalog.js').read_text('utf8'))

    def test_historic_pickups_survive_catalog_build(self):
        import json
        from copy import deepcopy
        from historical_pickups import apply_cn_pickups
        raw=(ROOT/'sites/qsnnn-connect/strength/catalog.js').read_text('utf8')
        catalog=json.loads(raw.partition('=')[2].strip().rstrip(';'))
        rebuilt=deepcopy(catalog)
        apply_cn_pickups(rebuilt)
        self.assertEqual(catalog,rebuilt)
        self.assertIn('apply_cn_pickups(catalog)',(ROOT/'build-luck-data.py').read_text('utf8'))

    def test_summon_boards(self):
        web=ROOT/'sites/qsnnn-connect/strength'
        html=(web/'index.html').read_text('utf8')
        app=(web/'app.js').read_text('utf8')
        for key in ('Career','Annual','One','Lucky','Voyage','Missed','Calibrate'):
            self.assertEqual(html.count(f'id="open{key}"'),1)
            self.assertIn(f"{key}:[",app)
        self.assertIn('Luck.investment(',app)
        self.assertIn('Luck.struggle(data,adjust,mode)',app)

    def test_poster_uses_ledger(self):
        source=(ROOT/'fgo-capture-worker.py').read_text('utf8')
        body=source.split('def apply_summon_totals(',1)[1].split('def main(',1)[0]
        for field in ['inclusiveRate','regularRate','regularPulls','regularHits','paidPulls','paidHits']:
            self.assertIn('a.'+field,body)
        self.assertNotIn('d.history.size',body)
        self.assertIn('Luck.rank(',source)
        self.assertIn('Luck.fiveStarRecords(',source)
