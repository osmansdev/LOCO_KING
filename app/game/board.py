"""Board geometry for classic 4-colour Ludo.

Token progress model (per token, relative to its owner's colour):
    -1        -> in the home yard
    0..50     -> on the shared 52-square loop (0 = own start square)
    51..55    -> in the private home lane (5 squares)
    56        -> finished (centre)
"""

TRACK_LEN = 52
SEAT_COLORS = ["red", "green", "yellow", "blue"]
START_OFFSET = [0, 13, 26, 39]
# Start squares + the four "star" squares are safe.
SAFE_ABS = frozenset({0, 8, 13, 21, 26, 34, 39, 47})

HOME = -1
LAST_TRACK = 50
LANE_START = 51
FINISHED = 56
TOKENS_PER_PLAYER = 4


def seats_for(n_players: int) -> list[int]:
    """Seats used for a match. 2 players sit opposite each other."""
    if n_players == 2:
        return [0, 2]
    if n_players == 3:
        return [0, 1, 2]
    if n_players == 4:
        return [0, 1, 2, 3]
    raise ValueError("Ludo supports 2, 3 or 4 players")


def abs_pos(seat: int, progress: int):
    """Absolute loop square (0..51) or None if not on the shared loop."""
    if progress < 0 or progress > LAST_TRACK:
        return None
    return (START_OFFSET[seat] + progress) % TRACK_LEN


def is_safe(square: int) -> bool:
    return square in SAFE_ABS
