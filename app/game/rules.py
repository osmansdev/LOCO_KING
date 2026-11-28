"""Pure rule functions (no state)."""
from dataclasses import dataclass

from .board import FINISHED, HOME, abs_pos, is_safe


@dataclass(frozen=True)
class Rules:
    extra_on_six: bool = True
    extra_on_capture: bool = True
    extra_on_home: bool = True
    three_sixes_forfeit: bool = True


def can_move(progress: int, dice: int) -> bool:
    if progress == HOME:
        return dice == 6
    return progress + dice <= FINISHED


def target(progress: int, dice: int) -> int:
    return 0 if progress == HOME else progress + dice


def legal_tokens(tokens: list[int], dice: int) -> list[int]:
    return [i for i, p in enumerate(tokens) if can_move(p, dice)]


def victims(all_tokens: dict, seat: int, new_progress: int) -> list[tuple[int, int]]:
    """Opponent tokens (seat, index) captured by landing on new_progress."""
    square = abs_pos(seat, new_progress)
    if square is None or is_safe(square):
        return []
    found = []
    for other, toks in all_tokens.items():
        if other == seat:
            continue
        for i, p in enumerate(toks):
            if abs_pos(other, p) == square:
                found.append((other, i))
    return found
