"""Synthetic host replay tests. Never contact production or a game server."""
import asyncio
import json
import unittest
from unittest.mock import patch

from room_core import REPLAY_PAGE_SIZE, RoomError, Rooms
from test_room_core import CATALOG, EMPTY, PLAYER, UNIT, auth


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.clock = 0
        self.rooms = Rooms(CATALOG, now=lambda: self.clock)
        self.call = self.rooms.call
        self.created = self.call("create", {}, "verified:host", PLAYER)
        self.host = auth(self.created)
        self.invite = {"code": self.host["code"]}
        self.guest = auth(self.call("join", self.invite, "verified:guest", {
            "name": "来宾", "lv": 160, "units": {
                "100": dict(UNIT, bondCes=[9300440, 1234], secret="not-public"),
                "4": UNIT, "102": dict(UNIT, bond=77, bondCes=[9301420])
            }
        }))

    def frames(self, **args):
        return self.call("replay", dict(self.host, **args))["frames"]

    def error(self, expected, data):
        with self.assertRaises(RoomError) as exc:
            self.call("replay", data)
        self.assertEqual(exc.exception.code, expected)

    def grand(self):
        self.call("start", self.host)
        self.call("invite", dict(self.host, round=1))
        return self.call("next", dict(self.host, round=2))

    def test_authority_reauth_id_and_nonextending_expiry(self):
        ident = self.created["replayId"]
        self.assertNotEqual(ident, self.invite["code"])
        self.assertEqual(self.call("replay", self.host), dict(id=ident, frames=[], more=False))
        self.error("UNAUTHORIZED", dict(self.invite, id=ident))
        self.error("HOST_ONLY", dict(self.guest, host=True, seat=1))
        for state in (self.call("watch", self.invite), self.call("state", self.guest)):
            self.assertNotIn("replayId", state)
            self.assertNotIn("replayCount", state)
        for bad in (True, -1, "", None, [], {}, 1.5):
            self.error("BAD_CURSOR", dict(self.host, after=bad))
        moved = self.call("seat", dict(self.host, seat=4))
        self.assertEqual(moved["replayId"], ident)
        self.call("start", self.host)
        self.call("upload", dict(self.host, round=1))
        rejoined = self.call("join", self.invite, "verified:host", EMPTY)
        self.assertEqual(rejoined["replayId"], ident)
        self.error("UNAUTHORIZED", self.host)
        self.host = auth(rejoined)
        ended = self.call("end", self.host)
        self.assertEqual(ended["replayCount"], 1)
        self.assertEqual(ended["replayId"], ident)
        self.error("HOST_ONLY", self.guest)
        self.clock = 599
        self.assertEqual(self.frames()[0]["hostSeat"], 4)
        self.clock = 600
        self.error("NOT_FOUND", self.host)

    def test_playing_public_only_and_immutable_at_advance(self):
        late = auth(self.call("join", dict(self.invite, fallback=True), "verified:late", EMPTY))
        self.call("start", self.host)
        waiting, = self.frames()
        self.assertEqual([r["status"] for r in waiting["seats"]], ["waiting"] * 3)
        self.call("upload", dict(self.guest, round=1))
        self.call("upload", dict(self.guest, round=1))  # retry
        self.call("skip", dict(self.host, round=1))
        self.clock += 3
        self.rooms.tick()
        current, = self.frames()
        self.assertEqual([r["seq"] for r in current["seats"]], [2, 1, 3])
        self.assertEqual([r["status"] for r in current["seats"]], ["skipped", "uploaded", "missing"])
        self.assertTrue(current["seats"][2]["timed"])
        self.assertEqual(current["timedCount"], 1)
        self.assertEqual(current["seats"][1]["unit"]["bondCes"], [9300440])
        for forbidden in (self.host["code"], self.guest["token"], late["token"], self.host["token"],
                          "not-public", "9301420", "verified:", "units", "principal", "identity"):
            self.assertNotIn(forbidden, json.dumps(current))
        self.call("next", dict(self.host, round=1))
        archived, second = self.frames()
        self.assertEqual(archived, current)
        archived["seats"][1]["unit"]["sk"].clear()
        self.assertEqual(self.frames()[0], current)
        self.assertEqual(self.frames(after=1), [second])
        self.assertEqual(self.frames(after=2), [])
        self.call("end", self.host)
        self.assertEqual(self.frames(), [current, second])

    def test_locked_choice_never_saved_even_if_host_ends_early(self):
        self.grand()
        self.call("upload", dict(self.guest, round=3, svtId="4"))
        self.assertTrue(self.call("state", self.host)["canReveal"])
        self.assertEqual(self.frames(after=1), [])
        ending = self.call("end", self.host)
        self.assertEqual(ending["replayCount"], 1)
        self.assertEqual(self.frames(after=1), [])
        self.assertNotIn("locked", json.dumps(self.frames()))

    def test_revealed_grand_early_manual_and_departure(self):
        self.grand()
        self.call("upload", dict(self.guest, round=3, svtId="4"))
        self.call("reveal", dict(self.host, round=3))
        again = self.call("reveal", dict(self.host, round=3))
        self.assertEqual(again["replayCount"], 2)
        first, = self.frames(after=1)
        self.assertEqual(first["grandIndex"], 1)
        self.assertTrue(first["complete"])
        self.assertEqual(first["seats"], again["seats"][:2])
        self.assertTrue(first["seats"][0]["forcedSkip"])
        self.assertEqual(first["seats"][1]["svtId"], "4")
        self.call("leave", self.guest)
        self.call("next", dict(self.host, round=3))
        archived, = self.frames(after=1)
        self.assertTrue(archived["seats"][1].pop("left"))
        self.assertEqual(archived, dict(first, version=first["version"] + 1))
        self.assertEqual(self.frames(after=3), [])
        self.call("upload", dict(self.host, round=4, svtId="102"))
        second, = self.frames(after=3)
        self.assertEqual(second["grandClasses"], [2])
        self.assertEqual(second["seats"][0]["svtId"], "102")
        self.call("end", self.host)
        self.assertEqual(self.frames(after=3), [second])

    def test_kick_before_reveal_omits_locked_player_and_can_trigger_reveal(self):
        self.call("join", self.invite, "verified:third", EMPTY)
        self.grand()
        self.call("upload", dict(self.guest, round=3, svtId="4"))
        self.call("skip", dict(self.host, round=3))
        self.call("kick", dict(self.host, seat=2))
        self.assertEqual(self.frames(after=1), [])
        self.call("kick", dict(self.host, seat=3))
        frame, = self.frames(after=1)
        self.assertTrue(frame["complete"])
        self.assertEqual([r["status"] for r in frame["seats"]], ["skipped"])
        self.assertNotIn("来宾", str(frame))

    def test_vacated_and_reused_seat_does_not_disclose_prior_card_as_new_player(self):
        self.call("start", self.host)
        self.call("upload", dict(self.guest, round=1))
        self.call("leave", self.guest)
        self.assertTrue(self.frames()[0]["seats"][1]["left"])
        newcomer = auth(self.call("join", self.invite, "verified:new", EMPTY))
        self.call("upload", dict(newcomer, round=1))
        self.call("next", dict(self.host, round=1))
        old, current = self.frames()
        self.assertEqual([r["status"] for r in old["seats"]], ["waiting", "missing"])
        self.assertTrue(old["replaced"][0]["left"])
        self.assertEqual(old["replaced"][0]["status"], "uploaded")
        self.assertNotIn("replaced", current)
        self.assertNotIn("来宾", str(current))

    def test_all_nine_grand_classes_and_bots_survive_last_next_without_any_sync(self):
        host = auth(self.call("create", {"practice": True, "region": "JP"}, "practice", PLAYER))
        self.call("start", host)
        self.clock += 4
        self.rooms.tick()
        self.call("invite", dict(host, round=1))
        for index in range(1, 10):
            self.call("next", dict(host, round=index+1))
            self.call("skip", dict(host, round=index+2))
            self.clock += 3
            self.rooms.tick()
        ended = self.call("next", dict(host, round=11))
        self.assertEqual(ended["phase"], "ended")
        self.assertEqual(ended["replayCount"], 10)
        frames = self.call("replay", host)["frames"]
        self.assertEqual(frames[0]["timedCount"], 4)
        self.assertEqual(frames[0]["svtId"], "101")
        self.assertEqual([f["grandIndex"] for f in frames[1:]], list(range(1, 10)))
        for f in frames:
            self.assertEqual(f["region"], "JP")
            self.assertEqual(len(f["seats"]), 26)
            self.assertEqual(sum(bool(row.get("bot")) for row in f["seats"]), 25)

    def test_paging_after_actual_round_including_gap(self):
        count = REPLAY_PAGE_SIZE * 2
        catalog = {str(i): dict(no=i, rarity=5, cls=1, cn=True) for i in range(1, count + 1)}
        call = Rooms(catalog).call
        host = auth(call("create", {}, "verified:pages", EMPTY))
        call("start", host)
        for i in range(1, count):
            call("next", dict(host, round=i))
        page1 = call("replay", host)
        self.assertTrue(page1["more"])
        self.assertEqual(len(page1["frames"]), REPLAY_PAGE_SIZE)
        page2 = call("replay", dict(host, after=page1["frames"][-1]["round"]))
        self.assertFalse(page2["more"])
        self.assertEqual(page2["frames"][-1]["round"], count)
        call("next", dict(host, round=count))
        call("next", dict(host, round=count+1))
        call("reveal", dict(host, round=count+2))
        page2 = call("replay", dict(host, after=REPLAY_PAGE_SIZE))
        self.assertTrue(page2["more"])
        live = call("replay", dict(host, after=count))
        self.assertFalse(live["more"])
        self.assertEqual(live["frames"][0]["round"], count + 2)
        call("end", host)
        self.assertEqual(live, call("replay", dict(host, after=count)))


class ReplayHttpTests(unittest.IsolatedAsyncioTestCase):
    async def test_private_download_never_wakes_public_poll(self):
        import server
        from aiohttp.test_utils import TestClient, TestServer

        polling = asyncio.Event()

        class TestRooms(Rooms):
            def call(self, action, data, *args):
                if action == "watch":
                    polling.set()
                return super().call(action, data, *args)

        async def claim(client, data):
            return data["ticket"], PLAYER, "CN"

        with patch.object(server, "Rooms", return_value=TestRooms(CATALOG)):
            app = server.create_app(claim)
        async with TestClient(TestServer(app), headers={"Origin": server.ORIGIN}) as client:
            async def post(action, data, expected=200):
                async with client.post("/roll/api/" + action, json=data) as resp:
                    self.assertEqual(resp.status, expected)
                    self.assertEqual(resp.headers["Cache-Control"], "no-store")
                    return await resp.json()

            host = auth(await post("create", {"ticket": "host"}))
            invite = {"code": host["code"]}
            guest = auth(await post("join", dict(invite, ticket="guest")))
            playing = await post("start", host)
            poll = asyncio.create_task(post("watch", dict(invite, since=playing["version"])))
            await asyncio.wait_for(polling.wait(), 2)
            await post("replay", invite, 401)
            await post("replay", guest, 403)
            await post("replay", dict(host, after=False), 400)
            data = await post("replay", dict(host, after=0))
            self.assertEqual(data["id"], playing["replayId"])
            self.assertEqual(data["frames"][0]["version"], playing["version"])
            self.assertFalse(poll.done())
            await post("upload", dict(host, round=1))
            updated = await asyncio.wait_for(poll, 2)
            self.assertEqual(updated["version"], playing["version"] + 1)
            await post("end", host)
            saved = await post("replay", host)
            self.assertEqual(saved["frames"][0]["seats"], updated["seats"][:2])


if __name__ == "__main__":
    unittest.main()
