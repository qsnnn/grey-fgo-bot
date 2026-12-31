"""Opt-in friend inactivity reminders. Never changes game account bindings."""
import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ = timezone(timedelta(hours=8))


def account_catalogue(root):
    from .account_book import AccountBook
    from .secret_store import unprotect
    book = AccountBook(Path(root)/'data/astrbot')
    result = []
    for path in book.directory.glob('*.bin'):
        cat = json.loads(unprotect(path.read_bytes(), 'FGO account book'))
        for item in cat.get('accounts', []):
            record = book.store.load(item['key']) or {}
            session = record.get('game_session') or {}
            if book.verified(record) and item['server'] in ('ios', 'android'):
                ident = hashlib.sha256((cat['owner']+'\0'+item['id']).encode()).hexdigest()
                result.append(dict(id=ident, owner=cat['owner'], account_id=item['id'],
                    key=item['key'], uid=str(session['friend_uid']), server=item['server'], label=item['label']))
            record.clear()
    return result


class FriendReminders:
    def __init__(self, root, policy, catalogue=None):
        self.root = Path(root)
        self.policy = policy
        self.catalogue = catalogue or (lambda: account_catalogue(self.root))
        self.path = self.root/'data/astrbot/admin/friend-reminders.sqlite'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript('''
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS rules (
                  id TEXT PRIMARY KEY, uid TEXT NOT NULL, group_id TEXT NOT NULL,
                  enabled INTEGER NOT NULL, times TEXT NOT NULL, threshold INTEGER NOT NULL,
                  revision INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT '',
                  last_checked REAL, last_sent REAL);
                CREATE TABLE IF NOT EXISTS members (
                  rule_id TEXT NOT NULL, uid TEXT NOT NULL, qq TEXT NOT NULL,
                  openid TEXT NOT NULL DEFAULT '', confirmation TEXT NOT NULL,
                  expires REAL NOT NULL, PRIMARY KEY(rule_id,uid));
                CREATE TABLE IF NOT EXISTS qq_identities (
                  qq TEXT PRIMARY KEY, owner TEXT NOT NULL UNIQUE, created REAL NOT NULL, source TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS qq_lookup_codes (
                  qq TEXT PRIMARY KEY, confirmation TEXT NOT NULL UNIQUE, expires REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS mention_tests (
                  request_id TEXT PRIMARY KEY, qq TEXT NOT NULL, account_id TEXT NOT NULL,
                  group_id TEXT NOT NULL, created REAL NOT NULL, result TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS runs (
                  rule_id TEXT NOT NULL, slot TEXT NOT NULL, at REAL NOT NULL,
                  status TEXT NOT NULL, PRIMARY KEY(rule_id,slot));
            ''')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def snapshot(self,owner=None):
        accounts = [{k:a[k] for k in ('id','uid','server','label')} for a in self.catalogue() if owner is None or a.get('owner')==owner]
        ids={a['id'] for a in accounts}
        with self.db() as db:
            rules = []
            for r in db.execute('SELECT * FROM rules ORDER BY id'):
                if owner is not None and r['id'] not in ids:continue
                r = dict(r); r['enabled'] = bool(r['enabled']); r['times'] = json.loads(r['times'])
                r['members'] = [dict(uid=m['uid'], qq=m['qq'], confirmed=bool(m['openid']),
                    confirmation='' if m['openid'] else m['confirmation'], expires=m['expires'])
                    for m in db.execute('SELECT * FROM members WHERE rule_id=? ORDER BY uid', (r['id'],))]
                rules.append(r)
        return dict(accounts=accounts, rules=rules, timezone='Asia/Shanghai')

    def lookup(self,qq):
        if not isinstance(qq,str) or not re.fullmatch(r'[1-9]\d{4,11}',qq):raise ValueError('请填写有效的QQ号')
        with self.db() as db:
            identity=db.execute('SELECT owner FROM qq_identities WHERE qq=?',(qq,)).fetchone()
            if not identity:
                pending=db.execute('SELECT * FROM qq_lookup_codes WHERE qq=?',(qq,)).fetchone()
                if not pending or pending['expires']<=time.time():
                    code=secrets.token_hex(6).upper();expires=time.time()+7*86400
                    db.execute('INSERT OR REPLACE INTO qq_lookup_codes VALUES(?,?,?)',(qq,code,expires))
                else:code=pending['confirmation'];expires=pending['expires']
                return dict(qq=qq,accounts=[],rules=[],timezone='Asia/Shanghai',registration={'command':'关联QQ '+code+' @对应QQ成员','expires':expires},message='此QQ尚未登记平台身份。请管理员在任一已开启群里 @机器人，发送下方指令并真正 @对应成员；本人无需操作。')
        result=self.snapshot(identity['owner']);result['qq']=qq
        result['message']='' if result['accounts'] else '这个QQ没有可用的已验证国服绑定账号。'
        return result

    def require_qq_account(self,qq,ident):
        result=self.lookup(qq)
        if ident not in {a['id'] for a in result['accounts']}:raise ValueError('该账号不属于当前查询的QQ，请重新查询选择')

    def test_mention(self,value,send):
        if set(value)!={'qq','id','group_id','request_id'} or not re.fullmatch(r'[a-f0-9]{32}',str(value.get('request_id',''))):raise ValueError('测试参数无效')
        self.require_qq_account(value['qq'],value['id'])
        if not self.policy.allows(value['group_id']):raise ValueError('目标群未开启')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            previous=db.execute('SELECT * FROM mention_tests WHERE request_id=?',(value['request_id'],)).fetchone()
            if previous:
                if (previous['qq'],previous['account_id'],previous['group_id'])!=(value['qq'],value['id'],value['group_id']):raise ValueError('测试编号已被使用')
                return json.loads(previous['result'])
            db.execute('DELETE FROM mention_tests WHERE created<?',(time.time()-30*86400,))
            db.execute('INSERT INTO mention_tests VALUES(?,?,?,?,?,?)',(value['request_id'],value['qq'],value['id'],value['group_id'],time.time(),json.dumps({'accepted':False,'status':'sending'})))
        try:result=send(value['qq'],value['group_id'],value['request_id'])
        except Exception as error:
            result={'accepted':False,'error':str(error)[:200] if isinstance(error,ValueError) else type(error).__name__}
        with self.db() as db:db.execute('UPDATE mention_tests SET result=? WHERE request_id=?',(json.dumps(result),value['request_id']))
        return result

    def save_scoped(self,value):
        value=dict(value);qq=value.pop('qq',None)
        self.require_qq_account(qq,value.get('id'));self.save(value)
        return self.lookup(qq)

    def register_qq_mentioned(self,group,code,raw,bot_id):
        if not self.policy.allows(group):raise ValueError('此群未开启')
        owner=self._mentioned_member(raw,bot_id)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            pending=db.execute('SELECT * FROM qq_lookup_codes WHERE confirmation=? AND expires>?',(code.upper(),time.time())).fetchone()
            if not pending:raise ValueError('QQ关联码已过期或已使用，请回后台重新查询')
            try:db.execute('INSERT INTO qq_identities VALUES(?,?,?,?)',(pending['qq'],owner,time.time(),'administrator_mention'))
            except sqlite3.IntegrityError:raise ValueError('此QQ或平台身份已登记，请先核对原对应关系') from None
            db.execute('DELETE FROM qq_lookup_codes WHERE qq=?',(pending['qq'],))
        return 'QQ '+pending['qq']+' 的平台身份已登记。管理员回后台重新查询即可选择已有绑定账号；原游戏绑定未改动。'

    def save(self, value, now=None):
        now = time.time() if now is None else now
        if set(value) != {'id','group_id','enabled','times','threshold','revision','members'}:
            raise ValueError('提醒配置字段无效')
        accounts = {a['id']:a for a in self.catalogue()}
        a = accounts.get(value['id'])
        if not a: raise ValueError('所选账号尚未成功绑定或已删除')
        if not self.policy.group(value['group_id']): raise ValueError('请从后台已记录的群里选择目标群')
        times = value['times']
        if (type(value['enabled']) is not bool or type(value['threshold']) is not int or
            not 1 <= value['threshold'] <= 168 or not isinstance(times,list) or not 1 <= len(times) <= 2 or
            any(not isinstance(t,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',t) for t in times) or len(set(times))!=len(times)):
            raise ValueError('每天设置1～2个不同时间，阈值须为1～168小时')
        members = value['members']
        if not isinstance(members,list) or len(members)>200: raise ValueError('最多配置200位好友')
        seen = set()
        for m in members:
            if (not isinstance(m,dict) or set(m)!={'uid','qq'} or
                not isinstance(m['uid'],str) or not re.fullmatch(r'\d{9,12}',m['uid']) or
                not isinstance(m['qq'],str) or not re.fullmatch(r'[1-9]\d{4,11}',m['qq']) or m['uid'] in seen):
                raise ValueError('好友UID和QQ号无效或UID重复')
            seen.add(m['uid'])
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT * FROM rules WHERE id=?',(a['id'],)).fetchone()
            if value['revision'] != (old['revision'] if old else -1): raise ValueError('设置已更新，请重新载入')
            retained = {r['uid']:dict(r) for r in db.execute('SELECT * FROM members WHERE rule_id=?',(a['id'],))}
            same_group = old and old['group_id']==value['group_id'] and old['uid']==a['uid']
            db.execute('''INSERT INTO rules(id,uid,group_id,enabled,times,threshold) VALUES(?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET uid=excluded.uid,group_id=excluded.group_id,
                enabled=excluded.enabled,times=excluded.times,threshold=excluded.threshold,
                revision=rules.revision+1,status='设置已保存，等待下一时间点' ''',
                (a['id'],a['uid'],value['group_id'],int(value['enabled']),json.dumps(sorted(times)),value['threshold']))
            db.execute('DELETE FROM members WHERE rule_id=?',(a['id'],))
            for m in members:
                previous = retained.get(m['uid'])
                keep = same_group and previous and previous['qq']==m['qq'] and (previous['openid'] or previous['expires']>now)
                code = previous['confirmation'] if keep else secrets.token_hex(6).upper()
                db.execute('INSERT INTO members VALUES(?,?,?,?,?,?)',(a['id'],m['uid'],m['qq'],
                    previous['openid'] if keep else '',code,previous['expires'] if keep else now+7*86400))
        return self.snapshot()

    def _mentioned_member(self,raw,bot_id):
        # The administrator carries a one-time capability from the private
        # console; the target member does not need to send any message.
        def get(obj,key,default=None):return obj.get(key,default) if isinstance(obj,dict) else getattr(obj,key,default)
        mentions=get(raw,'mentions') or get(get(raw,'raw_data',{}),'mentions') or []
        targets=set()
        for item in mentions:
            ident=str(get(item,'id') or get(item,'member_openid') or '')
            if get(item,'is_you',False) or ident in {str(bot_id),'qq_official'}:continue
            if re.fullmatch(r'[A-Za-z0-9_-]{16,128}',ident):targets.add(ident)
        if not targets:
            content=str(get(raw,'content',''))
            for ident in re.findall(r'<qqbot-at-user\s+id="([A-Za-z0-9_-]{16,128})"\s*/>|<@!?([A-Za-z0-9_-]{16,128})>',content):
                target=ident[0] or ident[1]
                if target!=str(bot_id):targets.add(target)
        if len(targets)!=1:raise ValueError('请在同一条指令里真正 @ 一位目标成员；不能手打数字QQ号，也不能一次关联多人。')
        return next(iter(targets))

    def link_mentioned_member(self,group,code,raw,bot_id):
        return self.confirm(group,code,self._mentioned_member(raw,bot_id))

    def confirm(self, group, code, sender, now=None):
        now = time.time() if now is None else now
        if not self.policy.allows(group): raise ValueError('此群未开启')
        if not re.fullmatch(r'[A-Za-z0-9_-]{16,128}',sender): raise ValueError('缺少有效QQ群成员身份')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('''SELECT m.* FROM members m JOIN rules r ON r.id=m.rule_id
                WHERE r.group_id=? AND m.confirmation=? AND m.openid='' AND m.expires>?''',
                (group,code.upper(),now)).fetchone()
            if not row: raise ValueError('确认指令无效、已使用、已过期或不属于此群')
            db.execute('UPDATE members SET openid=?,confirmation=? WHERE rule_id=? AND uid=?',
                (sender,'',row['rule_id'],row['uid']))
        return '管理员关联成功：好友 UID '+row['uid']+'。仅管理员开启该账号的定时提醒后生效。'

    def current(self, ident, revision=None, require_enabled=True):
        with self.db() as db:
            row = db.execute('SELECT * FROM rules WHERE id=?',(ident,)).fetchone()
            if not row: return None
            r = dict(row)
            r['members'] = [dict(m) for m in db.execute('SELECT * FROM members WHERE rule_id=? AND openid!=\'\'',(ident,))]
        if revision is not None and r['revision']!=revision: return None
        if require_enabled and (not r['enabled'] or not self.policy.allows(r['group_id'])): return None
        a = next((a for a in self.catalogue() if a['id']==ident and a['uid']==r['uid']),None)
        return dict(r, account=a) if a else None

    def preview(self, ident, fetch):
        rule = self.current(ident,require_enabled=False)
        if not rule: raise ValueError('请先保存有效账号的提醒配置')
        if not rule['members']: return dict(matches=[],message='没有已确认的UID／QQ关联，不查询游戏，不发送消息。')
        report = fetch(rule['account'])
        matches = select_overdue(report,rule['members'],rule['threshold'])
        return dict(matches=[{k:v for k,v in m.items() if k!='openid'} for m in matches],
                    capture_time=report['capture_time'],message='仅预览，未发送群消息。')

    def tick(self, fetch, send, now=None):
        now = time.time() if now is None else now
        local = datetime.fromtimestamp(now,TZ); day=local.strftime('%Y-%m-%d')
        with self.db() as db:
            rows = [dict(r) for r in db.execute('SELECT * FROM rules WHERE enabled=1')]
            db.execute('DELETE FROM runs WHERE at<?',(now-30*86400,))
        count=0
        for row in rows:
            for clock in json.loads(row['times']):
                stamp = datetime.fromisoformat(day+'T'+clock).replace(tzinfo=TZ).timestamp()
                if not 0<=now-stamp<600: continue # no historical catch-up storm
                rule = self.current(row['id'],row['revision'])
                if not rule or not rule['members']: continue
                slot = day+' '+clock
                with self.db() as db:
                    claimed=db.execute('INSERT OR IGNORE INTO runs VALUES(?,?,?,?)',
                        (row['id'],slot,now,'处理中')).rowcount
                if not claimed: continue
                sent=False
                try:
                    report=fetch(rule['account']);matches=select_overdue(report,rule['members'],rule['threshold'])
                    current=self.current(row['id'],row['revision'])
                    if not current: status='配置已变更或关闭，已取消推送'
                    elif matches:
                        send(current,matches);sent=True;count+=1;status=f'已推送：{len(matches)}位符合条件的好友'
                    else: status='检查完成，没有已关联好友超过阈值；未推送'
                except Exception as error:
                    status='检查或推送失败：'+(str(error)[:200] if isinstance(error,(ValueError,RuntimeError)) else type(error).__name__)
                with self.db() as db:
                    db.execute('UPDATE runs SET status=? WHERE rule_id=? AND slot=?',(status,row['id'],slot))
                    db.execute('UPDATE rules SET status=?,last_checked=?,last_sent=CASE WHEN ? THEN ? ELSE last_sent END WHERE id=? AND revision=?',
                        (status,now,int(sent),now,row['id'],row['revision']))
        return count


def select_overdue(report, members, threshold):
    captured=datetime.fromisoformat(report['capture_time']).timestamp()
    links={m['uid']:m for m in members if m.get('openid')}
    result=[]
    for row in report['friends']: # only confirmed friend relationships, status 3
        m=links.get(row[1])
        if not m or row[7]=='未提供': continue
        try: stamp=datetime.strptime(row[7],'%Y-%m-%d %H:%M:%S').replace(tzinfo=TZ).timestamp()
        except (ValueError,TypeError): continue
        if captured-stamp>threshold*3600:
            result.append(dict(uid=row[1],qq=m['qq'],openid=m['openid'],last_login=row[7],ago=row[8]))
    return result
