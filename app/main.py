import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import config
from .i18n import STRINGS
from .websocket.connection import Conn
from .websocket.events import Hub

BASE = Path(__file__).parent
hub = Hub()


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(hub.mgr.sweep_loop())
    yield
    task.cancel()


app = FastAPI(title="LOCO KING", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    # The page is rendered by Python: all UI text and layout data come from here.
    return templates.TemplateResponse(request, "index.html",
                                      {"strings": json.dumps(STRINGS, ensure_ascii=False),
                                       "reactions": config.REACTIONS})


@app.get("/healthz")
async def healthz():
    return {"ok": True, "rooms": len(hub.mgr.rooms)}


@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    await websocket.accept()
    conn = Conn(websocket)
    try:
        while True:
            await hub.handle(conn, await websocket.receive_text())
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await hub.disconnect(conn)
