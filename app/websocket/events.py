"""Message dispatcher: validates every incoming frame, then calls the manager."""
import json

from .. import config
from ..rooms.manager import RoomError, RoomManager
from ..services import validation as v

ERRORS = {
    "room_not_found": "Room not found or incorrect code",
    "room_full": "The room is full",
    "room_started": "The match has already started",
    "session_expired": "Session expired",
    "need_players": "At least 2 players are needed",
    "not_ready": "Everyone must be ready",
    "host_only": "Only the host can do this",
    "bad_phase": "Not allowed right now",
    "no_session": "Join a room first",
    "slow_down": "Slow down",
    "bad_message": "Invalid message",
    "illegal": "Illegal move",
    "rate": "Too many actions",
}


class Hub:
    def __init__(self, manager: RoomManager | None = None):
        self.mgr = manager or RoomManager()

    async def handle(self, conn, raw):
        if isinstance(raw, str) and len(raw.encode("utf-8")) > config.MAX_FRAME:
            return await self._err(conn, "bad_message")
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return await self._err(conn, "bad_message")
        if not isinstance(data, dict) or not isinstance(data.get("t"), str):
            return await self._err(conn, "bad_message")
        if not conn.bucket.take():
            return await self._err(conn, "rate")
        try:
            await self._dispatch(conn, data["t"], data)
        except RoomError as e:
            await self._err(conn, e.code, e.msg)

    async def _dispatch(self, conn, t, d):
        m = self.mgr
        if t == "ping":
            return await conn.send({"t": "pong"})
        if t in ("create", "join"):
            if conn.player is not None:
                await m.leave(conn)
            name = v.clean_name(d.get("name"))
            if name is None:
                raise RoomError("bad_message", "Enter a nickname")
            if t == "join":
                code = v.clean_code(d.get("code"))
                if code is None:
                    raise RoomError("room_not_found")
                return await m.join(conn, code, name)
            cpu = v.clean_int(d.get("cpu", 0), 0, 3)
            if cpu is None:
                raise RoomError("bad_message")
            return await m.create(conn, name, cpu)
        if t == "reconnect":
            return await m.reconnect(conn, d.get("token"))
        actions = {
            "ready": lambda: m.set_ready(conn),
            "add_bot": lambda: m.add_bot(conn),
            "remove_bot": lambda: m.remove_bot(conn),
            "start": lambda: m.kick_start(conn),
            "roll": lambda: m.roll(conn),
            "rematch": lambda: m.rematch(conn),
            "leave": lambda: m.leave(conn),
            "nudge": lambda: m.nudge(conn),
        }
        if t in actions:
            await actions[t]()
            if t == "leave":
                await conn.send({"t": "left"})
            return
        if t == "move":
            tok = v.clean_int(d.get("token"), 0, 3)
            if tok is None:
                raise RoomError("bad_message")
            return await m.move(conn, tok)
        if t == "chat":
            text = v.clean_text(d.get("text"))
            if text is None:
                raise RoomError("bad_message")
            return await m.chat(conn, text)
        if t == "react":
            return await m.react(conn, d.get("emoji"))
        raise RoomError("bad_message")

    async def _err(self, conn, code, msg=""):
        await conn.send({"t": "error", "code": code, "msg": msg or ERRORS.get(code, code)})

    async def disconnect(self, conn):
        await self.mgr.disconnect(conn)
