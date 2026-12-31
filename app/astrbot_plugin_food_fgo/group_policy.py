"""Live group permissions. No credentials or message bodies are stored here."""
import json
import re
import sqlite3
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path

CATEGORIES = {'pig':'今日猪猪','daily':'群日报','help':'帮助','binding':'账号绑定','friends':'好友档案',
              'capture':'抓包统计','bond':'羁绊圣晶石','exchange':'青苹果兑换',
              'exchange_schedule':'预约兑换','online':'预约上线',
              'food':'美食与饮食记录','fgo':'FGO资料','chat':'AI聊天','bili':'B站动态推送'}
COMMANDS = {
 'pig_play':('pig','抽猪猪、图鉴、排行、改名及按钮'),
 'daily_report':('daily','查看群日报 / 群日报1～7'),
 'daily_subscription':('daily','订阅群日报'), 'daily_cancel':('daily','取消群日报订阅'),
 'help':('help','帮助'), 'binding':('binding','绑定账号 / 确认绑定'),
 'accounts_list':('binding','我的账号'), 'account_default':('binding','默认账号 国服1 / 日服1'),
 'capture_default':('capture','抓包（绑定默认区服）'),
 'capture_materials':('capture','抓包-素材（统计长图＋全从者999缺口）'),
 'friends_export':('friends','好友导出（网页查询及导出 Excel）'),
 'capture_bond':('bond','羁绊圣晶石 / 抓包-羁绊（剩余可挖石）'),
 'capture_luck':('capture','抓包-最欧卡池 / 抓包-最非卡池（限定五星抽数与平均每宝）'),
 'capture_five_detail':('capture','抓包-5星细明 / 抓包-5星明细（五星从者召唤实录）'),
 'capture_strength':('capture','抓包-强度 / 抓包-强度5星（综合评分）'),
 'capture_roster':('capture','抓包-图鉴（从者头像、技能、追加、宝具）'),
 'capture_android':('capture','抓包 安卓'), 'capture_ios':('capture','抓包 iOS'),
 'capture_qr':('capture','抓包-扫码（含安卓）'),
 'exchange_all':('exchange','兑换（全部）'), 'exchange_one':('exchange','兑换1个 / 兑换一个'),
 'exchange_status':('exchange','兑换状态'), 'legacy_binding':('binding','旧兑换绑定码'),
 'schedule_create':('exchange_schedule','创建兑换预约 / 预约 7天 08:00 国服1'),
 'schedule_list':('exchange_schedule','查看兑换预约 / 预约列表'),
 'schedule_cancel':('exchange_schedule','取消兑换预约 / 取消预约编号、全部'),
 'online_create':('online','创建上线预约 / 预约上线'),
 'online_list':('online','查看上线预约 / 预约上线列表'),
 'online_cancel':('online','取消上线预约 / 取消预约上线'),
 'online_admin':('online','预约上线总开关指令（仍限机器人所有者）'),
 'food_recommend':('food','今天吃什么 / 吃什么'), 'food_recipe':('food','怎么做 / 做法'),
 'food_record':('food','我今天吃了…'), 'food_total':('food','今天吃了多少'),
 'food_estimate':('food','我想吃…'), 'fgo_query':('fgo','FGO指令说明'),
 'fgo_servant':('fgo','FGO 从者（含国服/日服）'), 'fgo_bond':('fgo','FGO 羁绊'),
 'fgo_story':('fgo','FGO 故事'), 'fgo_materials':('fgo','FGO 素材（技能/追加/再临/等级）'),
 'chat':('chat','自由聊天'), 'bili_push':('bili','官号动态推送'),
 'checkin_card':('fgo','小程序签到（签到图片）'),
 'bili_bind':('bili','确认动态推送'),
}

# Derive missing switches from the old permissions until an administrator saves
# the expanded form. Explicit values always take precedence.
_CATEGORY_INHERIT = {'exchange_schedule':'exchange',
                     'online':'binding', 'bond':'capture'}
_COMMAND_INHERIT = {
 'schedule_create':'exchange_all','schedule_list':'exchange_status','schedule_cancel':'exchange_all',
 'online_create':'accounts_list','online_list':'accounts_list','online_cancel':'accounts_list',
 'online_admin':'accounts_list','capture_roster':'capture_default',
 'daily_cancel':'daily_subscription','capture_strength':'capture_roster','capture_luck':'capture_roster',
 'capture_five_detail':'capture_luck',
}


def permission_fields(features, commands):
    features, commands = dict(features), dict(commands)
    for child, parent in _CATEGORY_INHERIT.items():
        features.setdefault(child, features.get(parent, True))
    for child, parent in _COMMAND_INHERIT.items():
        commands.setdefault(child, commands.get(parent, True))
    return features, commands
DEFAULT_LIMITS = {'api':4, 'render':2, 'bridge':3, 'qr':2, 'capacity':500}
MAX_LIMITS = {'api':10, 'render':10, 'bridge':10, 'qr':10, 'capacity':2000}
BINDING_COMMAND = r'^\s*(?:@(?:青石小魔头|小馆联调)\s+)?/?\s*(?:绑定账号|首次绑定|绑定网站|报菜名(?:\s*[a-fA-F0-9]{12})?|强度分析\s+[a-fA-F0-9]{12}|好友导出(?:\s+[a-fA-F0-9]{12})?|确认绑定\s*[a-fA-F0-9]{12})\s*$'

def binding_command_text(text):
    text = unicodedata.normalize('NFKC',text or '').strip()
    if not re.fullmatch(BINDING_COMMAND,text): return None
    text = re.sub(r'^@(?:青石小魔头|小馆联调)\s+','',text).removeprefix('/').strip()
    return re.sub(r'^确认绑定\s*', '确认绑定 ', text)

PIG_COMMANDS = {
    'draw': ('今日猪猪','我的猪猪','抽猪猪','pig'),
    'atlas': ('猪图鉴','小猪图鉴','今日猪猪图鉴'),
    'rank': ('猪排行','小猪排行','今日猪猪排行'),
    'group_rank': ('群排行','猪群排行','猪猪群排行'),
    'help': ('猪猪帮助','猪猪菜单','pig帮助'),
    'rename': ('猪猪改名','猪猪昵称','猪猪起名'),
}

def pig_command(text):
    text = unicodedata.normalize('NFKC',text or '').strip()
    text = re.sub(r'^@(?:青石小魔头|小馆联调)\s+', '', text)
    parts = text.removeprefix('/').strip().split(None,1)
    for action,names in PIG_COMMANDS.items():
        if parts and parts[0].casefold() in names:
            return action, parts[1] if len(parts)>1 else ''
    return None

def classify(text):
    if pig_command(text):return 'pig_play'
    text = unicodedata.normalize('NFKC',text or '').strip().removeprefix('/').strip().casefold().rstrip('？?。！!')
    if re.fullmatch(r'确认提醒\s+[a-fA-F0-9]{12}',text):return 'qq_verify'
    if re.match(r'(?:关联提醒|关联qq)\s+[a-fA-F0-9]{12}(?:\s|$)',text):return 'qq_verify'
    if re.fullmatch(r'群日报(?:\s*[1-7])?',text):return 'daily_report'
    if text == '群日报订阅':return 'daily_subscription'
    if text == '群日报取消订阅':return 'daily_cancel'
    if re.fullmatch(r'(?:(?:开启|关闭)预约上线|预约上线\s*(?:开启|关闭))',text):return 'online_admin'
    if text in {'预约上线列表','预约上线 列表','查看预约上线','上线预约列表'}:return 'online_list'
    if re.match(r'取消预约上线(?:\s|$)|预约上线\s+取消(?:\s|$)',text):return 'online_cancel'
    if text.startswith('预约上线'):return 'online_create'
    if text=='我的账号':return 'accounts_list'
    if re.match(r'预约列表(?:\s|$)',text):return 'schedule_list'
    if re.match(r'取消预约',text):return 'schedule_cancel'
    if re.match(r'预约(?:\s|$)',text):return 'schedule_create'
    legacy=re.match(r'fgo\s+(tree|种树|定时)(?:\s+(.*))?$',text)
    if legacy:
        if re.match(r'(?:cancel|取消)(?:\s|$)',legacy[2] or ''):return 'schedule_cancel'
        if legacy[1]=='定时':return 'schedule_list'
        return 'schedule_create' if legacy[2] else 'exchange_all'
    if re.fullmatch(r'默认账号\s+(?:国服|日服)[1-9][0-9]*',text):return 'account_default'
    text=re.sub(r'\s+(?:国服|日服)[1-9][0-9]*(?=\s|$)','',text)
    if re.fullmatch(r'(?:fgo\s+)?羁绊圣晶石(?:\s*(?:安卓|ios))?',text):return 'capture_bond'
    if text in {'help','帮助'}: return 'help'
    parsed_binding=binding_command_text(text)
    if parsed_binding is not None:
        if parsed_binding.startswith('报菜名'):return 'qq_verify'
        if parsed_binding.startswith('强度分析'):return 'capture_strength'
        if parsed_binding=='好友导出':return 'friends_export'
        if parsed_binding.startswith('好友导出 '):return 'qq_verify'
        return 'binding'
    if re.match(r'^(绑定账号|首次绑定|绑定网站|好友导出|确认绑定)(?:\s|$)',text): return 'binding'
    if text.startswith('抓包') or text.startswith('fgo 抓包'):
        if re.search(r'抓包\s*[-－—]\s*[5五]星(?:细明|明细)(?:\s*(?:安卓|ios))?$',text):return 'capture_five_detail'
        if re.search(r'抓包\s*[-－—]\s*最[欧非]卡池(?:\s*(?:[1-5一二三四五]宝|全期|全部))?(?:\s*(?:安卓|ios))?$',text):return 'capture_luck'
        if re.search(r'抓包\s*[-－—]\s*强度(?:\s*[5五]星)?(?:\s*(?:安卓|ios))?$',text):return 'capture_strength'
        if re.search(r'抓包\s*[-－—]\s*图鉴(?:\s*(?:安卓|ios))?$',text):return 'capture_roster'
        if re.search(r'抓包\s*[-－—]\s*羁绊(?:\s*(?:安卓|ios))?$',text):return 'capture_bond'
        if re.search(r'抓包\s*[-－—]\s*素材(?:\s*(?:安卓|ios))?$',text): return 'capture_materials'
        if '扫码' in text: return 'capture_qr'
        if re.search(r'抓包\s*安卓$',text): return 'capture_android'
        if re.search(r'抓包\s*ios$',text): return 'capture_ios'
        return 'capture_default'
    if text == '兑换状态': return 'exchange_status'
    if re.fullmatch(r'兑换\s*[1一]\s*个',text): return 'exchange_one'
    if text == '兑换': return 'exchange_all'
    if text == '小程序签到': return 'checkin_card'
    if re.match(r'签到\s*[-－—]\s*绑定',text): return 'legacy_binding'
    if text.startswith('确认动态推送'): return 'bili_bind'
    if text in {'吃什么','今天吃什么','换一个','换一道','再推荐一个'}: return 'food_recommend'
    if '怎么做' in text or text.startswith('做法 '): return 'food_recipe'
    if text.startswith('我今天吃了'): return 'food_record'
    if text == '今天吃了多少': return 'food_total'
    if text.startswith('我想吃'): return 'food_estimate'
    if re.match(r'fgo(?:\s|$)',text):
        match = re.match(r'fgo\s+(?:(?:cn|jp)\s+)?(从者|羁绊|故事|素材)(?:\s|$)',text)
        return {'从者':'fgo_servant','羁绊':'fgo_bond','故事':'fgo_story','素材':'fgo_materials'}[match[1]] if match else 'fgo_query'
    return 'chat'

class GroupPolicy:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript('''CREATE TABLE IF NOT EXISTS groups (
              id TEXT PRIMARY KEY, label TEXT NOT NULL, enabled INTEGER NOT NULL,
              features TEXT NOT NULL DEFAULT '{}', commands TEXT NOT NULL DEFAULT '{}',
              seen REAL NOT NULL, revision INTEGER NOT NULL DEFAULT 0);
              CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS metrics (kind TEXT PRIMARY KEY, running INTEGER, waiting INTEGER, updated REAL);''')
            db.execute('''CREATE TABLE IF NOT EXISTS checkin_reminders (
              group_id TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0,
              interval_days INTEGER NOT NULL DEFAULT 3, next_at REAL, last_sent REAL,
              status TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL DEFAULT 0)''')
            db.execute('INSERT OR IGNORE INTO settings VALUES (1,?)',(json.dumps(DEFAULT_LIMITS),))

    @contextmanager
    def db(self):
        connection = sqlite3.connect(self.path,timeout=5)
        connection.row_factory = sqlite3.Row
        changed=False
        try:
            with connection: yield connection
            changed=connection.total_changes>0
        finally:
            connection.close()
            if changed:
                from .policy_events import notify_commit
                notify_commit(self.path)

    def observe(self, group, label=None, enabled=False):
        if not isinstance(group,str) or not re.fullmatch(r'[\w:-]{1,160}',group):
            raise ValueError('群标识无效')
        with self.db() as db:
            db.execute('INSERT OR IGNORE INTO groups (id,label,enabled,seen) VALUES (?,?,?,?)',
                       (group,label or ('群 '+group[:8]+'…'),int(enabled),time.time()))

    def group(self, group):
        with self.db() as db:
            row = db.execute('SELECT * FROM groups WHERE id=?',(group,)).fetchone()
        if not row: return None
        result = dict(row)
        result['enabled'] = bool(result['enabled'])
        for key in ('features','commands'): result[key] = json.loads(result[key])
        result['features'], result['commands'] = permission_fields(result['features'], result['commands'])
        result['reminder'] = self.reminder(group)
        return result

    def reminder(self, group):
        with self.db() as db:
            row = db.execute('SELECT * FROM checkin_reminders WHERE group_id=?',(group,)).fetchone()
        if not row: return {'enabled':False,'interval_days':3,'next_at':None,'last_sent':None,'status':''}
        result = dict(row)
        result.pop('group_id'); result.pop('revision')
        result['enabled'] = bool(result['enabled'])
        return result

    def allows(self, group, command=None):
        row = self.group(group)
        if not row or not row['enabled']: return False
        if command is None: return True
        # QQ ownership verification is a baseline login capability, independent
        # of game-account binding and other feature/command switches.
        if command=='qq_verify': return True
        if command not in COMMANDS: return False
        category = COMMANDS[command][0]
        return row['features'].get(category,True) and row['commands'].get(command,True)

    def update_group(self, group, value):
        if set(value) not in ({'label','enabled','features','commands','revision'}, {'label','enabled','features','commands','revision','reminder'}): raise ValueError('配置字段不完整')
        reminder = value.get('reminder')
        if reminder is not None and (not isinstance(reminder,dict) or set(reminder)!={'enabled','interval_days'} or type(reminder['enabled']) is not bool or type(reminder['interval_days']) is not int or not 1 <= reminder['interval_days'] <= 365):
            raise ValueError('提醒间隔需为1至365天')
        if not isinstance(value['label'],str) or not 1 <= len(value['label'].strip()) <= 60: raise ValueError('群备注需为1至60个字符')
        if type(value['enabled']) is not bool or type(value['revision']) is not int: raise ValueError('开关或版本无效')
        for field, catalogue in [('features',CATEGORIES),('commands',COMMANDS)]:
            if not isinstance(value[field],dict) or any(k not in catalogue or type(v) is not bool for k,v in value[field].items()):
                raise ValueError('功能或指令开关无效')
        with self.db() as db:
            changed = db.execute('UPDATE groups SET label=?,enabled=?,features=?,commands=?,revision=revision+1 WHERE id=? AND revision=?',
              (value['label'].strip(),int(value['enabled']),json.dumps(value['features']),json.dumps(value['commands']),group,value['revision'])).rowcount
            if not changed: raise ValueError('配置已被更新，请刷新后再保存')
            if reminder is not None:
                previous = db.execute('SELECT * FROM checkin_reminders WHERE group_id=?',(group,)).fetchone()
                reset = not previous or bool(previous['enabled']) != reminder['enabled'] or previous['interval_days'] != reminder['interval_days']
                next_at = time.time()+reminder['interval_days']*86400 if reminder['enabled'] else None
                db.execute('''INSERT INTO checkin_reminders (group_id,enabled,interval_days,next_at) VALUES (?,?,?,?)
                  ON CONFLICT(group_id) DO UPDATE SET enabled=excluded.enabled,interval_days=excluded.interval_days,
                  next_at=CASE WHEN ? THEN excluded.next_at ELSE checkin_reminders.next_at END,
                  revision=revision+1''',(group,int(reminder['enabled']),reminder['interval_days'],next_at,int(reset)))
        if not changed: raise ValueError('配置已被更新，请刷新后再保存')

    def limits(self):
        with self.db() as db: return {**DEFAULT_LIMITS, **json.loads(db.execute('SELECT value FROM settings WHERE id=1').fetchone()[0])}

    def update_limits(self, value):
        if isinstance(value, dict) and set(value) == set(DEFAULT_LIMITS) - {'capacity'}:
            value = {**value, 'capacity': self.limits()['capacity']}
        if not isinstance(value,dict) or set(value) != set(DEFAULT_LIMITS) or any(type(v) is not int or not 1 <= v <= MAX_LIMITS[k] for k,v in value.items()):
            raise ValueError('并发参数超出范围')
        with self.db() as db: db.execute('UPDATE settings SET value=? WHERE id=1',(json.dumps(value),))

    def metric(self,kind,running,waiting):
        with self.db() as db:
            db.execute('INSERT INTO metrics VALUES (?,?,?,?) ON CONFLICT(kind) DO UPDATE SET running=excluded.running,waiting=excluded.waiting,updated=excluded.updated',
                       (kind,running,waiting,time.time()))

    def snapshot(self):
        with self.db() as db:
            ids = [row[0] for row in db.execute('SELECT id FROM groups ORDER BY seen,id')]
            metrics = [dict(row) for row in db.execute('SELECT * FROM metrics')]
        return {'groups':[self.group(group) for group in ids], 'categories':CATEGORIES,
                'commands':{k:{'category':v[0],'label':v[1]} for k,v in COMMANDS.items()},
                'limits':self.limits(),'max_limits':MAX_LIMITS,'metrics':metrics}

def seed_groups(policy, root):
    root = Path(root)/'data/astrbot'
    for filename,label in [('official-test-group.txt','示例群 A'),('official-additional-groups.txt','示例群 B')]:
        path = root/filename
        if path.exists():
            for index, group in enumerate(path.read_text().splitlines()):
                if group.strip(): policy.observe(group.strip(),label if index == 0 else '已配置群 '+str(index+1),enabled=True)
