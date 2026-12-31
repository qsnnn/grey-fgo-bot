"""Persistent, QQ-owned, at-most-once bronze apple reservations (Beijing time)."""
from contextlib import contextmanager
from datetime import datetime,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import json,re,sqlite3,time,uuid

TZ=ZoneInfo('Asia/Shanghai')

def when_text(stamp,now=None):
    now=time.time() if now is None else now
    at=datetime.fromtimestamp(stamp,TZ);today=datetime.fromtimestamp(now,TZ).date()
    day=(at.date()-today).days
    prefix={0:'今天',1:'明天',2:'后天'}.get(day,at.strftime('%m-%d'))
    return prefix+at.strftime(' %H:%M')

def ap_resources(game,items,now=None):
    now=time.time() if now is None else now
    maximum=int(game['actMax']);recover=float(game['actRecoverAt'])
    missing=max(0,__import__('math').ceil((recover-now)/300))
    ap=max(0,maximum-missing)+max(0,int(game.get('carryOverActPoint',0)))
    inventory={int(i['itemId']):int(i['num']) for i in items}
    return dict(ap=ap,ap_max=maximum,full_at=max(now,recover),next40_at=max(now,recover-(maximum-40)*300) if maximum>=40 else None,
                saplings=inventory.get(103,0),apples=inventory.get(104),at=now)

def exchange_reply(result,label='',now=None):
    r=result.get('resources')
    if not r:return result.get('message') or '本次兑换未能确认，请先核对游戏库存。'
    now=time.time() if now is None else now
    count=int(result.get('exchanged',0));ap=int(r['ap']);maximum=int(r['ap_max'])
    if result.get('confirmed') or count>0:
        held='（现有 '+str(r['apples'])+'）' if r.get('apples') is not None else ''
        lines=[f'🍎 青铜果实 +{count}'+held,f'🌱 树苗剩 {r["saplings"]}']
    else:
        reason='AP 不足40' if ap<40 else '树苗不足'
        lines=[f'⏳ 本次未兑换：{reason}',f'🌱 树苗剩 {r["saplings"]}']
    full='已满' if ap>=maximum else when_text(r['full_at'],now)
    approx='约 ' if r.get('estimated') else ''
    lines.append(f'⚡ AP {approx}{ap}/{maximum}｜回满 {full}')
    if count==0:
        lines.append('🍎 当前最多可换 '+str(min(ap//40,int(r['saplings'])))+' 个')
        if ap<40 and r.get('next40_at'):lines.append('⏱ 回到40 '+when_text(r['next40_at'],now))
    if label:lines.append('账号：'+label)
    return '\n'.join(lines)

def parse_times(text,now=None):
    now=time.time() if now is None else now;local=datetime.fromtimestamp(now,TZ)
    text=text.strip().replace('：',':').replace('，',' ').replace(',',' ')
    repeat=re.fullmatch(r'([1-7])天\s+(.+)',text)
    daily=re.fullmatch(r'每天\s+(.+?)(?:\s+([1-7])天)?',text)
    if repeat:
        daily=True;clocks=repeat[2].split();days=int(repeat[1])
    elif daily:
        clocks=daily[1].split();days=int(daily[2] or 7)
    if daily:
        if not 1<=len(clocks)<=3:raise ValueError('每天可设置1～3个不同时间，例如：预约 7天 08:00 18:00 国服1')
        if any(not re.fullmatch(r'(?:[01]?\d|2[0-3]):[0-5]\d',clock) for clock in clocks):raise ValueError('时间需为00:00～23:59。')
        if len({tuple(map(int,c.split(':'))) for c in clocks})!=len(clocks):raise ValueError('每天的预约时间不能重复。')
        dates=[local.date()+timedelta(days=i) for i in range(days)]
    else:
        match=re.fullmatch(r'(?:(今天|明天|后天|\d{4}-\d{2}-\d{2}|\d{2}-\d{2})\s*)?(\d{1,2}:\d{2})',text)
        if not match:raise ValueError('例如：预约 18:00 国服1、预约 明天 18:00 国服1、预约 12-03 18:00 国服1，或 预约 7天 8:00 国服1（最多7天）。')
        day,clock=match.groups();clocks=[clock]
        if day in {'今天','明天','后天',None}:date=local.date()+timedelta(days={None:0,'今天':0,'明天':1,'后天':2}[day])
        else:
            try:
                date=datetime.strptime(day,'%Y-%m-%d' if len(day)==10 else '%m-%d').date()
                if len(day)==5:
                    date=date.replace(year=local.year)
                    if local.month==12 and date.month==1:date=date.replace(year=local.year+1)
            except ValueError:raise ValueError('日期无效，请检查月、日。') from None
        dates=[date]
    output=[]
    for date in dates:
        for clock in clocks:
            if not re.fullmatch(r'(?:[01]?\d|2[0-3]):[0-5]\d',clock):raise ValueError('时间需为00:00～23:59。')
            hour,minute=map(int,clock.split(':'));at=datetime(date.year,date.month,date.day,hour,minute,tzinfo=TZ).timestamp()
            if not daily and match[1] is None and at<=now:at+=86400
            if daily:
                first=datetime(local.year,local.month,local.day,hour,minute,tzinfo=TZ).timestamp()
                if first<=now:at+=86400
            if at<=now:raise ValueError('这个时间已经过去，请改用明天或其他日期。')
            if at>now+7*86400:raise ValueError('最多只能预约未来7天内的任务。')
            output.append(at)
    if not output:raise ValueError('所选时间已全部过去，请从明天开始预约。')
    return sorted(output)

class TreeTasks:
    def __init__(self,root):
        self.path=Path(root)/'data/astrbot/admin/tree-tasks.sqlite';self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS tasks(
             id TEXT PRIMARY KEY,owner TEXT NOT NULL,group_id TEXT NOT NULL,account_key TEXT NOT NULL,label TEXT NOT NULL,
             due REAL NOT NULL,day TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending',created REAL NOT NULL,finished REAL,result TEXT NOT NULL DEFAULT '',notify TEXT NOT NULL DEFAULT '');
             CREATE INDEX IF NOT EXISTS tree_due ON tasks(status,due);
             CREATE INDEX IF NOT EXISTS tree_owner ON tasks(owner,day);
             CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY,ids TEXT NOT NULL,created REAL NOT NULL);''')
            db.execute('BEGIN IMMEDIATE')
            if 'number' not in {r['name'] for r in db.execute('PRAGMA table_info(tasks)')}:
                db.execute('ALTER TABLE tasks ADD COLUMN number INTEGER')
            db.execute('CREATE TABLE IF NOT EXISTS counters(owner TEXT PRIMARY KEY,last_number INTEGER NOT NULL)')
            for row in db.execute('SELECT id,owner FROM tasks WHERE number IS NULL ORDER BY created,due,id').fetchall():
                maximum=db.execute('SELECT COALESCE(MAX(number),0) FROM tasks WHERE owner=?',(row['owner'],)).fetchone()[0]
                counter=db.execute('SELECT last_number FROM counters WHERE owner=?',(row['owner'],)).fetchone()
                number=max(maximum,counter[0] if counter else 0)+1
                db.execute('UPDATE tasks SET number=? WHERE id=?',(number,row['id']))
                db.execute('INSERT OR REPLACE INTO counters VALUES(?,?)',(row['owner'],number))
            db.execute('CREATE UNIQUE INDEX IF NOT EXISTS tree_number ON tasks(owner,number)')
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=10);db.row_factory=sqlite3.Row
        try:
            with db:yield db
        finally:db.close()
    def reserve(self,owner,group,key,label,times,request='',now=None):
        now=time.time() if now is None else now
        if not times or len(times)>21 or len(set(times))!=len(times) or any(t<=now or t>now+7*86400 for t in times):raise ValueError('任务时间需在未来7天内，不能重复。')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT ids FROM requests WHERE id=?',(group+':'+request,)).fetchone() if request else None
            if old:return json.loads(old['ids'])
            days={datetime.fromtimestamp(t,TZ).strftime('%Y-%m-%d') for t in times}
            for day in days:
                count=db.execute("SELECT count(*) FROM tasks WHERE owner=? AND day=? AND status!='cancelled'",(owner,day)).fetchone()[0]
                added=sum(datetime.fromtimestamp(t,TZ).strftime('%Y-%m-%d')==day for t in times)
                if count+added>3:raise ValueError(f'{day} 已预约{count}个；每个QQ每天最多3个任务（所有绑定账号、所有群合计）。本次未添加任务。')
            ids=[]
            counter=db.execute('SELECT last_number FROM counters WHERE owner=?',(owner,)).fetchone()
            maximum=db.execute('SELECT COALESCE(MAX(number),0) FROM tasks WHERE owner=?',(owner,)).fetchone()[0]
            number=max(maximum,counter[0] if counter else 0)
            for at in times:
                if db.execute("SELECT 1 FROM tasks WHERE owner=? AND account_key=? AND due=? AND status!='cancelled'",(owner,key,at)).fetchone():raise ValueError('该账号在同一时间已有任务，本次未重复添加。')
                ident=uuid.uuid4().hex[:12];ids.append(ident)
                number+=1
                db.execute('INSERT INTO tasks(id,owner,group_id,account_key,label,due,day,created,number) VALUES(?,?,?,?,?,?,?,?,?)',(ident,owner,group,key,label,at,datetime.fromtimestamp(at,TZ).strftime('%Y-%m-%d'),now,number))
            db.execute('INSERT OR REPLACE INTO counters VALUES(?,?)',(owner,number))
            if request:db.execute('INSERT INTO requests VALUES(?,?,?)',(group+':'+request,json.dumps(ids),now))
            return ids
    def listing(self,owner,now=None):
        now=time.time() if now is None else now
        with self.db() as db:return [dict(r) for r in db.execute('SELECT * FROM tasks WHERE owner=? AND (due>=? OR status IN (\'pending\',\'running\')) ORDER BY due',(owner,now-7*86400))]
    def cancel(self,owner,ident=None):
        with self.db() as db:
            if ident and not db.execute('SELECT 1 FROM tasks WHERE id=? AND owner=?',(ident,owner)).fetchone():raise ValueError('未找到你的任务，请发送“预约列表”查看编号。')
            if ident and db.execute("SELECT 1 FROM tasks WHERE id=? AND owner=? AND status='running'",(ident,owner)).fetchone():raise ValueError('该任务已开始执行，不能撤销已发出的兑换请求。')
            return db.execute("UPDATE tasks SET status='cancelled',finished=? WHERE owner=? AND status='pending'"+(' AND id=?' if ident else ''),(time.time(),owner,*([ident] if ident else []))).rowcount
    def cancel_numbers(self,owner,numbers):
        numbers=sorted(set(numbers))
        if not numbers or len(numbers)>100:raise ValueError('请填写预约编号，例如：取消预约1,2,3。')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            rows={r['number']:r for r in db.execute('SELECT * FROM tasks WHERE owner=?',(owner,))}
            missing=[str(n) for n in numbers if n not in rows]
            if missing:raise ValueError('未找到你的预约'+','.join(missing)+'，本次未取消。请发送“预约列表”核对编号。')
            if any(rows[n]['status']=='running' for n in numbers):raise ValueError('所选预约中有正在执行的任务，本次未取消；已发出的兑换请求无法撤销。')
            return sum(db.execute("UPDATE tasks SET status='cancelled',finished=? WHERE owner=? AND number=? AND status='pending'",(time.time(),owner,n)).rowcount for n in numbers)
    def claim(self,now=None):
        now=time.time() if now is None else now
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("DELETE FROM requests WHERE created<?",(now-14*86400,))
            db.execute("DELETE FROM tasks WHERE due<? AND status!='running'",(now-7*86400,))
            row=db.execute("SELECT * FROM tasks WHERE status='pending' AND due<=? ORDER BY due LIMIT 1",(now,)).fetchone()
            if row:db.execute("UPDATE tasks SET status='running' WHERE id=?",(row['id'],))
            return dict(row) if row else None
    def finish(self,ident,status,result):
        with self.db() as db:db.execute("UPDATE tasks SET status=?,result=?,finished=? WHERE id=? AND status='running'",(status,result[:2000],time.time(),ident))
    def interrupted(self):
        with self.db() as db:db.execute("UPDATE tasks SET status='error',result='服务中断，结果未确认；请核对库存，本任务不会自动重兑。',finished=? WHERE status='running'",(time.time(),))
    def notice(self,ident,value):
        with self.db() as db:db.execute('UPDATE tasks SET notify=? WHERE id=?',(value[:200],ident))

def task_list(rows,now=None):
    if not rows:return '📅 你还没有预约。\n例如：预约 7天 8:00 国服1\n每天最多3个，最多预约未来7天。'
    states={'pending':'待执行','running':'执行中','done':'已完成','error':'未完成','missed':'已错过','cancelled':'已取消'}
    lines=['📅 我的预约列表（北京时间）','全部待执行任务及近7天执行记录｜每QQ每天最多3个']
    for r in rows:
        lines.append(f'预约{r["number"]}｜{when_text(r["due"],now)}｜{r["label"]}｜{states.get(r["status"],r["status"])}'+('｜通知失败' if r.get('notify')=='failed' else ''))
        if r.get('result'):lines.append('结果：'+r['result'].replace('\n','；'))
    return '\n'.join(lines+['取消指定预约：取消预约1,2,3','取消全部待执行：取消预约全部'])
