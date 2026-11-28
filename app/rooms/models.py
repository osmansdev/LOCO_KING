import time
from dataclasses import dataclass, field

from ..game.board import SEAT_COLORS, seats_for
from ..game.engine import Game


@dataclass
class Player:
    name: str
    token: str
    bot: bool = False
    ready: bool = False
    connected: bool = False
    conn: object = None
    seat: int = -1
    last_chat: float = 0.0
    left_at: float | None = None


@dataclass
class Room:
    code: str
    players: list = field(default_factory=list)
    phase: str = "lobby"            # lobby | playing | finished
    game: Game | None = None
    chat: list = field(default_factory=list)
    task: object = None
    act_at: float = 0.0
    deadline: float | None = None
    last_nudge: float = 0.0
    empty_since: float | None = None

    @property
    def host(self):
        return next((p for p in self.players if not p.bot), None)

    def by_seat(self, seat):
        return next((p for p in self.players if p.seat == seat), None)

    def humans(self):
        return [p for p in self.players if not p.bot]

    def preview_seat(self, i):
        return seats_for(max(2, len(self.players)))[i]

    def color_of(self, p):
        seat = p.seat if self.phase != "lobby" else self.preview_seat(self.players.index(p))
        return SEAT_COLORS[seat]
