"""仅用合成数据验证房间。运行 python -m unittest test_room_core。"""
import asyncio
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from room_core import Rooms, RoomError


CATALOG = {
    "100": dict(no=2, rarity=5, cls=1, cn=True, bondCes=[dict(id=9300440), dict(id=9300441)]),
    "101": dict(no=1, rarity=5, cls=1, cn=False),
    "102": dict(no=3, rarity=5, cls=2, cn=True, bondCes=[dict(id=9301420)]),
    **{str(i): dict(no=i + 4, rarity=i, cls=1, cn=True) for i in range(5)},
}
UNIT = dict(lv=120, np=5, grand=True, bond=12, sk=[10, 10, 10], ap=[8, 9, "–", 10, 10])
PLAYER = dict(name="同名", lv=160, units={sid: UNIT for sid in CATALOG})
EMPTY = dict(name="同名", lv=150, units={})


def auth(state):
    return dict(code=state["code"], token=state["token"])


class RoomTests(unittest.TestCase):
    def setUp(self):
        self.clock = 0
        self.rooms = Rooms(CATALOG, now=lambda: self.clock)
        self.call = self.rooms.call
        self.created = self.call("create", {"region": "CN"}, "verified:1", PLAYER)
        self.host = auth(self.created)
        self.code = self.host["code"]

    def join(self, who, player=PLAYER, **extra):
        return self.call("join", dict(code=self.code.lower(), **extra), who, player)

    def error(self, expected, *args):
        with self.assertRaises(RoomError) as cm:
            self.call(*args)
        self.assertEqual(cm.exception.code, expected)

    def test_privacy_and_round_filter(self):
        self.assertEqual(self.created["total"], 2)
        self.assertEqual(len(self.created["seats"]), 50)
        self.assertNotIn("unit", self.created["seats"][0])
        a = auth(self.join("verified:2", EMPTY))
        b = auth(self.join("verified:3"))
        started = self.call("start", self.host)
        self.assertEqual((started["round"], started["svtId"]), (1, "100"))
        self.assertEqual(started["seats"][0]["status"], "waiting")
        self.assertNotIn("token", started)
        self.assertNotIn("units", str(started))
        self.assertNotIn("verified:", str(started))
        self.call("upload", dict(a, round=1, seat=1, unit=UNIT, player=PLAYER))
        self.call("skip", dict(b, round=1))
        out = self.call("upload", dict(self.host, round=1))
        self.assertEqual([x["status"] for x in out["seats"][:4]],
                         ["uploaded", "missing", "skipped", "empty"])
        self.assertEqual([x["seq"] for x in out["seats"][:4]], [3, 1, 2, 0])
        self.assertEqual(out["seats"][0]["unit"], UNIT)
        self.assertEqual(sum("unit" in row for row in out["seats"]), 1)
        self.assertEqual(self.call("upload", dict(self.host, round=1)), out)
        self.assertEqual(self.call("skip", dict(self.host, round=1)), out)
        next_state = self.call("next", dict(self.host, round=1))
        self.assertEqual(next_state["svtId"], "102")
        self.assertTrue(all("unit" not in x and x["seq"] == 0 for x in next_state["seats"]))
        for action in ("next", "skip", "upload"):
            for stale in (True, 1, "2", 3, None):
                self.error("STALE_ROUND", action, dict(self.host, round=stale))
        invite = self.call("next", dict(self.host, round=2))
        self.assertEqual((invite["phase"], invite["round"], invite["total"]), ("invitation", 3, 2))
        self.assertIsNone(invite["svtId"])
        self.assertEqual(self.call("mine", a)["player"], EMPTY)
        self.assertEqual(self.call("end", self.host)["phase"], "ended")
        self.error("ENDED", "mine", a)

    def test_grand_invitation_guard_and_hidden_choices(self):
        plain = dict(UNIT, grand=False, lv=80, np=2)
        a = auth(self.join("a", dict(name="普通", units={"4":plain}), fallback=True))
        b = auth(self.join("b", EMPTY))
        self.error("NOT_PLAYING", "invite", dict(self.host, round=0))
        self.call("start", self.host)
        self.error("HOST_ONLY", "invite", dict(a, round=1))
        self.error("STALE_ROUND", "invite", dict(self.host, round=True))
        self.error("STALE_ROUND", "invite", dict(self.host, round=0))
        invite = self.call("invite", dict(self.host, round=1))
        self.assertEqual((invite["phase"], invite["round"], invite["total"]), ("invitation", 2, 2))
        self.error("HOST_ONLY", "next", dict(a, round=2))
        self.error("STALE_ROUND", "next", dict(self.host, round=1))
        for op in ("invite", "fallback", "upload", "skip"):
            self.error("BAD_PHASE", op, dict(self.host, round=2, enabled=True))
        self.clock = 10
        self.assertEqual(self.rooms.tick(), set())
        first = self.call("next", dict(self.host, round=2))
        self.assertEqual((first["phase"], first["round"], first["grandIndex"]), ("grand", 3, 1))
        self.assertEqual(first["grandClasses"], [1])
        self.assertIsNone(first["svtId"])
        self.assertFalse(first["complete"])
        self.error("BAD_PHASE", "invite", dict(self.host, round=3))
        self.error("BAD_PHASE", "fallback", dict(a, round=3, enabled=True))
        self.assertFalse(self.call("state", a)["fallback"])
        self.clock = 50
        self.assertEqual(self.rooms.tick(), set())
        self.error("WAITING", "next", dict(self.host, round=3))
        for sid in ("100", [], {}, 4, None, False, "404"):
            self.error("BAD_CHOICE", "upload", dict(a, round=3, svtId=sid, unit=UNIT))
        self.error("BAD_CHOICE", "upload", dict(self.host, round=3, svtId="102"))
        self.error("STALE_ROUND", "upload", dict(a, round=1, svtId="4"))
        locked = self.call("upload", dict(a, round=3, svtId="4", unit=UNIT))
        self.assertEqual(locked, self.call("skip", dict(a, round=3)))
        self.call("skip", dict(b, round=3))
        for partial in (self.call("state", self.host), self.call("state", a), self.call("watch", {"code":self.code})):
            self.assertFalse(partial["complete"])
            self.assertEqual([r["status"] for r in partial["seats"][:3]], ["waiting", "locked", "locked"])
            self.assertTrue(all(r["seq"] == 0 and "unit" not in r and "svtId" not in r for r in partial["seats"]))
        self.error("WAITING", "next", dict(self.host, round=3))
        # The real inventory can contain JP cards in a CN room.
        done = self.call("upload", dict(self.host, round=3, svtId="101"))
        self.assertTrue(done["complete"])
        self.assertEqual([r["status"] for r in done["seats"][:3]], ["uploaded", "uploaded", "skipped"])
        self.assertEqual([r["seq"] for r in done["seats"][:3]], [3, 1, 2])
        self.assertEqual(done["seats"][0]["svtId"], "101")
        self.assertEqual(done["seats"][1]["unit"], plain)
        self.assertEqual(done["seats"][1]["svtId"], "4")
        self.assertEqual(done["seats"], self.call("watch", {"code":self.code})["seats"])
        self.assertEqual(done, self.call("upload", dict(self.host, round=3, svtId="100")))
        self.error("ROUND_COMPLETE", "join", {"code": self.code}, "late", PLAYER)
        restored = self.join("a", EMPTY)
        self.assertEqual(restored["seats"], done["seats"])
        self.error("UNAUTHORIZED", "mine", a)
        second = self.call("next", dict(self.host, round=3))
        self.assertFalse(second["complete"])
        self.assertEqual(second["grandIndex"], 2)
        self.assertTrue(all(r["seq"] == 0 and "unit" not in r and "svtId" not in r for r in second["seats"]))
        self.error("STALE_ROUND", "next", dict(self.host, round=3))
        self.error("STALE_ROUND", "skip", dict(b, round=3))
        self.assertIsNone(self.join("late", fallback=True)["remainingMs"])

    def test_host_can_reveal_only_current_grand_round(self):
        a, b = auth(self.join("a")), auth(self.join("b"))
        self.error("NOT_PLAYING", "reveal", dict(self.host, round=0))
        self.call("start", self.host)
        self.error("BAD_PHASE", "reveal", dict(self.host, round=1))
        self.call("invite", dict(self.host, round=1))
        self.error("BAD_PHASE", "reveal", dict(self.host, round=2))
        self.call("next", dict(self.host, round=2))
        self.error("UNAUTHORIZED", "reveal", dict(code=self.code, round=3))
        self.error("HOST_ONLY", "reveal", dict(a, round=3, seat=1, host=True))
        for stale in (True, "3", 2, 4, None):
            self.error("STALE_ROUND", "reveal", dict(self.host, round=stale))
        self.call("upload", dict(a, round=3, svtId="100"))
        self.call("skip", dict(b, round=3))
        self.error("WAITING", "next", dict(self.host, round=3))
        before = self.call("watch", dict(code=self.code))
        self.assertFalse(before["canReveal"])
        self.assertTrue(self.call("state", self.host)["canReveal"])
        self.assertFalse(self.call("state", a)["canReveal"])
        self.assertFalse(any("unit" in r or "svtId" in r for r in before["seats"]))
        done = self.call("reveal", dict(self.host, round=3))
        self.assertFalse(done["canReveal"])
        self.assertEqual(done["version"], before["version"] + 1)
        self.assertTrue(done["complete"])
        self.assertEqual([r["status"] for r in done["seats"][:3]], ["skipped","uploaded","skipped"])
        self.assertEqual([r["seat"] for r in done["seats"] if r.get("forcedSkip")], [1])
        self.assertEqual([r["svtId"] for r in done["seats"] if "svtId" in r], ["100"])
        self.assertEqual(done["seats"], self.call("watch", dict(code=self.code))["seats"])
        for op in ("reveal", "upload", "skip"):
            self.assertEqual(done, self.call(op, dict(self.host, round=3, svtId="4")))
        second = self.call("next", dict(self.host, round=3))
        self.error("STALE_ROUND", "reveal", dict(self.host, round=3))
        self.assertEqual(second["grandIndex"], 2)
        self.assertFalse(any("forcedSkip" in r for r in second["seats"]))
        self.call("upload", dict(self.host, round=4, svtId="102"))
        self.call("skip", dict(a, round=4))
        self.call("skip", dict(b, round=4))
        auto = self.call("state", self.host)
        self.assertTrue(auto["complete"])
        self.assertEqual(auto, self.call("reveal", dict(self.host, round=4)))

    def test_reveal_all_empty_nine_rounds_cancels_practice_timers(self):
        host = auth(self.call("create", {"practice":True}, "practice", EMPTY))
        self.call("start", host)
        self.call("invite", dict(host, round=1))
        for index in range(1, 10):
            first = self.call("next", dict(host, round=index+1))
            self.assertFalse(first["complete"])
            self.assertFalse(any("forcedSkip" in r for r in first["seats"]))
            done = self.call("reveal", dict(host, round=index+2))
            self.assertTrue(done["complete"])
            self.assertEqual(done["grandIndex"], index)
            self.assertEqual(sum(r.get("forcedSkip", False) for r in done["seats"]), 26)
            self.assertFalse(any("unit" in r or "svtId" in r for r in done["seats"]))
            self.clock += 10
            self.assertEqual(self.rooms.tick(), set())
            self.assertEqual(done, self.call("state", host))
        self.assertEqual(self.call("next", dict(host, round=11))["phase"], "ended")

    def test_grand_removing_last_waiter_reveals(self):
        a = auth(self.join("a"))
        b = auth(self.join("b"))
        self.call("start", self.host)
        self.call("invite", dict(self.host, round=1))
        self.call("next", dict(self.host, round=2))
        self.call("upload", dict(self.host, round=3, svtId="0"))
        self.call("skip", dict(a, round=3))
        done = self.call("kick", dict(self.host, seat=3))
        self.assertTrue(done["complete"])
        self.assertEqual(done["seats"][0]["svtId"], "0")
        self.error("UNAUTHORIZED", "state", b)
        self.call("next", dict(self.host, round=3))
        self.call("upload", dict(self.host, round=4, svtId="102"))
        self.call("leave", a)
        done = self.call("watch", {"code":self.code})
        self.assertTrue(done["complete"])
        self.assertEqual(done["seats"][0]["svtId"], "102")
        self.error("ROUND_COMPLETE", "join", {"code":self.code}, "a", PLAYER)

    def test_grand_accepts_one_through_five_stars_in_both_regions(self):
        catalog = json.loads((Path(__file__).parent / "public" / "catalog.json").read_bytes())
        for region in ("CN", "JP"):
            with self.subTest(region=region):
                call = Rooms(catalog, now=lambda: self.clock).call
                available = {sid: c for sid, c in catalog.items() if c["cn"] or region == "JP"}
                # 弓阶在两个区服均有一至五星，五个座位各只持有一种星级，均未戴冠。
                archers = [next(sid for sid, c in available.items() if c["cls"] == 2 and c["rarity"] == star)
                           for star in range(1, 6)]
                players = [dict(name="御主", units={sid: dict(UNIT, grand=False, lv=50, np=1)})
                           for sid in archers]
                host = auth(call("create", {"region": region}, "host", players[0]))
                seats = [host] + [auth(call("join", {"code": host["code"]}, f"guest{i}", player))
                                  for i, player in enumerate(players[1:])]
                state = call("start", host)
                regular = []
                while state["phase"] == "playing":
                    regular.append(state["svtId"])
                    state = call("next", dict(host, round=state["round"]))
                self.assertCountEqual(regular, [sid for sid, c in available.items() if c["rarity"] == 5])
                self.assertEqual(state["phase"], "invitation")
                sword = call("next", dict(host, round=state["round"]))
                for seat in seats:
                    call("skip", dict(seat, round=sword["round"]))
                bow = call("next", dict(host, round=sword["round"]))
                self.assertEqual(bow["grandClasses"], [2])
                for seat, sid in zip(seats, archers):
                    self.assertIn(sid, call("mine", seat)["player"]["units"])
                    result = call("upload", dict(seat, round=bow["round"], svtId=sid))
                self.assertTrue(result["complete"])
                revealed = [r for r in result["seats"] if r["status"] == "uploaded"]
                self.assertEqual([r["svtId"] for r in revealed], archers)
                self.assertFalse(any(r["unit"]["grand"] for r in revealed))

    def test_grand_all_nine_rounds_with_practice_bots(self):
        groups = ([1], [2], [3], [4], [5], [6], [7], [8, 9, 11, 23], [10, 25, 28, 33, 38, 40])
        cards = {str(1000+cls*10+i): dict(no=1000+cls*10+i, rarity=i, cls=cls, cn=True)
                 for group in groups for cls in group for i in range(1, 4)}
        catalog = {**CATALOG, **cards}
        rooms = Rooms(catalog, now=lambda:self.clock)
        owner = dict(name="房主", units={sid: UNIT for sid in cards})
        host = auth(rooms.call("create", {"practice":True, "fallback":True}, "test", owner))
        rooms.call("start", host)
        rooms.call("invite", dict(host, round=1))
        self.clock = 5
        self.assertEqual(rooms.tick(), set())
        for index, classes in enumerate(groups, 1):
            first = rooms.call("next", dict(host, round=index+1))
            self.assertEqual(first["phase"], "grand")
            self.assertEqual(first["grandIndex"], index)
            self.assertEqual(first["grandClasses"], classes)
            self.assertEqual(first["round"], index+2)
            self.assertEqual(first["total"], 2)
            self.assertIsNone(first["remainingMs"])
            self.clock += 5
            self.assertEqual(rooms.tick(), {host["code"]})
            ready = rooms.call("state", host)
            self.assertFalse(ready["complete"])
            self.assertTrue(all(r["seq"] == 0 and "unit" not in r for r in ready["seats"]))
            self.assertEqual(sum(r["status"]=="locked" for r in ready["seats"]), 25)
            done = rooms.call("upload", dict(host, round=index+2, svtId=str(1000+classes[-1]*10+1)))
            self.assertTrue(done["complete"])
            self.assertEqual(done["timedCount"], 0)
            bots = [r["svtId"] for r in done["seats"] if r.get("bot")]
            self.assertGreater(len(set(bots)), 1)
            self.assertTrue(all(catalog[k]["cls"] in classes and catalog[k]["cn"] for k in bots))
        self.assertEqual(rooms.call("next", dict(host, round=11))["phase"], "ended")
        self.assertEqual(rooms.tick(), set())

    def test_japan_and_mine(self):
        jp = self.call("create", {"region": "JP", "seat": 50}, "verified:2", PLAYER)
        self.assertEqual(jp["hostSeat"], 50)
        self.assertEqual(jp["total"], 3)
        self.assertEqual(self.call("start", auth(jp))["svtId"], "101")
        self.error("UNAUTHORIZED", "state", dict(self.host, code=jp["code"]))
        self.assertEqual(self.call("mine", self.host)["player"], PLAYER)
        self.call("end", auth(jp))
        self.assertEqual(self.call("state", self.host)["phase"], "lobby")

    def test_watch_only_shares_the_current_board(self):
        invite = dict(code=self.code.lower())
        lobby = self.call("watch", invite)
        self.assertTrue(lobby["spectator"])
        self.assertFalse(lobby["host"])
        self.assertIsNone(lobby["seat"])
        self.assertEqual(lobby["version"], self.created["version"])
        self.assertEqual(lobby["seats"], self.created["seats"])
        for key in ("token", "fallback", "remainingMs", "player", "units"):
            self.assertNotIn(key, lobby)
        for act in ("mine", "state", "start", "end", "seat", "kick", "next", "invite", "upload",
                    "skip", "fallback", "leave"):
            self.error("UNAUTHORIZED", act, dict(invite, host=True, seat=1, spectator=True))
        self.assertEqual(self.join("second")["seat"], 2)
        self.call("start", self.host)
        self.assertNotIn("unit", str(self.call("watch", invite)))
        self.call("upload", dict(self.host, round=1))
        shown = self.call("watch", invite)
        self.assertEqual(shown["seats"][0]["unit"], UNIT)
        self.assertNotIn("unit", shown["seats"][1])
        self.assertNotIn("units", str(shown))
        self.assertNotIn("verified:", str(shown))
        self.assertNotIn(self.host["token"], str(shown))
        self.call("next", dict(self.host, round=1))
        self.assertNotIn("unit", str(self.call("watch", invite)))
        self.call("end", self.host)
        self.error("ENDED", "watch", invite)

    def test_watch_does_not_extend_lifetime_or_open_practice(self):
        practice = self.call("create", {"practice": True}, "owner", PLAYER)
        self.error("PRIVATE", "watch", {"code": practice["code"]})
        self.error("NOT_FOUND", "watch", {"code": ""})
        self.clock = 7199
        self.call("watch", {"code": self.code})
        self.clock = 7200
        self.error("NOT_FOUND", "watch", {"code": self.code})

    def test_bond_ces_scoped_to_servant_and_uploaded_round(self):
        claims = [9300441, 9300440, 9301420, 9300440, "9300441", {"private": 123}]
        player = dict(name="测试", units={
            "100": dict(UNIT, bondCes=claims),
            "102": dict(UNIT, bondCes=[]),
            "101": dict(UNIT, bondCes=[9300440]),
        })
        a = auth(self.join("verified:2", player))
        claims.clear()
        mine = self.call("mine", a)["player"]["units"]
        self.assertEqual(mine["100"]["bondCes"], [9300440, 9300441])
        self.assertEqual(mine["102"]["bondCes"], [])
        self.assertNotIn("bondCes", mine["101"])
        mine["100"]["bondCes"].clear()
        for i, invalid in enumerate(([9301420], ["9300440", 9300440.0, True], "9300440", None)):
            b = auth(self.join(f"invalid:{i}", dict(name="测试", units={"100": dict(UNIT, bondCes=invalid)})))
            self.assertNotIn("bondCes", self.call("mine", b)["player"]["units"]["100"])
        self.assertNotIn("bondCes", str(self.call("start", self.host)))
        self.call("upload", dict(a, round=1, unit=dict(UNIT, bondCes=[9301420])))
        first = self.call("state", self.host)["seats"][1]["unit"]
        self.assertEqual(first["bondCes"], [9300440, 9300441])
        self.assertNotIn("bondCes", str(self.call("next", dict(self.host, round=1))))
        second = self.call("upload", dict(a, round=2))["seats"][1]["unit"]
        self.assertEqual(second["bondCes"], [])

    def test_private_practice_requires_owner_and_counts_seats(self):
        self.error("LOGIN_REQUIRED", "create", {"practice": True, "player": PLAYER})
        self.error("NO_PROFILE", "create", {"practice": True}, "verified:2")
        practice = self.call("create", {"practice": True, "seat": 50}, "verified:2", PLAYER)
        self.assertTrue(practice["practice"])
        self.assertEqual(practice["hostSeat"], 50)
        bots = [r for r in practice["seats"] if r.get("bot")]
        self.assertEqual(len(bots), 25)
        self.assertTrue(all("模拟" in r["name"] and r["status"] == "waiting" for r in bots))
        self.assertNotIn("unit", str(bots))
        self.assertNotIn("token", str(bots))
        self.assertNotIn("bot", practice["seats"][49])
        self.error("PRIVATE", "join", {"code": practice["code"], "practice": True}, "other", PLAYER)
        self.error("UNAUTHORIZED", "state", dict(code=practice["code"], token=""))
        self.error("UNAUTHORIZED", "state", dict(self.host, code=practice["code"]))
        back = self.call("join", {"code": practice["code"]}, "verified:2", EMPTY)
        self.assertEqual(back["seat"], 50)
        self.error("UNAUTHORIZED", "mine", auth(practice))
        self.assertEqual(self.call("mine", auth(back))["player"], PLAYER)
        self.assertFalse(self.call("state", self.host)["practice"])
        limited = Rooms(CATALOG, max_players=26, max_rooms=2)
        p = auth(limited.call("create", {"practice": True}, "verified:2", PLAYER))
        with self.assertRaises(RoomError) as cm:
            limited.call("create", {}, "verified:3", PLAYER)
        self.assertEqual(cm.exception.code, "CAPACITY")
        ended = limited.call("end", p)
        self.assertFalse(any(s.get("bot") for s in ended["seats"]))
        limited.call("create", {}, "verified:3", PLAYER)
        with self.assertRaises(RoomError) as cm:
            Rooms(CATALOG, max_players=25).call("create", {"practice": True}, "x", PLAYER)
        self.assertEqual(cm.exception.code, "CAPACITY")

    def test_practice_batches_and_reset(self):
        p = auth(self.call("create", {"practice": True, "fallback": True}, "verified:2", PLAYER))
        state = self.call("start", p)
        self.assertEqual(state["remainingMs"], 3000)
        self.assertFalse(any("unit" in s for s in state["seats"]))
        self.clock = .349
        self.assertEqual(self.rooms.tick(), set())
        self.clock = .35
        self.assertEqual(self.rooms.tick(), {p["code"]})
        self.assertEqual(self.rooms.tick(), set())
        first = self.call("state", p)
        self.assertGreater(first["version"], state["version"])
        self.assertEqual(sum(s["seq"] > 0 for s in first["seats"]), 4)
        self.clock = 2.5
        self.assertEqual(self.rooms.tick(), {p["code"]})
        before = self.call("state", p)
        bots = [r for r in before["seats"] if r.get("bot")]
        self.assertEqual(sum(s["status"] == "waiting" for s in bots), 4)
        self.assertEqual({s["status"] for s in bots}, {"skipped", "uploaded", "waiting", "missing"})
        self.assertEqual(before["timedCount"], 0)
        self.assertEqual(before["remainingMs"], 500)
        self.assertGreater(len({s["unit"]["np"] for s in bots if "unit" in s}), 1)
        self.assertTrue(any(s.get("unit", {}).get("bondCes") == [9300440, 9300441] for s in bots))
        self.assertTrue(all("unit" not in s for s in bots if s["status"] != "uploaded"))
        self.clock = 3
        self.assertEqual(self.rooms.tick(), {p["code"]})
        done = self.call("state", p)
        self.assertEqual(done["timedCount"], 5)
        self.assertEqual(sum(s.get("timed", False) for s in done["seats"]), 5)
        self.assertTrue(all(s["status"]=="uploaded" for s in done["seats"] if s.get("timed")))
        self.assertEqual(sorted(s["seq"] for s in done["seats"] if s["seq"]), list(range(1,27)))
        self.assertIsNone(done["remainingMs"])
        again = self.call("next", dict(p, round=1))
        self.assertEqual(again["timedCount"], 0)
        self.assertEqual(again["remainingMs"], 3000)
        removed = self.call("kick", dict(p, seat=2))
        self.assertEqual(removed["seats"][1]["status"], "empty")
        self.clock = 6
        self.assertEqual(self.rooms.tick(), {p["code"]})
        second = self.call("state", p)
        self.assertEqual(second["seats"][1]["status"], "empty")
        self.assertTrue(all(s["unit"]["bondCes"] in ([],[9301420]) for s in second["seats"]
                            if "unit" in s and s.get("bot")))
        self.call("end", p)
        self.clock = 12
        self.assertEqual(self.rooms.tick(), set())

    def test_fallback_is_explicit_and_round_scoped(self):
        self.assertFalse(self.created["fallback"])
        self.assertIsNone(self.created["remainingMs"])
        a = auth(self.join("a", EMPTY, fallback=True))
        for i, flag in enumerate((1, "true", False, None)):
            self.assertFalse(self.join(f"flag:{i}", fallback=flag)["fallback"])
            if flag is not False:
                self.error("BAD_REQUEST", "fallback", dict(a, enabled=flag, round=0))
        host = self.call("fallback", dict(self.host, enabled=True, round=0))
        self.assertTrue(host["fallback"])
        self.assertIsNone(host["remainingMs"])
        start = self.call("start", self.host)
        self.assertEqual(start["remainingMs"], 3000)
        self.assertNotIn("fallback", str(start["seats"]))
        self.assertNotIn("remainingMs", str(start["seats"]))
        self.clock = 1
        again = self.call("fallback", dict(self.host, enabled=True, round=1))
        self.assertEqual(again["version"], start["version"])
        self.assertEqual(again["remainingMs"], 2000)
        self.clock = 2.99
        self.assertEqual(self.rooms.tick(), set())
        self.clock = 3
        self.assertEqual(self.rooms.tick(), {self.code})
        done = self.call("state", a)
        self.assertEqual(done["timedCount"], 2)
        self.assertEqual(done["seats"][1]["status"], "missing")
        self.assertTrue(done["seats"][1]["timed"])
        self.assertNotIn("unit", done["seats"][1])
        self.assertEqual(self.call("skip", dict(a, round=1)), done)
        self.assertEqual(self.call("upload", dict(a, round=1)), done)
        self.assertEqual(self.rooms.tick(), set())
        self.call("next", dict(self.host, round=1))
        for invalid in (True, 1, "2", None):
            self.error("STALE_ROUND", "fallback", dict(a, enabled=False, round=invalid))
        self.assertEqual(self.call("state", a)["remainingMs"], 3000)

    def test_late_join_cancel_manual_skip_and_next(self):
        a = auth(self.join("a", fallback=True))
        b = auth(self.join("b", fallback=True))
        self.call("start", self.host)
        self.call("skip", dict(a, round=1))
        self.call("upload", dict(b, round=1))
        self.clock = 2
        c = self.join("c", fallback=True)
        self.assertEqual(c["remainingMs"], 3000)
        enable = dict(self.host, enabled=True, round=1, seat=2)
        self.assertEqual(self.call("fallback", enable)["remainingMs"], 3000)
        self.clock = 3
        self.assertEqual(self.rooms.tick(), set())
        self.assertIsNone(self.call("fallback", dict(enable, enabled=False))["remainingMs"])
        self.assertEqual(self.call("fallback", enable)["remainingMs"], 3000)
        self.clock = 5
        self.assertEqual(self.rooms.tick(), {self.code})
        out = self.call("state", self.host)
        self.assertEqual(out["timedCount"], 1)
        self.assertEqual(out["remainingMs"], 1000)
        self.assertTrue(out["seats"][3]["timed"])
        self.assertFalse(any(s.get("timed") for s in out["seats"][:3]))
        self.call("next", dict(self.host, round=1))
        self.clock = 6
        self.assertEqual(self.rooms.tick(), set())
        self.assertEqual(self.call("state", a)["remainingMs"], 2000)
        self.call("end", self.host)
        self.clock = 8
        self.assertEqual(self.rooms.tick(), set())

    def test_reconnect_and_removal(self):
        a = auth(self.join("verified:2", seat=10))
        self.error("OCCUPIED", "seat", dict(self.host, seat=10))
        self.error("BAD_SEAT", "seat", dict(a, seat=True))
        self.assertEqual(self.call("seat", dict(self.host, seat=12))["hostSeat"], 12)
        self.error("HOST_LEAVE", "leave", self.host)
        for action in ("start", "next", "kick", "end"):
            self.error("HOST_ONLY", action, a)
        self.call("start", self.host)
        self.call("skip", dict(a, round=1))
        restored = self.join("verified:2", seat=12)
        self.assertEqual(restored["seat"], 10)
        self.assertEqual(restored["seats"][9]["status"], "skipped")
        self.error("UNAUTHORIZED", "state", a)
        self.error("STALE_STATE", "kick", dict(self.host, seat=10, version=1))
        self.call("kick", dict(self.host, seat=10))
        self.error("UNAUTHORIZED", "mine", auth(restored))
        self.error("REMOVED", "join", {"code": self.code}, "verified:2", PLAYER)
        b = auth(self.join("verified:3", seat=10))
        self.assertTrue(self.call("leave", b)["left"])
        self.error("UNAUTHORIZED", "state", b)
        self.assertEqual(self.join("verified:4", seat=10)["seat"], 10)

    def test_no_spoof_or_mutation(self):
        data = dict(principal="verified:1", qq="12345", player=PLAYER, code=self.code)
        self.error("LOGIN_REQUIRED", "create", data)
        self.error("LOGIN_REQUIRED", "join", data)
        self.error("UNAUTHORIZED", "mine", data)
        self.error("UNAUTHORIZED", "state", dict(data, token="X" * 43))
        player = deepcopy(PLAYER)
        player["units"]["100"]["private"] = "hidden"
        a = auth(self.join("verified:2", player))
        player["units"]["100"]["np"] = 1
        mine = self.call("mine", dict(a, seat=1))["player"]
        self.assertEqual(mine, PLAYER)
        mine["units"]["100"]["ap"][0] = 1
        self.assertEqual(self.call("mine", a)["player"], PLAYER)
        b = auth(self.join("verified:3", EMPTY))
        self.assertEqual(self.call("mine", dict(b, seat=2))["player"], EMPTY)

    def test_parallel_seats_and_uploads(self):
        def attempt(i, **extra):
            try:
                return auth(self.join("race:" + str(i), **extra))
            except RoomError as e:
                return e.code

        with ThreadPoolExecutor(max_workers=16) as pool:
            race = list(pool.map(lambda i: attempt(i, seat=2), range(18)))
            self.assertEqual(race.count("OCCUPIED"), 17)
            results = list(pool.map(attempt, range(20, 80)))
            self.assertEqual(results.count("ROOM_FULL"), 12)
            members = [self.host] + [x for x in race + results if isinstance(x, dict)]
            self.assertEqual(len(members), 50)
            full = self.call("watch", {"code": self.code})
            self.assertEqual(sum(s["status"] != "empty" for s in full["seats"]), 50)
            self.call("start", self.host)
            list(pool.map(lambda d: self.call("upload", dict(d, round=1)), members * 2))
            out = self.call("state", self.host)
            self.assertEqual(sorted(x["seq"] for x in out["seats"]), list(range(1, 51)))
            self.call("invite", dict(self.host, round=1))
            self.call("next", dict(self.host, round=2))
            replies = list(pool.map(lambda d: self.call("upload", dict(d, round=3, svtId="100")), members))
            self.assertEqual(sum(r["complete"] for r in replies), 1)
            for r in replies:
                self.assertEqual(sum("unit" in s for s in r["seats"]), 50 if r["complete"] else 0)
                self.assertEqual(sum("svtId" in s for s in r["seats"]), 50 if r["complete"] else 0)
            shown = self.call("watch", {"code": self.code})
            self.assertTrue(shown["complete"])
            self.assertEqual(sorted(r["seq"] for r in shown["seats"]), list(range(1, 51)))
            self.call("next", dict(self.host, round=3))
            # Late uploads and duplicate reveals cannot change a settled round.
            tasks = [("upload", dict(m, round=4, svtId="102")) for m in members[1:]]
            tasks[10:10] = [("reveal", dict(self.host, round=4))] * 2
            race = list(pool.map(lambda args: self.call(*args), tasks))
            final = self.call("watch", {"code": self.code})
            self.assertTrue(final["complete"])
            self.assertTrue(final["seats"][0]["forcedSkip"])
            self.assertEqual(sorted(r["seq"] for r in final["seats"]), list(range(1, 51)))
            for state in race:
                if state["complete"]:
                    self.assertEqual(state["seats"], final["seats"])
                    self.assertEqual(state["version"], final["version"])
                else:
                    self.assertFalse(any("svtId" in r or "unit" in r for r in state["seats"]))
            self.assertTrue(self.join("verified:1")["host"])

    def test_limits_and_expiry(self):
        capped = Rooms(CATALOG, max_players=1, max_rooms=1)
        state = capped.call("create", {}, "A", PLAYER)
        with self.assertRaises(RoomError):
            capped.call("create", {}, "B", PLAYER)
        with self.assertRaises(RoomError):
            capped.call("join", {"code": state["code"]}, "B", PLAYER)
        self.clock = 7200
        self.rooms.expire()
        self.error("NOT_FOUND", "state", self.host)
        host = auth(self.call("create", {}, "A", PLAYER))
        self.call("end", host)
        self.clock += 599
        self.assertEqual(self.call("state", host)["phase"], "ended")
        self.clock += 1
        self.error("NOT_FOUND", "state", host)
        host = auth(self.call("create", {}, "A", PLAYER))
        for i in range(11):
            self.clock += 3600
            self.call("state", host)
        self.clock += 3600
        self.error("NOT_FOUND", "state", host)


class WatchHttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from aiohttp.test_utils import TestClient, TestServer
        import server

        self.polling = asyncio.Event()
        entered = self.polling

        class TestRooms(Rooms):
            def call(self, action, data, *args):
                if action == "watch" and "since" in data:
                    entered.set()
                return super().call(action, data, *args)

        async def synthetic_claim(client, data):
            self.assertEqual(data["ticket"], "test-ticket")
            return "test-admin", PLAYER, "CN"

        with patch.object(server, "Rooms", return_value=TestRooms(CATALOG)):
            app = server.create_app(synthetic_claim)
        self.client = TestClient(TestServer(app), headers={"Origin": server.ORIGIN})
        self.addAsyncCleanup(self.client.close)
        await self.client.start_server()
        self.host = auth(await self.post("create", {"ticket": "test-ticket"}))
        self.invite = {"code": self.host["code"]}

    async def post(self, action, payload, status=200):
        async with self.client.post("/roll/api/" + action, json=payload) as response:
            self.assertEqual(response.status, status)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            return await response.json()

    async def test_server_timeout_reveals_once_without_browser_upload(self):
        import room_core
        with patch.object(room_core, 'FALLBACK_SECONDS', .25):
            await self.post("fallback", dict(self.host, enabled=True, round=0))
            started = await self.post("start", self.host)
            self.assertEqual(started["remainingMs"], 250)
            self.assertEqual(started["timedCount"], 0)
            player, observer = await asyncio.wait_for(asyncio.gather(
                self.post("state", dict(self.host, since=started["version"])),
                self.post("watch", dict(self.invite, since=started["version"]))), 2)
            self.assertEqual(player["version"], started["version"] + 1)
            self.assertEqual(player["timedCount"], 1)
            self.assertIsNone(player["remainingMs"])
            self.assertTrue(player["seats"][0]["timed"])
            self.assertEqual(player["seats"], observer["seats"])
            self.assertNotIn("remainingMs", observer)
            self.assertNotIn("fallback", observer)
            await asyncio.sleep(.12)
            again = await self.post("state", self.host)
            self.assertEqual(again["version"], player["version"])

    async def test_live_watch_and_close(self):
        lobby = await self.post("watch", self.invite)
        self.assertTrue(lobby["spectator"])
        self.assertNotIn("token", lobby)
        for action, status in (("start", 200), ("end", 409)):
            self.polling.clear()
            poll = asyncio.create_task(self.post("watch", dict(self.invite, since=lobby["version"]), status))
            await asyncio.wait_for(self.polling.wait(), 2)
            await self.post("watch", self.invite)
            self.assertFalse(poll.done())
            changed = await self.post(action, self.host)
            result = await asyncio.wait_for(poll, 2)
            if action == "start":
                self.assertEqual(result["version"], changed["version"])
                self.assertEqual(result["phase"], "playing")
                self.assertTrue(result["spectator"])
                lobby = result
            else:
                self.assertEqual(result["kind"], "ENDED")

    async def test_watch_through_invitation_and_reveal(self):
        await self.post("start", self.host)
        invited = await self.post("invite", dict(self.host, round=1))
        self.assertEqual(invited["phase"], "invitation")
        current = await self.post("next", dict(self.host, round=2))
        self.assertEqual(current["grandIndex"], 1)
        await self.post("next", dict(self.host, round=3), 409)
        self.polling.clear()
        poll = asyncio.create_task(self.post("watch", dict(self.invite, since=current["version"])))
        await asyncio.wait_for(self.polling.wait(), 2)
        own = await self.post("upload", dict(self.host, round=3, svtId="4"))
        observed = await asyncio.wait_for(poll, 2)
        self.assertTrue(observed["complete"])
        self.assertEqual(observed["seats"], own["seats"])
        self.assertEqual(observed["seats"][0]["svtId"], "4")

    async def test_watch_validation_and_limit_are_isolated(self):
        await self.post("watch", dict(self.invite, since=True), 400)
        await self.post("watch", dict(self.invite, action="mine", token=self.host["token"]), 400)
        await self.post("mine", self.invite, 401)
        await self.post("upload", self.invite, 401)
        for _ in range(30):
            await self.post("watch", {"code": "bad"}, 404)
        await self.post("watch", {"code": "bad"}, 429)
        self.assertEqual((await self.post("mine", self.host))["player"], PLAYER)


if __name__ == "__main__":
    unittest.main()
