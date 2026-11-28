"""Server-side dice using a cryptographically secure generator."""
import secrets


def roll() -> int:
    return secrets.randbelow(6) + 1
