# LOCO KING

Online Ludo for 2–4 players (or vs. computer). FastAPI + WebSockets backend; the page is rendered by Python (Jinja) and uses vanilla JS.

```
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Open http://localhost:8000 — create a room, share the code/link, play.

Tests (no extra packages): `python -m unittest discover -s tests -t .`

Layout: `app/game` rules engine + bot · `app/rooms` rooms, timers, chat · `app/websocket` message validation · `app/i18n.py` Arabic/English text · `app/static` css/js.
