import asyncio
import json
import unittest

from app import config
from app.websocket.connection import Conn
from app.websocket.events import Hub


class FakeWS:
    def __init__(self):
        self.msgs = []

    async def send_text(self, s):
        self.msgs.append(json.loads(s))

    def last(self, t):
        return next((m for m in reversed(self.msgs) if m["t"] == t), None)


def client(hub):
    c = Conn(FakeWS())
    c.bucket.rate, c.bucket.burst, c.bucket.tokens = 1e6, 1e6, 1e6
    return c


async def send(hub, c, **kw):
    await hub.handle(c, json.dumps(kw))


class RoomTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        config.TURN_SECONDS = 0.02
        config.BOT_DELAY = 0.001
        config.OFFLINE_DELAY = 0.001
        self.hub = Hub()

    async def four(self):
        h = self.hub
        cs = [client(h) for _ in range(4)]
        await send(h, cs[0], t="create", name="A")
        code = cs[0].ws.last("joined")["code"]
        for c, n in zip(cs[1:], "BCD"):
            await send(h, c, t="join", code=code, name=n)
        return cs, code

    async def test_four_join_fifth_rejected_and_start(self):
        h = self.hub
        cs, code = await self.four()
        c5 = client(h)
        await send(h, c5, t="join", code=code.lower(), name="E")
        self.assertEqual(c5.ws.last("error")["code"], "room_full")
        await send(h, cs[0], t="start")
        self.assertEqual(cs[0].ws.last("error")["code"], "not_ready")
        for c in cs:
            await send(h, c, t="ready")
        await send(h, cs[1], t="start")
        self.assertEqual(cs[1].ws.last("error")["code"], "host_only")
        # stop timers from running during the check
        config.TURN_SECONDS = 999
        await send(h, cs[0], t="start")
        st = cs[0].ws.last("state")["state"]
        self.assertEqual(st["seats"], [0, 1, 2, 3])
        await send(h, cs[2], t="roll")
        self.assertEqual(cs[2].ws.last("error")["code"], "illegal")
        await send(h, cs[0], t="roll")
        up = cs[3].ws.last("update")
        self.assertEqual(up["events"][0]["type"], "rolled")
        self.assertEqual(cs[1].ws.last("update")["events"][0]["value"], up["events"][0]["value"])
        for r in list(h.mgr.rooms.values()):
            h.mgr._drop(r)

    async def test_wrong_code_never_creates_room(self):
        c = client(self.hub)
        await send(self.hub, c, t="join", code="ZZZZZ", name="X")
        self.assertEqual(c.ws.last("error")["code"], "room_not_found")
        await send(self.hub, c, t="join", code="bad", name="X")
        self.assertEqual(c.ws.last("error")["code"], "room_not_found")
        self.assertEqual(len(self.hub.mgr.rooms), 0)

    async def test_solo_vs_computer_finishes(self):
        c = client(self.hub)
        await send(self.hub, c, t="create", name="Me", cpu=3)
        for _ in range(400):
            await asyncio.sleep(0.05)
            if c.ws.last("update") and c.ws.last("update")["state"]["phase"] == "finished":
                break
        st = c.ws.last("update")["state"]
        self.assertEqual(st["phase"], "finished")
        self.assertIn(st["winner"], st["seats"])
        await send(self.hub, c, t="rematch")
        self.assertEqual(c.ws.last("room")["phase"], "lobby")

    async def test_two_players_vs_one_cpu(self):
        h = self.hub
        a, b = client(h), client(h)
        await send(h, a, t="create", name="A")
        code = a.ws.last("joined")["code"]
        await send(h, b, t="join", code=code, name="B")
        await send(h, a, t="add_bot")
        for c in (a, b):
            await send(h, c, t="ready")
        config.TURN_SECONDS = 999
        await send(h, a, t="start")
        self.assertEqual(a.ws.last("state")["state"]["seats"], [0, 1, 2])
        for r in list(h.mgr.rooms.values()):
            h.mgr._drop(r)

    async def test_reconnect_restores_state(self):
        h = self.hub
        config.TURN_SECONDS = 999
        a = client(h)
        await send(h, a, t="create", name="A", cpu=1)
        token = a.ws.last("joined")["token"]
        await h.disconnect(a)
        a2 = client(h)
        await send(h, a2, t="reconnect", token=token)
        self.assertIsNotNone(a2.ws.last("state"))
        self.assertEqual(a2.ws.last("state")["you_seat"], 0)
        bad = client(h)
        await send(h, bad, t="reconnect", token="nope")
        self.assertEqual(bad.ws.last("error")["code"], "session_expired")
        for r in list(h.mgr.rooms.values()):
            h.mgr._drop(r)

    async def test_chat_validation_and_spam(self):
        h = self.hub
        a = client(h)
        await send(h, a, t="create", name="A")
        await send(h, a, t="chat", text="x" * 500)
        self.assertEqual(len(a.ws.last("chat")["msg"]["text"]), config.MAX_CHAT_LEN)
        await send(h, a, t="chat", text="again")
        self.assertEqual(a.ws.last("error")["code"], "slow_down")
        await send(h, a, t="react", emoji="💩")
        self.assertEqual(a.ws.last("error")["code"], "bad_message")
        await send(h, a, t="chat", text=5)
        self.assertEqual(a.ws.last("error")["code"], "bad_message")

    async def test_bad_frames_and_rate_limit(self):
        h = self.hub
        c = Conn(FakeWS())
        await h.handle(c, "not json")
        self.assertEqual(c.ws.last("error")["code"], "bad_message")
        await h.handle(c, "x" * 5000)
        self.assertEqual(c.ws.last("error")["code"], "bad_message")
        for _ in range(40):
            await send(h, c, t="ping")
        self.assertEqual(c.ws.last("error")["code"], "rate")

    async def test_leave_in_game_becomes_bot(self):
        h = self.hub
        config.TURN_SECONDS = 999
        a, b = client(h), client(h)
        await send(h, a, t="create", name="A")
        code = a.ws.last("joined")["code"]
        await send(h, b, t="join", code=code, name="B")
        for c in (a, b):
            await send(h, c, t="ready")
        await send(h, a, t="start")
        await send(h, b, t="leave")
        room = h.mgr.rooms[code]
        self.assertTrue(room.players[1].bot)
        await send(h, a, t="leave")
        self.assertNotIn(code, h.mgr.rooms)


if __name__ == "__main__":
    unittest.main()
