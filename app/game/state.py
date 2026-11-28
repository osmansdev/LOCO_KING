from dataclasses import dataclass, field

from .board import HOME, SEAT_COLORS, TOKENS_PER_PLAYER


@dataclass
class GameState:
    seats: list[int]
    tokens: dict = field(default_factory=dict)
    current: int = 0
    phase: str = "roll"          # roll | move | finished
    dice: int = 0
    legal: list[int] = field(default_factory=list)
    six_streak: int = 0
    winner: int | None = None

    @classmethod
    def new(cls, seats: list[int]) -> "GameState":
        return cls(seats=list(seats),
                   tokens={s: [HOME] * TOKENS_PER_PLAYER for s in seats},
                   current=seats[0])

    def public(self) -> dict:
        return {
            "seats": self.seats,
            "colors": {s: SEAT_COLORS[s] for s in self.seats},
            "tokens": {str(s): t for s, t in self.tokens.items()},
            "current": self.current,
            "phase": self.phase,
            "dice": self.dice,
            "legal": self.legal,
            "winner": self.winner,
        }
