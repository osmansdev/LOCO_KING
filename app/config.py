"""Central settings (tweak here, tests override them)."""
TURN_SECONDS = 25          # human turn timer (auto-plays when it runs out)
BOT_DELAY = 1.1            # pause before a computer player acts
OFFLINE_DELAY = 3.0        # auto-play delay for a disconnected player
LOBBY_GRACE = 30.0         # seconds a disconnected lobby player is kept
ROOM_TTL = 900.0           # delete rooms with nobody connected for this long
CODE_LEN = 5
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MAX_PLAYERS = 4
MAX_CHAT_LEN = 200
CHAT_INTERVAL = 0.7
MAX_FRAME = 2048           # bytes accepted per WebSocket message
BOT_NAMES = ["Robo", "Nova", "Zeus"]
REACTIONS = ["😂", "😎", "😡", "🎉", "👏", "😭", "🔥", "❤️"]
