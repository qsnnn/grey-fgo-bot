from test_checkin_reminder import ReminderTests, ROOT
from unittest.mock import Mock
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from astrbot_plugin_food_fgo.checkin_reminder import deliver_due

def ts(v): return datetime.fromisoformat(v+'+08:00').timestamp()
class CalendarTests(ReminderTests):
    def test_month_boundary(self):
        self.configure('a');nov=ts('2026-11-30T12:00:00');dec=ts('2026-12-01T00:00:00');send=Mock()
        with self.policy.db() as db: db.execute("UPDATE checkin_reminders SET next_at=? WHERE group_id='a'",(nov,))
        self.assertEqual(deliver_due(self.policy,ROOT,send,now=nov),1)
        self.assertEqual(self.policy.reminder('a')['next_at'],dec)
        self.assertEqual(deliver_due(self.policy,ROOT,send,now=dec),1)
        self.assertEqual(deliver_due(self.policy,ROOT,send,now=dec+1),0)
        self.assertEqual(self.policy.reminder('a')['next_at'],ts('2026-12-04T00:00:00'))
    def test_first_day_failed_parallel(self):
        self.configure('a');now=ts('2026-12-01T12:00:00')
        with self.policy.db() as db: db.execute("UPDATE checkin_reminders SET next_at=? WHERE group_id='a'",(now+86400,))
        send=Mock(side_effect=RuntimeError('test failure'))
        with ThreadPoolExecutor(2) as pool: list(pool.map(lambda _:deliver_due(self.policy,ROOT,send,now=now),range(2)))
        send.assert_called_once_with('a')
        self.assertEqual(deliver_due(self.policy,ROOT,send,now=now+1),0)
    def test_year_rollover_and_today_sent(self):
        self.configure('a');now=ts('2026-12-31T12:00:00')
        with self.policy.db() as db: db.execute("UPDATE checkin_reminders SET next_at=? WHERE group_id='a'",(now,))
        self.assertEqual(deliver_due(self.policy,ROOT,Mock(),now=now),1)
        self.assertEqual(self.policy.reminder('a')['next_at'],ts('2027-01-01T00:00:00'))
        with self.policy.db() as db:
            db.execute('DELETE FROM checkin_calendar')
            db.execute("UPDATE checkin_reminders SET last_sent=?,next_at=? WHERE group_id='a'",(now+43200,now+3*86400))
        self.assertEqual(deliver_due(self.policy,ROOT,Mock(),now=now+43201),0)
