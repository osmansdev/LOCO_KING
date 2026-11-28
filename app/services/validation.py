import re

from .. import config

_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def clean_name(v):
    if not isinstance(v, str):
        return None
    v = " ".join(_CTRL.sub(" ", v).split())
    return v[:16] if v else None


def clean_text(v, maxlen=config.MAX_CHAT_LEN):
    if not isinstance(v, str):
        return None
    v = " ".join(_CTRL.sub(" ", v).split())
    return v[:maxlen] if v else None


def clean_code(v):
    if not isinstance(v, str):
        return None
    v = re.sub(r"[^A-Za-z0-9]", "", v).upper()
    return v if len(v) == config.CODE_LEN else None


def clean_int(v, lo, hi):
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return v if lo <= v <= hi else None
