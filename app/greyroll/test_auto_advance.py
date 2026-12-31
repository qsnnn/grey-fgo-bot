"""Room-wide catalogue timer, using a synthetic clock and synthetic players."""
import unittest

from room_core import RoomError, Rooms
from test_room_core import CATALOG, EMPTY, PLAYER, auth


class AutoAdvanceTests(unittest.TestCase):
    def setUp(self):
        self.clock = 0
        self.rooms = Rooms(CATALOG, now=lambda: self.clock)
        self.call = self.rooms.call
        self.created = self.call("create", {}, "verified:host", PLAYER)
        self.host = auth(self.created)
        self.invite = {"code": self.host["code"]}

    def tick(self, at, *changed):
        self.clock = at
        self.assertEqual(self.rooms.tick(), set(changed))

    def error(self, expected, action, data):
        with self.assertRaises(RoomError) as caught:
            self.call(action, data)
        self.assertEqual(caught.exception.code, expected)

    def test_shared_deadline_starts_on_open_and_stops_at_invitation(self):
        self.assertIs(self.created["autoAdvance"], True)
        self.assertIsNone(self.created["advanceRemainingMs"])
        guest = auth(self.call("join", self.invite, "verified:guest", EMPTY))
        self.tick(20)
        first = self.call("start", self.host)
        self.assertEqual(first["advanceRemainingMs"], 8000)
        self.call("upload", dict(self.host, round=1))
        self.call("skip", dict(guest, round=1))
        self.tick(27.999)
        for state in (self.call("watch", self.invite), self.call("state", guest)):
            self.assertIs(state["autoAdvance"], True)
            self.assertIs(type(state["advanceRemainingMs"]), int)
            self.assertEqual((state["round"], state["advanceRemainingMs"]), (1, 1))
            self.assertNotIn("replayId", state)
        self.tick(28, self.host["code"])
        current = self.call("watch", self.invite)
        self.assertEqual((current["round"], current["svtId"], current["advanceRemainingMs"]),
                         (2, "102", 8000))
        self.assertGreater(current["version"], first["version"])
        self.error("STALE_ROUND", "next", dict(self.host, round=1))
        self.error("STALE_ROUND", "pace", dict(self.host, round=1, enabled=False))
        self.tick(36, self.host["code"])
        self.tick(60)
        invite = self.call("state", self.host)
        self.assertEqual((invite["phase"], invite["round"]), ("invitation", 3))
        self.assertIsNone(invite["advanceRemainingMs"])
        self.error("BAD_PHASE", "pace", dict(self.host, round=3, enabled=True))
        grand = self.call("next", dict(self.host, round=3))
        self.assertIsNone(grand["advanceRemainingMs"])
        self.error("BAD_PHASE", "pace", dict(self.host, round=4, enabled=True))
        self.call("reveal", dict(self.host, round=4))
        self.tick(80)
        self.assertEqual(self.call("state", self.host)["grandIndex"], 1)
        self.assertIsNone(self.call("end", self.host)["advanceRemainingMs"])

    def test_late_tick_resolves_uploads_before_archiving_only_one_card(self):
        guest = auth(self.call("join", dict(self.invite, fallback=True), "verified:guest", EMPTY))
        self.call("fallback", dict(self.host, round=0, enabled=True))
        self.call("start", self.host)
        self.tick(40, self.host["code"])
        self.tick(40)
        current = self.call("state", self.host)
        self.assertEqual((current["round"], current["advanceRemainingMs"], current["remainingMs"]),
                         (2, 8000, 3000))
        first, second = self.call("replay", self.host)["frames"]
        self.assertEqual([r["status"] for r in first["seats"]], ["uploaded", "missing"])
        self.assertEqual(first["timedCount"], 2)
        self.assertEqual([r["status"] for r in second["seats"]], ["waiting", "waiting"])
        self.assertNotIn("advanceRemainingMs", first)
        self.error("HOST_ONLY", "replay", guest)
        self.error("UNAUTHORIZED", "replay", self.invite)
        self.tick(43, self.host["code"])
        self.tick(48, self.host["code"])
        frames = self.call("replay", self.host)["frames"]
        self.assertEqual(frames[0], first)
        self.assertEqual([f["svtId"] for f in frames], ["100", "102"])
        self.assertEqual(frames[1]["timedCount"], 2)

    def test_only_host_controls_pace_and_resume_grants_eight_seconds(self):
        guest = auth(self.call("join", self.invite, "verified:guest", EMPTY))
        self.error("HOST_ONLY", "pace", dict(guest, round=0, enabled=False))
        self.error("UNAUTHORIZED", "pace", dict(self.invite, round=0, enabled=False))
        for invalid in (None, 0, 1, "true"):
            self.error("BAD_REQUEST", "pace", dict(self.host, round=0, enabled=invalid))
        off = self.call("pace", dict(self.host, round=0, enabled=False))
        self.assertIs(off["autoAdvance"], False)
        self.assertIsNone(self.call("start", self.host)["advanceRemainingMs"])
        self.tick(20)
        self.call("pace", dict(self.host, round=1, enabled=True))
        self.tick(27)
        paused = self.call("pace", dict(self.host, round=1, enabled=False))
        self.assertIsNone(paused["advanceRemainingMs"])
        self.tick(60)
        resumed = self.call("pace", dict(self.host, round=1, enabled=True))
        self.assertEqual(resumed["advanceRemainingMs"], 8000)
        self.tick(67)
        again = self.call("pace", dict(self.host, round=1, enabled=True))
        self.assertEqual(again["advanceRemainingMs"], 1000)
        self.tick(68, self.host["code"])

    def test_late_tick_does_not_record_upload_due_after_card_closed(self):
        self.call("start", self.host)
        self.tick(7)
        guest = auth(self.call("join", dict(self.invite, fallback=True), "late", PLAYER))
        self.tick(15, self.host["code"])
        previous, current = self.call("replay", self.host)["frames"]
        for frame in (previous, current):
            self.assertEqual(frame["seats"][1]["status"], "waiting")
            self.assertNotIn("unit", frame["seats"][1])
        self.assertEqual(self.call("state", guest)["remainingMs"], 3000)
        self.tick(18, self.host["code"])
        previous_again, current = self.call("replay", self.host)["frames"]
        self.assertEqual(previous, previous_again)
        self.assertEqual(current["seats"][1]["status"], "uploaded")

    def test_disabled_room_still_uploads_without_advancing(self):
        off = self.call("create", dict(autoAdvance=False, fallback=True), "verified:second", PLAYER)
        self.assertIs(off["autoAdvance"], False)
        second = auth(off)
        self.call("start", second)
        self.call("start", self.host)
        self.tick(3, second["code"])
        self.tick(8, self.host["code"])
        state = self.call("state", second)
        self.assertEqual((state["round"], state["timedCount"]), (1, 1))
        self.assertIsNone(state["advanceRemainingMs"])

    def test_manual_next_resets_deadline_and_end_cancels_it(self):
        self.call("start", self.host)
        self.tick(7)
        manual = self.call("next", dict(self.host, round=1))
        self.assertEqual(manual["advanceRemainingMs"], 8000)
        self.tick(8)
        self.tick(14.999)
        self.assertEqual(self.call("state", self.host)["round"], 2)
        self.assertIsNone(self.call("end", self.host)["advanceRemainingMs"])
        self.tick(15)
        self.assertEqual(len(self.call("replay", self.host)["frames"]), 2)

    def test_full_table_late_joins_do_not_extend_deadline_or_lose_due_uploads(self):
        self.call("start", self.host)
        self.tick(5)
        for seat in range(2, 51):
            joined = self.call("join", dict(self.invite, seat=seat, fallback=True),
                               f"verified:seat{seat}", PLAYER)
            self.assertEqual((joined["advanceRemainingMs"], joined["remainingMs"]), (3000, 3000))
        self.tick(8, self.host["code"])
        first, second = self.call("replay", self.host)["frames"]
        self.assertEqual(first["timedCount"], 49)
        self.assertEqual(first["seats"][0]["status"], "waiting")
        self.assertEqual({row["seq"] for row in first["seats"]}, set(range(50)))
        self.assertEqual(second["timedCount"], 0)
        self.assertEqual(len(second["seats"]), 50)

    def test_practice_reschedules_bots_for_each_card(self):
        host = auth(self.call("create", dict(practice=True), "verified:practice", PLAYER))
        self.call("start", host)
        self.tick(8, host["code"])
        first, second = self.call("replay", host)["frames"]
        bots = [row for row in first["seats"] if row.get("bot")]
        self.assertEqual(len(bots), 25)
        self.assertTrue(all(row["status"] != "waiting" for row in bots))
        self.assertTrue(all(row["status"] == "waiting" for row in second["seats"]))
        self.tick(11, host["code"])
        state = self.call("state", host)
        self.assertEqual((state["timedCount"], state["advanceRemainingMs"]), (4, 5000))
        self.tick(16, host["code"])
        self.assertEqual(self.call("state", host)["phase"], "invitation")


if __name__ == "__main__":
    unittest.main()
