"""Opt-in, seven-day group-only message collection and deterministic statistics."""
import hashlib
import json
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime,timedelta,timezone
from pathlib import Path

TZ=timezone(timedelta(hours=8))


def group_display_name(raw, fallback=''):
    """Read the original group card before SDK attributes that omit this field."""
    payload=getattr(raw,'raw_data',None)
    data=payload.get('author',{}) if isinstance(payload,dict) else {}
    if not isinstance(data,dict):data={}
    author=getattr(raw,'author',None)
    for candidate in (data.get('member_nickname'),getattr(author,'member_nickname',None),
                      data.get('username'),getattr(author,'username',None),fallback):
        if isinstance(candidate,str) and candidate.strip():return candidate.strip()
    return ''


def clean_text(text):
    text=str(text or '')[:6000]
    text=re.sub(r'(?i)\bsk-[A-Za-z0-9_-]{12,}', '[密钥已隐藏]',text)
    text=re.sub(r'(?i)(password|密码|口令)\s*[:：=]\s*\S+',r'\1：[已隐藏]',text)
    text=re.sub(r'https?://\S+/(?:connect|friends)#[A-Za-z0-9]+','[个人链接已隐藏]',text)
    text=re.sub(r'<qqbot-at-user\s+id="[^"]+"\s*/>|<@!?[^>]+>','@成员',text)
    if re.search(r'确认绑定|^/?(?:好友导出|关联QQ|关联提醒)\s+',text):return '[账号验证指令已隐藏]'
    return text.strip()


class DailyReports:
    def __init__(self,root,policy):
        self.root=Path(root);self.policy=policy
        self.path=self.root/'data/astrbot/admin/group-daily.sqlite';self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.executescript('''PRAGMA journal_mode=WAL;
              CREATE TABLE IF NOT EXISTS settings(group_id TEXT PRIMARY KEY,enabled INTEGER NOT NULL DEFAULT 0,
                subscribed INTEGER NOT NULL DEFAULT 0,send_at TEXT NOT NULL DEFAULT '19:00',started REAL NOT NULL,
                revision INTEGER NOT NULL DEFAULT 0,status TEXT NOT NULL DEFAULT '',last_sent REAL);
              CREATE TABLE IF NOT EXISTS messages(group_id TEXT NOT NULL,event_id TEXT NOT NULL,at REAL NOT NULL,
                sender TEXT NOT NULL,name TEXT NOT NULL,body TEXT NOT NULL,at_bot INTEGER NOT NULL,
                PRIMARY KEY(group_id,event_id));
              CREATE INDEX IF NOT EXISTS daily_time ON messages(group_id,at);
              CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,group_id TEXT NOT NULL,
                days INTEGER NOT NULL,created REAL NOT NULL,status TEXT NOT NULL DEFAULT 'queued',
                slot TEXT UNIQUE,reply_id TEXT NOT NULL DEFAULT '',error TEXT NOT NULL DEFAULT '');''')

    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=5);db.row_factory=sqlite3.Row
        try:
            with db:yield db
        finally:db.close()

    def allowed(self,group):
        value=self.policy.group(group)
        return bool(value and value['enabled'] and value['features'].get('daily',True))

    def settings(self,group):
        with self.db() as db:
            row=db.execute('SELECT * FROM settings WHERE group_id=?',(group,)).fetchone()
            now=time.time();counts=db.execute('SELECT COUNT(*) AS total,SUM(CASE WHEN at_bot=0 THEN 1 ELSE 0 END) AS ordinary FROM messages WHERE group_id=? AND at>=?',(group,now-86400)).fetchone()
        value=dict(row) if row else dict(group_id=group,enabled=0,subscribed=0,send_at='19:00',started=None,revision=-1,status='',last_sent=None)
        value.update(enabled=bool(value['enabled']),subscribed=bool(value['subscribed']),messages_24h=counts['total'],ordinary_24h=counts['ordinary'] or 0)
        return value

    def configure(self,group,value):
        if not self.policy.group(group):raise ValueError('未知群')
        if set(value)!={'enabled','subscribed','send_at','revision'} or any(type(value[k]) is not bool for k in ('enabled','subscribed')) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',str(value['send_at'])):raise ValueError('日报配置无效')
        if value['subscribed'] and not value['enabled']:raise ValueError('请先开启日报采集')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');row=db.execute('SELECT revision FROM settings WHERE group_id=?',(group,)).fetchone()
            if value['revision']!=(row['revision'] if row else -1):raise ValueError('日报设置已更新，请刷新')
            db.execute('''INSERT INTO settings(group_id,enabled,subscribed,send_at,started) VALUES(?,?,?,?,?)
              ON CONFLICT(group_id) DO UPDATE SET enabled=excluded.enabled,subscribed=excluded.subscribed,
              send_at=excluded.send_at,revision=settings.revision+1''',(group,int(value['enabled']),int(value['subscribed']),value['send_at'],time.time()))
        return self.settings(group)

    def ingest(self,group,event_id,sender,name,body,at_bot,at=None):
        if not group or not event_id or not sender or not self.allowed(group) or not self.settings(group)['enabled']:return False
        now=time.time();at=now if at is None else at
        if not now-7*86400<=at<=now+120:return False
        sender=hashlib.sha256((group+'\0'+sender).encode()).hexdigest()[:20]
        with self.db() as db:
            changed=db.execute('INSERT OR IGNORE INTO messages VALUES(?,?,?,?,?,?,?)',(group,event_id[:256],at,sender,clean_text(name)[:60] or '群友'+sender[:4],clean_text(body),int(at_bot))).rowcount
        return bool(changed)

    def snapshot(self,group,days=1,now=None):
        if not 1<=days<=7:raise ValueError('支持最近1～7天')
        now=time.time() if now is None else now;settings=self.settings(group)
        with self.db() as db:
            rows=[dict(r) for r in db.execute('SELECT * FROM messages WHERE group_id=? AND at>=? AND at<=? ORDER BY at,rowid LIMIT 100000',(group,now-days*86400,now))]
            origin_rows=rows if days==2 else [dict(r) for r in db.execute('SELECT * FROM messages WHERE group_id=? AND at>=? AND at<=? ORDER BY at,rowid LIMIT 100000',(group,now-2*86400,now))]
        hours=[0]*24;people={}
        for row in rows:
            hours[datetime.fromtimestamp(row['at'],TZ).hour]+=1
            p=people.setdefault(row['sender'],{'name':row['name'],'count':0});p['name']=row['name'];p['count']+=1
        return dict(group_id=group,label=self.policy.group(group)['label'],days=days,at=now,started=settings['started'],rows=rows,origin_rows=origin_rows,
            total=len(rows),participants=len(people),average=round(sum(len(r['body']) for r in rows)/len(rows),1) if rows else 0,
            hours=hours,peak=f'{hours.index(max(hours)):02d}:00' if rows else '暂无',
            people=sorted(people.values(),key=lambda p:p['count'],reverse=True)[:8],ordinary=sum(not r['at_bot'] for r in rows))

    def queue(self,group,days=1,reply_id='',slot=None):
        if not self.allowed(group) or not self.settings(group)['enabled']:raise ValueError('此群尚未开启日报采集，请管理员到后台开启')
        if not 1<=days<=7:raise ValueError('支持最近1～7天')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if slot:
                if db.execute('SELECT 1 FROM jobs WHERE slot=?',(slot,)).fetchone():return False
            elif db.execute("SELECT 1 FROM jobs WHERE group_id=? AND status IN ('queued','running')",(group,)).fetchone():raise ValueError('本群已有日报任务，请稍候')
            db.execute('INSERT INTO jobs(group_id,days,created,reply_id,slot) VALUES(?,?,?,?,?)',(group,days,time.time(),reply_id[:256],slot))
        return True

    def claim(self):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');row=db.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
            if row:db.execute("UPDATE jobs SET status='running' WHERE id=?",(row['id'],))
        return dict(row) if row else None

    def schedule(self,now=None):
        now=time.time() if now is None else now;local=datetime.fromtimestamp(now,TZ)
        with self.db() as db:
            db.execute('DELETE FROM messages WHERE at<?',(now-7*86400,));db.execute('DELETE FROM jobs WHERE created<?',(now-30*86400,))
            rows=list(db.execute('SELECT * FROM settings WHERE enabled=1 AND subscribed=1'))
        for r in rows:
            h,m=map(int,r['send_at'].split(':'));due=local.replace(hour=h,minute=m,second=0,microsecond=0).timestamp()
            if 0<=now-due<900 and self.allowed(r['group_id']):self.queue(r['group_id'],slot=r['group_id']+':'+local.strftime('%Y-%m-%d')+':'+r['send_at'])

    def finish(self,job,status):
        with self.db() as db:
            db.execute('UPDATE jobs SET status=?,error=? WHERE id=?',('sent' if status=='已发送' else 'error',status,job['id']))
            db.execute('UPDATE settings SET status=?,last_sent=CASE WHEN ? THEN ? ELSE last_sent END WHERE group_id=?',(status,int(status=='已发送'),time.time(),job['group_id']))
