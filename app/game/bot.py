"""Computer player: deterministic priority-based token choice."""
from .board import FINISHED, HOME, LANE_START, abs_pos, is_safe
from .rules import target, victims


def choose_token(game) -> int:
    s = game.state
    seat, dice = s.current, s.dice
    best, best_score = s.legal[0], -1
    for i in s.legal:
        old = s.tokens[seat][i]
        new = target(old, dice)
        score = new  # prefer advancing the leading token
        if victims(s.tokens, seat, new):
            score += 1000
        if new == FINISHED:
            score += 800
        elif new >= LANE_START:
            score += 300
        if old == HOME:
            score += 500
        sq = abs_pos(seat, new)
        if sq is not None and is_safe(sq):
            score += 200
        if score > best_score:
            best, best_score = i, score
    return best
