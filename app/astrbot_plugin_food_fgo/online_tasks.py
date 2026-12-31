"""Opt-in, owner-scoped periodic game sign-in."""
import asyncio
from contextlib import closing, contextmanager
from datetime import datetime
import json
import re
import os
import sqlite3
import time
from zoneinfo import ZoneInfo
from .account_book import AccountBook
from .profile_command import split_profile_command

TZ = ZoneInfo('Asia/Shanghai')
COMMAND = r'^/?(?:(?:开启|关闭|取消|查看)预约上线|预约上线|上线预约列表).*?$'
HOURS = dict(zip('一二三四五六七八九', range(1,10)))
HOURS['两'] = 2
HELP = '预约上线 3天 08:00-18:00 2小时 国服1（北京时间，1～7天，最短30分钟）\n旧用法：预约上线 1小时 [国服1/日服1]，也可发「预约上线一小时」。每隔指定时间登录一次，持续3天，首次在一个间隔后。\n查看：预约上线列表\n取消：取消预约上线 [账号]'


def interval(text):
    m = re.fullmatch(r'预约上线\s*(?:每隔|每)?\s*([1-9][0-9]?|[一二两三四五六七八九])\s*(?:个)?小时(?:\s*一次)?', text)
    if not m:
        raise ValueError(HELP)
    n = m[1]
    hours = int(n) if n.isdigit() else HOURS[n]
    if hours > 72:
        raise ValueError('间隔请填写1～72个整小时。')
    return hours


def stamp(t):
    return datetime.fromtimestamp(t, TZ).strftime('%m-%d %H:%M')


def daily(text, now):
    m = re.fullmatch(r'预约上线\s*([1-7])天\s*(\d{1,2}):(\d\d)\s*[-~～至—]\s*(\d{1,2}):(\d\d)\s*(?:每隔|每)?\s*(\d{1,4})(小时|分钟)(?:一次)?', text.replace('：', ':'))
    if not m:
        raise ValueError(HELP)
    days,h,mn,h2,mn2,n = map(int, m.groups()[:-1])
    start, end = h*60+mn, h2*60+mn2
    step = n*(3600 if m[7]=='小时' else 60)
    if max(h,h2)>23 or max(mn,mn2)>59 or start>=end:
        raise ValueError('请填写同一天内从早到晚的时间段，例如 08:00-18:00。')
    if not 1800<=step<=86400:
        raise ValueError('间隔请填写30～1440分钟或1～24小时。')
    midnight=int(datetime.fromtimestamp(now,TZ).replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
    first=midnight+start*60
    span=(end-start)*60
    if first+span//step*step<now:
        first+=86400
    slots=[first+d*86400+t for d in range(days) for t in range(0,span+1,step) if first+d*86400+t>=now]
    return step,slots,first,span,days


def period(step):
    return f'每{step//3600}小时' if step%3600==0 else f'每{step//60}分钟'


def window(r):
    if not r['day_start']:
        return ''
    start=r['day_start']
    return f"每天 {stamp(start)[-5:]}–{stamp(start+r['span'])[-5:]} · "


def timely(job,now):
    slot=job['slot']
    if job.get('day_start'):
        end=slot-(slot-job['day_start'])%86400+job['span']
        return slot<=now<=min(slot+600,end+59)
    return slot<=now<=slot+600


class Online:
    def __init__(self, root):
        self.root = root
        self.folder = root / 'data/astrbot/admin'
        self.folder.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS switches(id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL);
            INSERT OR IGNORE INTO switches VALUES(1,0);
            CREATE TABLE IF NOT EXISTS plans(
                id INTEGER PRIMARY KEY, owner TEXT, grp TEXT, profile TEXT, label TEXT,
                uid TEXT, server TEXT, step INTEGER, due INTEGER, until_ts INTEGER,
                state TEXT, last TEXT DEFAULT '', successes INTEGER DEFAULT 0);
            CREATE UNIQUE INDEX IF NOT EXISTS active ON plans(owner,profile) WHERE state='active';
            CREATE TABLE IF NOT EXISTS seen(grp TEXT, msg TEXT, created INTEGER, PRIMARY KEY(grp,msg));
            """)

            columns={r[1] for r in db.execute('PRAGMA table_info(plans)')}
            for name in ('day_start','span','total','alert'):
                if name not in columns:
                    db.execute(f'ALTER TABLE plans ADD COLUMN {name} INTEGER DEFAULT 0')

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.folder/'online.sqlite',timeout=3)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('BEGIN IMMEDIATE')
            yield db

    def admin(self, owner):
        try:
            allowed = json.loads((self.folder/'data-update-admins.json').read_text(encoding='utf8'))['admins']
            with closing(sqlite3.connect((self.folder/'friend-reminders.sqlite').as_uri()+'?mode=ro',uri=True)) as db:
                return bool(owner and owner in allowed and db.execute(
                    'SELECT 1 FROM qq_identities WHERE qq=? AND owner=?', (os.environ.get('ONLINE_ADMIN_QQ',''),owner)).fetchone())
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            return False

    @staticmethod
    def enabled(db):
        return bool(db.execute('SELECT enabled FROM switches WHERE id=1').fetchone()[0])

    def binding(self, plugin, owner, selector):
        profile = AccountBook(self.root/'data/astrbot').resolve(owner,selector)
        record = plugin.account_store.load(profile['key']) or {}
        if not AccountBook.verified(record):
            raise ValueError('请先成功验证游戏账号。')
        return profile, str(record['game_session']['friend_uid']), record.get('server')

    def command(self, plugin, owner, group, msg, text, now=None):
        now = int(time.time() if now is None else now)
        if not owner or not group or not msg:
            raise ValueError('未识别到群消息身份。')
        with self.db() as db:
            db.execute('DELETE FROM seen WHERE created<?',(now-7*86400,))
            if not db.execute('INSERT OR IGNORE INTO seen VALUES(?,?,?)',(group,msg,now)).rowcount:
                return
            if text in ('开启预约上线','关闭预约上线','预约上线开启','预约上线关闭','预约上线 开启','预约上线 关闭'):
                if not self.admin(owner):
                    return '只有机器人所有者可以操作预约上线总开关。'
                on = '开启' in text
                db.execute('UPDATE switches SET enabled=? WHERE id=1',(int(on),))
                if not on:
                    n = db.execute("UPDATE plans SET state='cancelled' WHERE state='active'").rowcount
                    return f'预约上线已全局关闭，已停止 {n} 个计划的后续执行。'
                return '预约上线已开启。\n'+HELP
            if not self.enabled(db):
                return '预约上线已关闭。'
            if text in ('预约上线列表','预约上线 列表','查看预约上线','上线预约列表'):
                rows = db.execute("""SELECT * FROM plans WHERE owner=?
                    ORDER BY (state='active') DESC,id DESC LIMIT 10""",(owner,))
                lines=[]
                for r in rows:
                    state={'cancelled':'已取消','done':'已结束','paused':'已停止'}.get(r['state'])
                    if not state:
                        state='下次 '+stamp(r['due']) if r['due']<=r['until_ts'] else '最后一次处理中'
                    lines.append(f"{r['label']} · {window(r)}{period(r['step'])} · {state}\n截止 {stamp(r['until_ts'])} · 成功{r['successes']}次 · {r['last'] or '待首次上线'}{' · 群通知未确认' if r['alert']==-1 else ''}")
                return '最近的上线预约（北京时间）\n'+'\n\n'.join(lines) if lines else '暂无上线预约。'
            text, selector = split_profile_command(text)
            if text in ('取消预约上线','预约上线 取消'):
                if not selector:
                    n=db.execute("UPDATE plans SET state='cancelled' WHERE owner=? AND state='active'",(owner,)).rowcount
                else:
                    n=db.execute("UPDATE plans SET state='cancelled' WHERE owner=? AND label=? AND state='active'",(owner,selector)).rowcount
                return f'已取消 {n} 个上线预约。'
            first=span=0
            if '天' in text:
                step,slots,first,span,days=daily(text,now)
                due,end,total=slots[0],slots[-1],len(slots)
                detail=f'连续{days}天 · {window(dict(day_start=first,span=span))}'
            else:
                step=interval(text)*3600
                due,end,total=now+step,now+72*3600,259200//step
                detail=''
            p, uid, server=self.binding(plugin,owner,selector)
            if server not in ('ios','android','jp'):
                raise ValueError('区服未确认，请检查绑定。')
            if not db.execute("""INSERT OR IGNORE INTO plans(owner,grp,profile,label,uid,server,step,due,until_ts,state,day_start,span,total)
                VALUES(?,?,?,?,?,?,?,?,?,'active',?,?,?)""",(owner,group,p['key'],p['label'],uid,server,step,due,end,first,span,total)).rowcount:
                return '这个账号已有上线预约，请先取消原预约。'
            return (f"已预约上线｜{p['label']} · {detail}{period(step)}一次 · 共{total}次\n"
                    f"首次 {stamp(due)}　截止 {stamp(end)}（北京时间）\n\n"
                    f"❗️ 只登录，不兑换。可能影响正在游戏的设备。\n查看：预约上线列表\n取消：取消预约上线 {p['label']}")

    def claim(self, now):
        with self.db() as db:
            if not self.enabled(db):
                return
            db.execute("UPDATE plans SET state='done' WHERE state='active' AND until_ts+600<?",(now,))
            r=db.execute("SELECT * FROM plans WHERE state='active' AND due<=? AND due<=until_ts ORDER BY due LIMIT 1",(now,)).fetchone()
            if not r:
                return
            nxt = r['due'] + ((now-r['due'])//r['step']+1)*r['step']
            slot=nxt-r['step']
            if r['day_start']:
                anchor=r['day_start']
                base=anchor+((min(now,r['until_ts'])-anchor)//86400)*86400
                slot=base+min(now-base,r['span'])//r['step']*r['step']
                nxt=slot+r['step']
                if nxt>base+r['span']:
                    nxt=base+86400
            skip=not timely(dict(r,slot=slot),now) or slot>r['until_ts']
            db.execute("UPDATE plans SET due=?,last=?,state=? WHERE id=?",
                       (nxt,'已错过' if skip else '处理中', 'done' if skip and nxt>r['until_ts'] else 'active',r['id']))
            if not skip:
                return dict(r,slot=slot)

    def current(self, job):
        with self.db() as db:
            return self.enabled(db) and bool(db.execute("SELECT 1 FROM plans WHERE id=? AND state='active'",(job['id'],)).fetchone())

    def finish(self, job, ok, note, transient=False):
        state = ('done' if job['slot']+job['step']>job['until_ts'] else 'active') if ok or transient else 'paused'
        with self.db() as db:
            db.execute("UPDATE plans SET state=?,last=?,successes=successes+? WHERE id=? AND state='active'",
                       (state,stamp(job['slot'])+' '+note,int(ok),job['id']))

    async def notify_one(self,plugin):
        with self.db() as db:
            if not self.enabled(db):
                return
            r=db.execute("SELECT * FROM plans WHERE total>0 AND state IN ('done','paused') AND alert=0 ORDER BY id LIMIT 1").fetchone()
            if not r:
                return
            db.execute('UPDATE plans SET alert=-1 WHERE id=?',(r['id'],))
        if not plugin.policy.allows(r['grp'],'online_list'):
            return
        title='已结束' if r['state']=='done' else '已暂停'
        text=f"预约上线{title}｜{r['label']}\n计划 {r['total']} 次，确认成功 {r['successes']} 次。"
        if r['state']=='paused':
            text+='\n❗️ '+r['last']
        proc=await asyncio.create_subprocess_exec('node',str(self.root/'send-tree-task.mjs'),cwd=self.root,
            stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
        try:
            await asyncio.wait_for(proc.communicate(json.dumps(dict(kind='online',id=str(r['id']),text=text)).encode()),20)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        if proc.returncode==0:
            with self.db() as db:
                db.execute('UPDATE plans SET alert=1 WHERE id=?',(r['id'],))

    async def execute(self, plugin, job):
        ok=transient=False
        note='请检查账号登录状态后重新预约'
        try:
            def valid():
                if not self.current(job) or not plugin.policy.allows(job['grp'],'online_create') or not timely(job,time.time()):
                    return False
                p,uid,server=self.binding(plugin,job['owner'],job['label'])
                return (p['key'],uid,server)==(job['profile'],job['uid'],job['server'])
            if not timely(job,time.time()):
                transient=True
                note='已错过'
            elif not valid():
                note='绑定或权限变化，或已超时'
            else:
                response=await plugin._cn_api_request(job['profile'],refresh=True,check=True,online_guard=valid)
                ok=response.get('kind')=='ready' and str(response.get('friend_uid'))==job['uid'] and response.get('server')==job['server']
                if ok:
                    note='登录成功'
                elif response.get('error_type')=='verification' or response.get('kind')=='verification_required':
                    note='需要官方验证，请本人完成验证后重新预约'
                elif response.get('error_type')=='network' or any(w in str(response.get('message','')) for w in ('连接中断','网络连接错误','接口等待超时')):
                    transient=True
                    note='网络异常，本次未确认'
                elif response.get('kind')=='disabled' and not timely(job,time.time()):
                    transient=True
                    note='已错过'
        except (TimeoutError,ConnectionError):
            transient=True
            note='网络异常，本次未确认'
        except Exception:
            note='未确认登录结果，请检查后重新预约'
        self.finish(job,ok,note,transient)


async def online_loop(plugin,root,logger):
    store=Online(root)
    while True:
        try:
            job=store.claim(int(time.time()))
            if job:
                await store.execute(plugin,job)
            await store.notify_one(plugin)
            if job:
                continue
        except Exception:
            logger.warning('Scheduled sign-in unavailable; no user data logged.')
        await asyncio.sleep(10)
