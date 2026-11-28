"""Authoritative Ludo engine. Every mutation is validated here."""
from . import dice as dice_mod
from .board import FINISHED, HOME, SEAT_COLORS, abs_pos, seats_for
from .rules import Rules, legal_tokens, target, victims
from .state import GameState


class IllegalAction(ValueError):
    pass


class Game:
    def __init__(self, n_players: int = 4, rules: Rules | None = None, dice_fn=None):
        self.rules = rules or Rules()
        self._dice = dice_fn or dice_mod.roll
        self.state = GameState.new(seats_for(n_players))

    # ---- helpers -------------------------------------------------------
    def _advance(self):
        s = self.state
        i = s.seats.index(s.current)
        s.current = s.seats[(i + 1) % len(s.seats)]
        s.phase, s.dice, s.legal, s.six_streak = "roll", 0, [], 0

    def _check_turn(self, seat: int, phase: str):
        s = self.state
        if s.phase == "finished":
            raise IllegalAction("game finished")
        if seat != s.current:
            raise IllegalAction("not your turn")
        if s.phase != phase:
            raise IllegalAction(f"expected phase {phase}, got {s.phase}")

    # ---- actions -------------------------------------------------------
    def roll(self, seat: int) -> list[dict]:
        self._check_turn(seat, "roll")
        s = self.state
        value = self._dice()
        s.dice = value
        s.six_streak = s.six_streak + 1 if value == 6 else 0
        events = [{"type": "rolled", "seat": seat, "value": value}]

        if self.rules.three_sixes_forfeit and s.six_streak >= 3:
            events.append({"type": "triple_six", "seat": seat})
            self._advance()
            events.append({"type": "turn", "seat": s.current})
            return events

        s.legal = legal_tokens(s.tokens[seat], value)
        if not s.legal:
            events.append({"type": "no_moves", "seat": seat})
            self._advance()
            events.append({"type": "turn", "seat": s.current})
        else:
            s.phase = "move"
        return events

    def move(self, seat: int, token: int) -> list[dict]:
        self._check_turn(seat, "move")
        s = self.state
        if token not in s.legal:
            raise IllegalAction("illegal token")

        old = s.tokens[seat][token]
        new = target(old, s.dice)
        path = [0] if old == HOME else list(range(old + 1, new + 1))
        s.tokens[seat][token] = new
        events = [{
            "type": "moved", "seat": seat, "token": token, "from": old,
            "to": new, "path": path, "left_home": old == HOME,
            "squares": [abs_pos(seat, p) for p in path],
        }]

        caught = victims(s.tokens, seat, new)
        for vseat, vtok in caught:
            s.tokens[vseat][vtok] = HOME
            events.append({"type": "captured", "by": seat, "victim": vseat,
                           "token": vtok,
                           "message": f"{SEAT_COLORS[seat].capitalize()} captured "
                                      f"{SEAT_COLORS[vseat].capitalize()}'s token!"})

        reached = new == FINISHED
        if reached:
            events.append({"type": "home_reached", "seat": seat, "token": token})

        if all(p == FINISHED for p in s.tokens[seat]):
            s.phase, s.winner, s.legal = "finished", seat, []
            events.append({"type": "win", "seat": seat})
            return events

        r = self.rules
        extra = ((s.dice == 6 and r.extra_on_six) or
                 (bool(caught) and r.extra_on_capture) or
                 (reached and r.extra_on_home))
        if extra:
            s.phase, s.legal = "roll", []
            events.append({"type": "extra_turn", "seat": seat})
        else:
            self._advance()
            events.append({"type": "turn", "seat": s.current})
        return events

    def snapshot(self) -> dict:
        return self.state.public()
