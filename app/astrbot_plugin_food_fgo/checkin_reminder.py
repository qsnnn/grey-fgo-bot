"""Persistent per-group image reminders; shares the administrator policy DB."""
import json
import subprocess
import time
from datetime import datetime, timedelta, timezone

CHINA = timezone(timedelta(hours=8))

def month_bounds(now):
    current = datetime.fromtimestamp(now, CHINA)
    start = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    following = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    return current, start.timestamp(), following.timestamp()


def deliver_due(policy, root, send=None, now=None):
    now = time.time() if now is None else now
    production = send is None
    if send is None:
        def send(group):
            result = subprocess.run(['node', str(root/'send-checkin-reminder.mjs')],
                input=json.dumps({'group':group}), text=True, capture_output=True,
                timeout=50, cwd=root)
            if result.returncode:
                # Sender prints only a bounded, sanitized QQ status, never credentials.
                raise RuntimeError(result.stderr.strip()[:180] or '发送程序失败')
    sent = 0
    current, month_start, next_month = month_bounds(now)
    month = current.strftime('%Y-%m')
    # Persist the month transition before sending, so concurrent workers and
    # failed/ambiguous sends cannot repeat the first-of-month occurrence.
    with policy.db() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS checkin_calendar (group_id TEXT PRIMARY KEY, month TEXT NOT NULL)')
        rows = db.execute('SELECT r.* FROM checkin_reminders r JOIN groups g ON g.id=r.group_id WHERE r.enabled=1 AND g.enabled=1').fetchall()
        for row in rows:
            previous = db.execute('SELECT month FROM checkin_calendar WHERE group_id=?',(row['group_id'],)).fetchone()
            rollover = (previous is not None and previous[0] != month) or (previous is None and current.day == 1)
            due = row['next_at']
            if rollover and (row['last_sent'] or 0) < month_start:
                due = now
            elif due is not None:
                due = min(due, next_month)
            db.execute('UPDATE checkin_reminders SET next_at=? WHERE group_id=?',(due,row['group_id']))
            db.execute('INSERT INTO checkin_calendar VALUES (?,?) ON CONFLICT(group_id) DO UPDATE SET month=excluded.month',(row['group_id'],month))
    with policy.db() as db:
        groups = [r[0] for r in db.execute('''SELECT r.group_id FROM checkin_reminders r
            JOIN groups g ON g.id=r.group_id WHERE r.enabled=1 AND g.enabled=1
            AND r.next_at<=? ORDER BY r.next_at LIMIT 30''',(now,))]
    if groups and production:
        from .checkin_assets import ensure_current, month_key
        if ensure_current(root, now) is None:
            status = '暂停推送：尚未找到可确认的'+month_key(now)+'官方签到图；每小时自动重查，不发送旧图'
            with policy.db() as db:
                for group in groups:
                    db.execute('UPDATE checkin_reminders SET status=? WHERE group_id=? AND status!=?',(status,group,status))
            return 0
    for group in groups:
        with policy.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('''SELECT r.* FROM checkin_reminders r JOIN groups g ON g.id=r.group_id
                WHERE r.group_id=? AND r.enabled=1 AND g.enabled=1 AND r.next_at<=?''',(group,now)).fetchone()
            if not row: continue
            revision = row['revision']
            # Reserve the next interval before network I/O: parallel ticks/restarts
            # cannot send the same occurrence twice, including ambiguous timeouts.
            db.execute("UPDATE checkin_reminders SET next_at=?,status='正在发送' WHERE group_id=?",
                       (min(now+row['interval_days']*86400,next_month),group))
        if not policy.allows(group) or not policy.reminder(group)['enabled']: continue
        try:
            send(group)
        except Exception as error:
            status = str(error)[:180] if isinstance(error,RuntimeError) else type(error).__name__
            # Wait until the next scheduled interval; do not spam retry on an
            # ambiguous API response or burn the group's proactive quota.
            with policy.db() as db:
                db.execute('UPDATE checkin_reminders SET status=? WHERE group_id=? AND revision=?',
                    ('发送失败：'+status,group,revision))
        else:
            sent += 1
            with policy.db() as db:
                db.execute("UPDATE checkin_reminders SET last_sent=?,status='已发送' WHERE group_id=? AND revision=?",
                           (now,group,revision))
    return sent
