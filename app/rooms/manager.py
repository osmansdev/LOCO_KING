"""Room lifecycle, game flow, timers and bots. Framework-independent."""
import asyncio
import time

from .. import config
from ..game.board import SEAT_COLORS, seats_for
from ..game.bot import choose_token
from ..game.engine import Game, IllegalAction
from ..services import session, validation
from .models import Player, Room


class RoomError(Exception):
    def __init__(self, code, msg=""):
        super().__init__(code)
        self.code, self.msg = code, msg


class RoomManager:
    def __init__(self):
        self.rooms: dict[str, Room] = {}
        self.index: dict[str, tuple] = {}   # token -> (room, player)

    # ------------------------------------------------------------------ views
    def _players_view(self, room):
        out = []
        host = room.host
        for i, p in enumerate(room.players):
            out.append({"name": p.name, "bot": p.bot, "ready": p.ready or p.bot,
                        "connected": p.connected or p.bot, "host": p is host,
                        "color": room.color_of(p), "seat": p.seat})
        return out

    def room_view(self, room, player):
        ps = room.players
        can_start = (len(ps) >= 2 and all(p.ready or p.bot for p in ps)
                     and all(p.connected for p in room.humans()))
        return {"t": "room", "code": room.code, "phase": room.phase,
                "you": ps.index(player) if player in ps else -1,
                "players": self._players_view(room), "can_start": can_start,
                "max": config.MAX_PLAYERS}

    def timer_view(self, room):
        if room.phase != "playing" or room.deadline is None:
            return None
        return {"seat": room.game.state.current,
                "left": max(0.0, round(room.deadline - time.time(), 1))}

    def state_view(self, room):
        st = room.game.snapshot()
        st["players"] = self._players_view(room)
        return st

    async def _send_all(self, room, fn):
        for p in room.humans():
            if p.conn is not None and p.connected:
                await p.conn.send(fn(p))

    async def broadcast_room(self, room):
        await self._send_all(room, lambda p: self.room_view(room, p))

    async def broadcast_update(self, room, events):
        msg = {"t": "update", "events": events, "state": self.state_view(room),
               "timer": self.timer_view(room)}
        await self._send_all(room, lambda p: msg)

    async def send_full_state(self, room, player):
        await player.conn.send({"t": "state", "state": self.state_view(room),
                                "timer": self.timer_view(room), "chat": room.chat[-50:],
                                "you_seat": player.seat})

    # -------------------------------------------------------------- join/leave
    def _bind(self, conn, room, player):
        player.conn, player.connected, player.left_at = conn, True, None
        conn.player, conn.room = player, room
        room.empty_since = None
        self.index[player.token] = (room, player)

    async def _joined(self, conn, room, player):
        await conn.send({"t": "joined", "token": player.token, "code": room.code,
                         "you": room.players.index(player)})

    async def create(self, conn, name, cpu=0):
        room = Room(code=session.new_code(self.rooms))
        self.rooms[room.code] = room
        host = Player(name=name, token=session.new_token())
        room.players.append(host)
        self._bind(conn, room, host)
        for i in range(cpu):
            self._add_bot(room)
        await self._joined(conn, room, host)
        if cpu:
            host.ready = True
            await self._start(room)
        else:
            await self.broadcast_room(room)

    async def join(self, conn, code, name):
        room = self.rooms.get(code)
        if room is None:
            raise RoomError("room_not_found")
        if room.phase != "lobby":
            raise RoomError("room_started")
        if len(room.players) >= config.MAX_PLAYERS:
            raise RoomError("room_full")
        p = Player(name=name, token=session.new_token())
        room.players.append(p)
        self._bind(conn, room, p)
        await self._joined(conn, room, p)
        await self.broadcast_room(room)

    async def reconnect(self, conn, token):
        hit = self.index.get(token) if isinstance(token, str) else None
        if hit is None:
            raise RoomError("session_expired")
        room, p = hit
        if p.conn is not None and p.conn is not conn:
            p.conn.player = p.conn.room = None
        self._bind(conn, room, p)
        await self._joined(conn, room, p)
        if room.phase == "lobby":
            await self.broadcast_room(room)
        else:
            await self.send_full_state(room, p)
            await self.broadcast_room(room)
            if room.phase == "playing" and room.game.state.current == p.seat:
                self._restart(room)

    async def disconnect(self, conn):
        p, room = conn.player, conn.room
        conn.player = conn.room = None
        if p is None or p.conn is not conn:
            return
        p.connected, p.conn, p.left_at = False, None, time.time()
        if room.phase == "playing" and room.game.state.current == p.seat:
            self._restart(room)
        await self.broadcast_room(room)

    async def leave(self, conn):
        p, room = conn.player, conn.room
        if p is None:
            return
        conn.player = conn.room = None
        p.conn, p.connected = None, False
        await self._remove(room, p)

    async def _remove(self, room, p):
        self.index.pop(p.token, None)
        if room.phase == "playing":
            p.bot, p.ready, p.conn, p.connected = True, True, None, True
        elif p in room.players:
            room.players.remove(p)
        if not room.humans():
            self._drop(room)
            return
        if room.phase == "playing":
            if room.game.state.current == p.seat:
                self._restart(room)
            await self._send_all(room, lambda _p: {"t": "update", "events": [],
                                                   "state": self.state_view(room),
                                                   "timer": self.timer_view(room)})
        await self.broadcast_room(room)

    def _drop(self, room):
        if room.task:
            room.task.cancel()
        for p in room.players:
            self.index.pop(p.token, None)
        self.rooms.pop(room.code, None)

    # ----------------------------------------------------------------- lobby
    def _add_bot(self, room):
        used = {p.name for p in room.players}
        name = next((n for n in config.BOT_NAMES if n not in used), "CPU")
        room.players.append(Player(name=name, token="", bot=True, ready=True, connected=True))

    async def set_ready(self, conn):
        room, p = self._ctx(conn, "lobby")
        p.ready = not p.ready
        await self.broadcast_room(room)

    async def add_bot(self, conn):
        room, p = self._ctx(conn, "lobby", host=True)
        if len(room.players) >= config.MAX_PLAYERS:
            raise RoomError("room_full")
        self._add_bot(room)
        await self.broadcast_room(room)

    async def remove_bot(self, conn):
        room, p = self._ctx(conn, "lobby", host=True)
        bot = next((b for b in reversed(room.players) if b.bot), None)
        if bot:
            room.players.remove(bot)
            await self.broadcast_room(room)

    async def kick_start(self, conn):
        room, p = self._ctx(conn, "lobby", host=True)
        await self._start(room)

    async def _start(self, room):
        ps = room.players
        if len(ps) < 2:
            raise RoomError("need_players")
        if not all(x.ready or x.bot for x in ps):
            raise RoomError("not_ready")
        seats = seats_for(len(ps))
        for p, s in zip(ps, seats):
            p.seat = s
        room.game = Game(len(ps))
        room.phase = "playing"
        self._arm(room)
        for p in room.humans():
            if p.conn is not None and p.connected:
                await self.send_full_state(room, p)
        await self.broadcast_room(room)
        self._restart(room)

    async def rematch(self, conn):
        room, p = self._ctx(conn, "finished")
        room.phase, room.game, room.deadline = "lobby", None, None
        for x in room.players:
            x.ready, x.seat = x.bot, -1
        await self.broadcast_room(room)

    # ------------------------------------------------------------------ game
    def _ctx(self, conn, phase=None, host=False):
        p, room = conn.player, conn.room
        if p is None or room is None:
            raise RoomError("no_session")
        if phase and room.phase != phase:
            raise RoomError("bad_phase")
        if host and room.host is not p:
            raise RoomError("host_only")
        return room, p

    async def roll(self, conn):
        room, p = self._ctx(conn, "playing")
        await self._act(room, lambda: room.game.roll(p.seat))

    async def move(self, conn, token):
        room, p = self._ctx(conn, "playing")
        await self._act(room, lambda: room.game.move(p.seat, token))

    async def _act(self, room, fn):
        try:
            events = fn()
        except IllegalAction as e:
            raise RoomError("illegal", str(e))
        self._cancel(room)
        await self._after(room, events)
        self._restart(room)

    async def _after(self, room, events):
        if room.game.state.phase == "finished":
            room.phase, room.deadline = "finished", None
        else:
            self._arm(room)
        await self.broadcast_update(room, events)
        if room.phase == "finished":
            await self.broadcast_room(room)

    def _arm(self, room):
        st = room.game.state
        p = room.by_seat(st.current)
        if p.bot:
            wait, room.deadline = config.BOT_DELAY, None
        elif not p.connected:
            wait, room.deadline = config.OFFLINE_DELAY, None
        else:
            wait = config.TURN_SECONDS
            room.deadline = time.time() + wait
        room.act_at = time.time() + wait

    def _cancel(self, room):
        if room.task and room.task is not asyncio.current_task():
            room.task.cancel()
        room.task = None

    def _restart(self, room):
        self._cancel(room)
        if room.phase == "playing":
            self._arm(room)
            room.task = asyncio.ensure_future(self._drive(room))

    async def _drive(self, room):
        try:
            while room.phase == "playing":
                await asyncio.sleep(max(0.0, room.act_at - time.time()))
                if room.phase != "playing":
                    return
                g, seat = room.game, room.game.state.current
                if g.state.phase == "roll":
                    events = g.roll(seat)
                else:
                    events = g.move(seat, choose_token(g))
                await self._after(room, events)
        except asyncio.CancelledError:
            raise

    # ------------------------------------------------------------------ chat
    async def chat(self, conn, text):
        room, p = self._ctx(conn)
        now = time.time()
        if now - p.last_chat < config.CHAT_INTERVAL:
            raise RoomError("slow_down")
        p.last_chat = now
        await self._chat_out(room, p, "text", text)

    async def react(self, conn, emoji):
        room, p = self._ctx(conn)
        if emoji not in config.REACTIONS:
            raise RoomError("bad_message")
        now = time.time()
        if now - p.last_chat < 0.3:
            raise RoomError("slow_down")
        p.last_chat = now
        await self._chat_out(room, p, "react", emoji)

    async def _chat_out(self, room, p, kind, text):
        msg = {"name": p.name, "color": room.color_of(p) if p in room.players else "",
               "kind": kind, "text": text, "ts": int(time.time())}
        room.chat.append(msg)
        del room.chat[:-100]
        await self._send_all(room, lambda _p: {"t": "chat", "msg": msg})

    async def nudge(self, conn):
        room, p = self._ctx(conn, "playing")
        cur = room.by_seat(room.game.state.current)
        now = time.time()
        if cur is None or cur.bot or cur is p or now - room.last_nudge < 10:
            raise RoomError("bad_message")
        room.last_nudge = now
        if cur.conn is not None:
            await cur.conn.send({"t": "nudge", "from": p.name})

    # ----------------------------------------------------------------- sweep
    async def sweep_once(self, now=None):
        now = now or time.time()
        for room in list(self.rooms.values()):
            if room.phase == "lobby":
                for p in list(room.players):
                    if not p.bot and not p.connected and p.left_at and now - p.left_at > config.LOBBY_GRACE:
                        await self._remove(room, p)
            if room.code not in self.rooms:
                continue
            if any(h.connected for h in room.humans()):
                room.empty_since = None
            else:
                room.empty_since = room.empty_since or now
                if now - room.empty_since > config.ROOM_TTL:
                    self._drop(room)

    async def sweep_loop(self):
        while True:
            await asyncio.sleep(30)
            await self.sweep_once()
