import json
import time


class Bucket:
    """Token bucket rate limiter."""

    def __init__(self, rate: float, burst: float):
        self.rate, self.burst = rate, burst
        self.tokens, self.t = burst, time.monotonic()

    def take(self, cost: float = 1.0) -> bool:
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.t) * self.rate)
        self.t = now
        if self.tokens >= cost:
            self.tokens -= cost
            return True
        return False


class Conn:
    """One WebSocket client. `ws` needs an async send_text()."""

    def __init__(self, ws):
        self.ws = ws
        self.player = None
        self.room = None
        self.bucket = Bucket(rate=8, burst=16)

    async def send(self, msg: dict):
        try:
            await self.ws.send_text(json.dumps(msg, ensure_ascii=False, separators=(",", ":")))
        except Exception:
            pass
