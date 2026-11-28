import secrets

from .. import config


def new_token() -> str:
    return secrets.token_urlsafe(24)


def new_code(existing) -> str:
    while True:
        code = "".join(secrets.choice(config.CODE_ALPHABET) for _ in range(config.CODE_LEN))
        if code not in existing:
            return code
