"""报菜名房间。仅由服务端传入已经验证的 principal 与对应 player。

单进程内存状态。HTTP 层负责验证登录、限制请求频率并保护邀请码和玩家令牌。
多线程可共享一个 Rooms 实例。无人轮询时也应定时调用 expire()。
"""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
import unicodedata
import zlib
from dataclasses import dataclass, field

SEATS = 50
REPLAY_PAGE_SIZE = 12
MAX_UNITS = 1024
FALLBACK_SECONDS = 3
AUTO_ADVANCE_SECONDS = 8
PRACTICE_BOTS = 25
PRACTICE_BATCHES = (0.35, 0.75, 1.15, 1.6, 2.05, 2.5)
GRAND_CLASSES = ((1,), (2,), (3,), (4,), (5,), (6,), (7,),
                 (8, 9, 11, 23), (10, 25, 28, 33, 38, 40))
ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


class RoomError(ValueError):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.status = status


def _number(v, maximum):
    if isinstance(v, str) and len(v) <= 3 and v.isdecimal():
        v = int(v)
    return v if type(v) is int and 0 <= v <= maximum else "?"


def _skills(values, length):
    if not isinstance(values, (list, tuple)):
        values = ()
    return tuple("–" if v in ("–", "-") else _number(v, 10)
                 for v in values[:length]) + ("?",) * max(0, length - len(values))


def _bond_ces(values, allowed):
    # An absent/invalid report means unknown, distinct from a verified empty box.
    if not allowed or not isinstance(values, list):
        return None
    if not values:
        return ()
    held = {v for v in values if type(v) is int}
    return tuple(ce for ce in allowed if ce in held) or None


def _pack_unit(v, ce_ids):
    return (
        _number(v.get("np"), 5), _number(v.get("lv"), 120),
        _number(v.get("bond"), 99), v.get("grand") is True,
        *_skills(v.get("sk"), 3), *_skills(v.get("ap"), 5),
        _bond_ces(v.get("bondCes"), ce_ids),
    )


def _profile(player, allowed):
    if not isinstance(player, dict) or not isinstance(player.get("units"), dict):
        raise RoomError("NO_PROFILE", "请先读取自己的游戏账号。")
    if len(player["units"]) > MAX_UNITS:
        raise RoomError("TOO_MANY_UNITS", "从者数量超出支持范围。")
    name = player.get("name")
    if not isinstance(name, str):
        raise RoomError("NO_PROFILE", "账号缺少昵称，请重新读取。")
    name = "".join(ch for ch in name[:48] if not unicodedata.category(ch).startswith("C"))
    units = {}
    for sid, v in player["units"].items():
        sid = str(sid)
        if sid not in allowed:
            continue
        if not isinstance(v, dict):
            raise RoomError("BAD_PROFILE", "从者资料不完整，请重新读取。")
        # 每份仓库独立拷贝，只保留白名单；对应实例的冠位判定来自读取端。
        canonical, ce_ids = allowed[sid]
        units[canonical] = _pack_unit(v, ce_ids)
    return name.strip()[:24] or "御主", _number(player.get("lv"), 999), units


def _unit(v):
    unit = {"np": v[0], "lv": v[1], "bond": v[2], "grand": v[3],
            "sk": list(v[4:7]), "ap": list(v[7:12])}
    if v[12] is not None:
        unit["bondCes"] = list(v[12])
    return unit


def _sample(index, ces):
    # The practice room only holds the current card, never an account or a full roster.
    top = index % 9 == 0
    lv = 120 if top else (90, 100, 110, 120)[index % 4]
    bond = 15 if top else 5 + index % 11
    unit = dict(np=5 if top else 1 + index % 5, lv=lv, bond=bond,
                grand=top or index % 6 == 2, sk=[10, 10, 8 + index % 3],
                ap=[10, 10, 10, 10, 10] if top else [10, 10, "–", 1 + index % 10, "–"],
                bondCes=list(ces) if bond >= 10 else [])
    return _pack_unit(unit, ces)


@dataclass(slots=True)
class _Member:
    identity: bytes
    name: str
    lv: int | str
    units: dict
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    status: str = "waiting"
    seq: int = 0
    bot: bool = False
    fallback: bool = False
    due: float | None = None
    timed: bool = False
    skip: bool = False
    forced_skip: bool = False
    choice: str | None = None


@dataclass(slots=True)
class _Room:
    code: str
    region: str
    order: tuple
    host: int
    created: float
    touched: float
    members: dict = field(default_factory=dict)
    kicked: set = field(default_factory=set)
    phase: str = "lobby"
    round: int = 0
    version: int = 1
    seq: int = 0
    practice: bool = False
    grand_index: int = 0
    auto_advance: bool = True
    advance_due: float | None = None
    bot_pools: tuple = ()
    # The browser saves its own durable copy. This short-lived backfill never
    # contains login credentials, private inventory, or an unopened selection.
    replay_id: str = field(default_factory=lambda: secrets.token_hex(16))
    archive: list[tuple[int, bytes]] = field(default_factory=list)
    departed: dict = field(default_factory=dict)

    @property
    def sid(self):
        return self.order[self.round - 1] if self.phase == "playing" else None

    @property
    def complete(self):
        # A waiting member being removed can complete the round just like a final upload.
        return self.phase == "grand" and all(m.status != "waiting" for m in self.members.values())

    @property
    def recordable(self):
        return self.phase == "playing" or self.complete

    def remove(self, seat):
        # Preserve a public flip when its player leaves before the host advances.
        # Keep at most one prior occupant per seat, regardless of churn.
        if self.recordable and self.members[seat].status != "waiting":
            row = self.state(None, 0)["seats"][seat - 1]
            self.departed[seat] = dict(row, left=True)
        return self.members.pop(seat)

    def _frame(self):
        # Only use the spectator projection. Explicitly select fields so a
        # future change to the room protocol won't also archive room secrets.
        public = self.state(None, 0)
        keys = ("phase", "round", "region", "svtId", "total", "hostSeat", "version",
                "practice", "grandIndex", "grandClasses", "complete")
        frame = {k: public[k] for k in keys if k in public}
        rows = {**self.departed, **{r["seat"]: r for r in public["seats"] if r["status"] != "empty"}}
        frame["seats"] = [rows[i] for i in sorted(rows)]
        frame["timedCount"] = sum(bool(r.get("timed")) for r in rows.values())
        replaced = [r for i, r in self.departed.items() if i in self.members]
        if replaced:
            frame["replaced"] = replaced
        return frame

    def replay(self, after):
        if type(after) is not int or after < 0:
            raise RoomError("BAD_CURSOR", "回放起始轮次必须是非负整数。")
        # Cursor is the actual round number, not an offset: invitations have
        # their own round number but no cards. A live round remains mutable.
        frames = []
        for number, packed in self.archive:
            if number <= after:
                continue
            if len(frames) == REPLAY_PAGE_SIZE:
                return dict(id=self.replay_id, frames=frames, more=True)
            frames.append(json.loads(zlib.decompress(packed)))
        if self.round > after and self.recordable:
            if len(frames) == REPLAY_PAGE_SIZE:
                return dict(id=self.replay_id, frames=frames, more=True)
            frames.append(self._frame())
        return dict(id=self.replay_id, frames=frames, more=False)

    def configure(self, m, enabled, now):
        enabled = enabled and self.phase in ("lobby", "playing")
        if m.fallback != enabled:
            m.fallback = enabled
            m.due = (now + FALLBACK_SECONDS if enabled and self.phase == "playing"
                     and m.status == "waiting" else None)

    def _schedule_bots(self, now, ce_ids):
        bots = [m for m in self.members.values() if m.bot]
        for i, m in enumerate(bots):
            # Rotate the order each round. Keep the last four for the same 3s timer as users.
            slot = (i + 7 * (self.round - 1)) % len(bots)
            m.fallback = slot >= len(bots) - 4
            m.due = now + (FALLBACK_SECONDS if m.fallback else PRACTICE_BATCHES[slot // 4])
            m.skip = not m.fallback and slot in (5, 14)
            m.units.clear()
            if not m.skip and (m.fallback or slot not in (3, 8, 16)):
                m.units[self.sid] = _sample(slot + self.round - 1, ce_ids)

    def _schedule_grand_bots(self, now, allowed):
        choices = self.bot_pools[self.grand_index - 1]
        for slot, m in enumerate(m for m in self.members.values() if m.bot):
            # Simulated decisions use the room region's catalogue, never a real inventory.
            m.due = now + PRACTICE_BATCHES[slot % len(PRACTICE_BATCHES)]
            m.skip = not choices
            if choices:
                sid = choices[(slot + self.grand_index) % len(choices)]
                m.units[sid] = _sample(slot + self.grand_index, allowed[sid][1])

    def reset_pace(self, now):
        self.advance_due = (now + AUTO_ADVANCE_SECONDS
                            if self.auto_advance and self.phase == "playing" else None)

    def advance(self, now, allowed, *, end=False, invite=False):
        # Freeze exactly once, before resetting the seats (including end and
        # the ninth grand class). No host polling or acknowledgement required.
        if self.recordable:
            raw = json.dumps(self._frame(), ensure_ascii=False, separators=(",", ":")).encode()
            self.archive.append((self.round, zlib.compress(raw, level=1)))
        self.departed.clear()
        if end or self.grand_index == len(GRAND_CLASSES):
            self.phase = "ended"
            self.members = {seat: m for seat, m in self.members.items() if not m.bot}
            for m in self.members.values():
                m.units.clear()
            self.kicked.clear()
        elif self.phase in ("invitation", "grand"):
            self.phase = "grand"
            self.grand_index += 1
        elif invite or self.round >= len(self.order):
            self.phase = "invitation"
        else:
            self.phase = "playing"
        self.round += 1
        self.reset_pace(now)
        self.seq = 0
        for m in self.members.values():
            m.status, m.seq, m.timed = "waiting", 0, False
            m.choice, m.skip, m.forced_skip = None, False, False
            if self.phase != "playing":
                m.fallback = False
                if m.bot:
                    m.units.clear()
            m.due = now + FALLBACK_SECONDS if self.sid and m.fallback else None
        if self.practice and self.sid:
            self._schedule_bots(now, allowed[self.sid][1])
        elif self.practice and self.phase == "grand":
            self._schedule_grand_bots(now, allowed)

    def respond(self, m, *, skip=False, timed=False, choice=None):
        if self.phase == "grand" and not skip:
            m.choice = next(iter(m.units)) if m.bot else choice
        m.status = "skipped" if skip else "uploaded" if (m.choice or self.sid) in m.units else "missing"
        m.due, m.timed = None, timed
        self.seq += 1
        m.seq = self.seq

    def state(self, seat, now):
        seats = []
        timed_count = 0
        grand = self.phase == "grand"
        complete = self.complete
        for i in range(1, SEATS + 1):
            m = self.members.get(i)
            row = dict(seat=i, name="", lv=None, status="empty", seq=0)
            if m:
                row.update(name=m.name, lv=m.lv, status=m.status, seq=m.seq)
                if m.bot:
                    row["bot"] = True
                if m.forced_skip:
                    row["forcedSkip"] = True
                if m.timed:
                    row["timed"] = True
                    timed_count += 1
                if grand and not complete and m.status != "waiting":
                    # The same hidden snapshot is used for the host, submitter and observers.
                    row.update(status="locked", seq=0)
                elif m.status == "uploaded":
                    if grand:
                        row["svtId"] = m.choice
                    row["unit"] = _unit(m.units[m.choice or self.sid])
            seats.append(row)
        snapshot = dict(code=self.code, region=self.region, phase=self.phase, round=self.round,
                        total=len(self.order), svtId=self.sid, version=self.version,
                        practice=self.practice, timedCount=timed_count, seat=seat,
                        autoAdvance=self.auto_advance and self.phase in ("lobby", "playing"),
                        advanceRemainingMs=(None if self.advance_due is None else
                                            max(0, round((self.advance_due - now) * 1000))),
                        host=seat == self.host, hostSeat=self.host, seats=seats)
        if grand:
            snapshot.update(grandIndex=self.grand_index, canReveal=seat == self.host and not complete,
                            grandClasses=list(GRAND_CLASSES[self.grand_index - 1]), complete=complete)
        if seat is None:
            snapshot["spectator"] = True
        else:
            if seat == self.host:
                snapshot["replayId"] = self.replay_id
                snapshot["replayCount"] = len(self.archive) + int(self.recordable)
            own = self.members[seat]
            snapshot["fallback"] = own.fallback
            snapshot["remainingMs"] = (None if own.due is None
                                       else max(0, round((own.due - now)*1000)))
        return snapshot


def _seat(data, default=None):
    seat = data.get("seat", default)
    if type(seat) is not int or not 1 <= seat <= SEATS:
        raise RoomError("BAD_SEAT", "座位号必须为 1 到 50 的整数。")
    return seat


def _auth(room, data):
    token = data.get("token")
    if isinstance(token, str) and len(token) == 43 and token.isascii():
        for seat, member in room.members.items():
            if not member.bot and secrets.compare_digest(token, member.token):
                return seat, member
    raise RoomError("UNAUTHORIZED", "座位凭证已失效，请重新验证账号。", 401)


class Rooms:
    def __init__(self, catalog, *, now=time.monotonic, max_rooms=64, max_players=1000):
        self._now, self._max_rooms, self._max_players = now, max_rooms, max_players
        self._lock = threading.Lock()
        self._rooms = {}
        self._secret = secrets.token_bytes(32)
        self._allowed = {
            str(sid): (str(sid), tuple(ce["id"] for ce in card.get("bondCes", ())))
            for sid, card in catalog.items()
        }
        five = sorted((int(c["no"]), str(sid), bool(c["cn"])) for sid, c in catalog.items()
                      if c["rarity"] == 5)
        self._order = {"CN": tuple(sid for _, sid, cn in five if cn),
                       "JP": tuple(sid for _, sid, _ in five)}
        self._classes = {str(sid): c.get("cls") for sid, c in catalog.items()}
        self._bot_pools = {
            region: tuple(tuple(str(sid) for sid, c in catalog.items()
                                if c.get("cls") in classes and (region == "JP" or c["cn"]))
                          for classes in GRAND_CLASSES)
            for region in self._order
        }

    def _expire(self, now):
        for code, room in list(self._rooms.items()):
            ttl = 600 if room.phase == "ended" else 7200
            if now - room.touched >= ttl or now - room.created >= 43200:
                del self._rooms[code]

    def expire(self):
        with self._lock:
            self._expire(self._now())

    def tick(self):
        """Resolve due responses in the current round and wake each changed room once."""
        with self._lock:
            now = self._now()
            self._expire(now)
            changed = set()
            for room in self._rooms.values():
                if room.phase != "playing" and not (room.practice and room.phase == "grand"):
                    continue
                advance = room.advance_due is not None and room.advance_due <= now
                cutoff = room.advance_due if advance else now
                due = [m for m in room.members.values() if m.due is not None and m.due <= cutoff
                       and m.status == "waiting"]
                if due:
                    for m in sorted(due, key=lambda m: m.due):
                        room.respond(m, skip=m.skip, timed=m.fallback)
                    room.version += 1
                    changed.add(room.code)
                if advance:
                    # Finish this frame before resetting seats. A delayed tick never
                    # skips unseen cards or shortens the following round.
                    room.advance(now, self._allowed)
                    room.version += 1
                    changed.add(room.code)
            return changed

    def _identity(self, principal):
        # principal 只能是调用方验证过的内部身份，永不从浏览器 data 中取值。
        if not isinstance(principal, str) or not principal.strip() or len(principal) > 512:
            raise RoomError("LOGIN_REQUIRED", "请先验证账号身份。", 401)
        return hashlib.blake2b(principal.encode(), key=self._secret, digest_size=32).digest()

    def _add(self, room, data, principal, player, now):
        identity = self._identity(principal)
        if identity in room.kicked:
            raise RoomError("REMOVED", "房主已将你移出本房间。", 403)
        for seat, m in room.members.items():
            if m.identity == identity:
                # 重验后取回原座位，保留本场快照，废弃旧页面令牌。
                m.token = secrets.token_urlsafe(32)
                room.configure(m, data.get("fallback") is True, now)
                return seat
        if room.practice and room.members:
            raise RoomError("PRIVATE", "测试房仅限创建者本人进入。", 403)
        if room.complete:
            raise RoomError("ROUND_COMPLETE", "本轮已经揭晓，请在下一轮加入。", 409)
        if len(room.members) >= SEATS:
            raise RoomError("ROOM_FULL", "房间已满 50 人。", 409)
        required = 1 + (PRACTICE_BOTS if room.practice else 0)
        if sum(len(r.members) for r in self._rooms.values()) + required > self._max_players:
            raise RoomError("CAPACITY", "当前在线人数已达上限。", 503)
        free = next(i for i in range(1, SEATS + 1) if i not in room.members)
        seat = _seat(data, free)
        if seat in room.members:
            raise RoomError("OCCUPIED", "这个座位已经有人了。", 409)
        room.members[seat] = _Member(identity, *_profile(player, self._allowed))
        room.configure(room.members[seat], data.get("fallback") is True, now)
        if room.practice:
            free_seats = (i for i in range(1, SEATS + 1) if i != seat)
            for i in range(PRACTICE_BOTS):
                room.members[next(free_seats)] = _Member(
                    b"", f"模拟御主{i + 1:02}", 145 + i, {}, token="", bot=True)
        return seat

    def call(self, action: str, data: dict, principal: str = "", player: dict | None = None):
        if not isinstance(action, str) or not isinstance(data, dict):
            raise RoomError("BAD_REQUEST", "请求格式无效。")
        with self._lock:
            now = self._now()
            self._expire(now)
            if action == "create":
                if type(data.get("autoAdvance", True)) is not bool:
                    raise RoomError("BAD_REQUEST", "请明确选择是否自动切换。")
                region = data.get("region", "CN")
                if region not in ("CN", "JP") or not self._order[region]:
                    raise RoomError("BAD_REGION", "请选择有五星图鉴的区服。")
                if len(self._rooms) >= self._max_rooms:
                    raise RoomError("CAPACITY", "房间数已达上限。", 503)
                while True:
                    code = "".join(secrets.choice(ALPHABET) for _ in range(8))
                    if code not in self._rooms:
                        break
                room = _Room(code, region, self._order[region], _seat(data, 1), now, now,
                             auto_advance=data.get("autoAdvance", True),
                             practice=data.get("practice") is True, bot_pools=self._bot_pools[region])
                seat = self._add(room, data, principal, player, now)
                self._rooms[code] = room
                return dict(room.state(seat, now), token=room.members[seat].token)

            code = data.get("code")
            room = self._rooms.get(code.strip().upper()) if isinstance(code, str) else None
            if not room:
                raise RoomError("NOT_FOUND", "邀请码有误或房间已过期。", 404)
            if action in ("watch", "join"):
                if room.phase == "ended":
                    raise RoomError("ENDED", "房间已经结束。", 409)
                if action == "watch":
                    # 凭邀请码只看展示台，不签发座位凭证，也不延长房间存活时间。
                    if room.practice:
                        raise RoomError("PRIVATE", "测试房仅限创建者本人进入。", 403)
                    return room.state(None, now)
                seat = self._add(room, data, principal, player, now)
                room.version += 1
                room.touched = now
                return dict(room.state(seat, now), token=room.members[seat].token)

            seat, member = _auth(room, data)
            if action == "replay":
                if seat != room.host:
                    raise RoomError("HOST_ONLY", "仅房主可以读取回放。", 403)
                # A download may finish after end. It must not extend the
                # room's lifetime or make any other ended action available.
                return room.replay(data.get("after", 0))
            if room.phase != "ended":
                room.touched = now
            if action == "state":
                return room.state(seat, now)
            if room.phase == "ended":
                raise RoomError("ENDED", "房间已经结束。", 409)
            if action == "mine":
                return {"player": dict(name=member.name, lv=member.lv,
                                       units={k: _unit(v) for k, v in member.units.items()})}
            if action in ("start", "next", "pace", "invite", "reveal", "end", "kick") and seat != room.host:
                raise RoomError("HOST_ONLY", "仅房主可以操作。", 403)
            if action in ("next", "pace", "invite", "reveal", "upload", "skip", "fallback"):
                if room.phase == "lobby" and action not in ("fallback", "pace"):
                    raise RoomError("NOT_PLAYING", "请等待房主开始。", 409)
                if type(data.get("round")) is not int or data["round"] != room.round:
                    raise RoomError("STALE_ROUND", "轮次已变化，请刷新当前从者。", 409)
                if action == "reveal" and room.phase != "grand":
                    raise RoomError("BAD_PHASE", "请在戴冠战中揭晓本席。", 409)
                if room.phase in ("invitation", "grand") and action in ("fallback", "pace", "invite"):
                    raise RoomError("BAD_PHASE", "邀请及冠位环节不可使用此操作。", 409)
                if room.phase == "invitation" and action != "next":
                    raise RoomError("BAD_PHASE", "请等待房主开启冠位环节。", 409)
                if action == "next" and room.phase == "grand" and not room.complete:
                    raise RoomError("WAITING", "请等待所有御主选择或跳过。", 409)

            if action == "leave":
                if seat == room.host:
                    raise RoomError("HOST_LEAVE", "房主请使用结束房间。", 409)
                room.remove(seat)
                room.version += 1
                return {"left": True, "code": room.code}
            if action == "pace":
                enabled = data.get("enabled")
                if type(enabled) is not bool:
                    raise RoomError("BAD_REQUEST", "请明确选择是否自动切换。")
                if room.auto_advance == enabled:
                    return room.state(seat, now)
                room.auto_advance = enabled
                room.reset_pace(now)
            elif action == "fallback":
                enabled = data.get("enabled")
                if type(enabled) is not bool:
                    raise RoomError("BAD_REQUEST", "请明确选择是否启用 3 秒自动上传。")
                if member.fallback == enabled:
                    return room.state(seat, now)
                room.configure(member, enabled, now)
            elif action == "kick":
                target = _seat(data)
                if target == seat or target not in room.members:
                    raise RoomError("BAD_TARGET", "请选择其他已入座的御主。")
                if "version" in data and data["version"] != room.version:
                    raise RoomError("STALE_STATE", "座位或状态已变化，请重新确认。", 409)
                if len(room.kicked) >= 1000:
                    raise RoomError("LIMIT", "本房间移除人数已达上限。", 409)
                removed = room.remove(target)
                if not removed.bot:
                    room.kicked.add(removed.identity)
            elif action == "seat":
                target = _seat(data)
                if target == seat:
                    return room.state(seat, now)
                if room.phase != "lobby":
                    raise RoomError("PLAYING", "开始后不能换座。", 409)
                if target in room.members:
                    raise RoomError("OCCUPIED", "这个座位已经有人了。", 409)
                room.members[target] = room.members.pop(seat)
                if seat == room.host:
                    room.host = target
                seat = target
            elif action == "start":
                if room.phase != "lobby":
                    raise RoomError("PLAYING", "房间已经开始。", 409)
                room.advance(now, self._allowed)
            elif action == "reveal":
                if room.complete:
                    return room.state(seat, now)
                # Close the current round atomically, including pending bot timers.
                for m in room.members.values():
                    if m.status == "waiting":
                        room.respond(m, skip=True)
                        m.forced_skip = True
            elif action in ("next", "end", "invite"):
                room.advance(now, self._allowed, end=action == "end", invite=action == "invite")
            elif action in ("upload", "skip"):
                if member.status != "waiting":
                    return room.state(seat, now)  # 重发不触发第二段动画
                choice = None
                if room.phase == "grand" and action == "upload":
                    choice = data.get("svtId")
                    if (not isinstance(choice, str) or choice not in member.units
                            or self._classes[choice] not in GRAND_CLASSES[room.grand_index - 1]):
                        raise RoomError("BAD_CHOICE", "请选择自己仓库中符合本轮职阶的从者。")
                room.respond(member, skip=action == "skip", choice=choice)
            else:
                raise RoomError("BAD_ACTION", "未知房间操作。")
            room.version += 1
            return room.state(seat, now)
