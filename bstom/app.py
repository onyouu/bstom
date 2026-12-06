import asyncio
import hashlib
import hmac
import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import APP_REVISION, Settings
from .engine import Session
from .llm import CallGate, make_provider, MockLLM

settings = Settings()
gate = CallGate(settings)
mock = MockLLM(settings)
live = make_provider(settings, gate)
sessions: dict[str, Session] = {}
owners: dict[str, str] = {}  # session id -> "local" or a share visitor id
shared_tables = 0
session_creation_lock = asyncio.Lock()
STATIC = Path(__file__).resolve().parent.parent / "static"
WORKSPACE_ID = hashlib.sha256(str(STATIC.parent).casefold().encode("utf-8")).hexdigest()[:16]


@asynccontextmanager
async def lifespan(app):
    yield
    await asyncio.gather(*(session.end("server_shutdown") for session in sessions.values()))
    await live.close()


app = FastAPI(title="Bstom Conversation Engine", lifespan=lifespan)
# Tunnel hosts pass this check but still meet the share-code gate in origin_guard.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver", "*.trycloudflare.com",
                   "*.ngrok-free.app", "*.ngrok-free.dev", "*.ngrok.app"])
app.mount("/static", StaticFiles(directory=STATIC), name="static")
# Compress text responses (bundle, styles, JSON); the share link goes through a slow tunnel.
app.add_middleware(GZipMiddleware, minimum_size=1024)


def same_origin(origin, host):
    if not origin:
        return True  # local CLI clients have no Origin header
    parsed = urlparse(origin)
    return parsed.scheme in ("http", "https") and parsed.netloc == host


LOCAL_HOSTS = {"127.0.0.1", "localhost", "testserver"}
SHARE_COOKIE = "bstom_share"


def share_sign(visitor):
    return hmac.new(settings.share_code.encode(), visitor.encode(), hashlib.sha256).hexdigest()


def visitor_of(conn):
    """"local" on this PC, a visitor id for a friend who entered the share code, otherwise None."""
    if (conn.headers.get("host") or "").rsplit(":", 1)[0] in LOCAL_HOSTS:
        return "local"
    if not settings.share_code:
        return None
    visitor, _, signature = conn.cookies.get(SHARE_COOKIE, "").partition(".")
    return visitor if visitor and hmac.compare_digest(signature, share_sign(visitor)) else None


@app.middleware("http")
async def origin_guard(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS") and not same_origin(request.headers.get("origin"), request.headers.get("host")):
        return JSONResponse({"detail": "origin_denied"}, status_code=403)
    request.state.visitor = visitor_of(request)
    if request.state.visitor is None and request.url.path != "/share":
        if not settings.share_code:
            return JSONResponse({"detail": "sharing_off"}, status_code=403)
        if request.method == "GET" and not request.url.path.startswith(("/api/", "/static/")):
            return RedirectResponse("/share", status_code=303)
        return JSONResponse({"detail": "share_code_required"}, status_code=401)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/static/"):
        # Versioned bundles (?v=) never change under the same URL; images and fonts change rarely.
        # "private": these sit behind the share gate, so only the visitor's own browser keeps them.
        response.headers["Cache-Control"] = ("private, max-age=31536000, immutable" if "v=" in request.url.query
                                             else "private, max-age=86400")
    else:
        response.headers["Cache-Control"] = "no-store"  # pages and API answers stay fresh
    response.headers["Content-Security-Policy"] = "default-src 'self'; connect-src 'self' ws: wss:; img-src 'self' blob: data:; style-src 'self'; script-src 'self' 'wasm-unsafe-eval'; frame-ancestors 'none'"
    return response


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html")


SHARE_PAGE = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BSTOM</title></head><body><main><h1>BSTOM</h1><p>{message}</p>
<form method="post" action="/share"><label>입장 코드 <input name="code" autocomplete="off" autofocus required></label>
<button type="submit">들어가기</button></form></main></body></html>"""


@app.get("/share")
async def share_page():
    return HTMLResponse(SHARE_PAGE.format(message="받은 입장 코드를 입력해 주세요."))


@app.post("/share")
async def share_login(request: Request):
    code = parse_qs((await request.body()).decode("utf-8", "replace")).get("code", [""])[0].strip()
    if not settings.share_code or not hmac.compare_digest(code.encode(), settings.share_code.encode()):
        return HTMLResponse(SHARE_PAGE.format(message="코드가 맞지 않아요. 다시 확인해 주세요."), status_code=403)
    visitor = secrets.token_hex(8)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(SHARE_COOKIE, f"{visitor}.{share_sign(visitor)}", max_age=7 * 24 * 3600,
                        httponly=True, secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https",
                        samesite="lax")
    return response


def visitor(request: Request):
    return request.state.visitor


@app.post("/api/sessions/{session_id}/continue")
async def continue_conversation(session_id: str, request: Request):
    session = get_session(session_id, visitor(request))
    await session.continue_conversation()
    return session.snapshot()


@app.get("/api/config")
async def config():
    return {"name": "Bstom", "default_mode": settings.bstom_mode,
            "workspace_id": WORKSPACE_ID, "revision": APP_REVISION, "ui_version": "0.4.0",
            "live_available": settings.live_available, "model": settings.llm_model,
            "provider": settings.llm_provider,
            "decision_provider": settings.decision_provider,
            "decision_model": ({"openrouter": settings.jev_openrouter_model,
                                "openrouter_jev": settings.jev_openrouter_decisions_model}.get(settings.jev_backend, settings.jev_model))
            if settings.decision_provider == "jev" else settings.llm_model,
            "provider_name": settings.provider_name,
            "provider_wait": gate.wait_status(),
            "limits": {"calls": settings.session_max_calls, "messages": settings.session_max_messages,
                       "seconds": settings.session_max_seconds, "rpm": settings.api_requests_per_minute}}


class NewSession(BaseModel):
    topic: str = Field(min_length=1, max_length=500)
    mode: Literal["mock", "compatible"] = "mock"
    agent_ids: list[Literal["naru", "sol", "mio"]] = Field(default_factory=lambda: ["naru", "sol", "mio"], min_length=1, max_length=3)
    theme: Literal["mint", "purple", "peach"] = "mint"
    replace_active: bool = False
    conversation_style: Literal["free", "focused"] = "focused"
    goal: str = Field(default="", max_length=500)
    drift: Literal["deep", "balanced", "wild"] = "balanced"


class UserInput(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class TopicUpdate(BaseModel):
    topic: str = Field(min_length=1, max_length=500)


def owns(session_id, who):
    """This PC sees every table; a share visitor sees only the tables they opened."""
    return who == "local" or owners.get(session_id) == who


def get_session(session_id, who="local"):
    if session_id not in sessions or not owns(session_id, who):
        raise HTTPException(404, "session_not_found")
    return sessions[session_id]


@app.post("/api/sessions", status_code=201)
async def create_session(body: NewSession, request: Request):
    global shared_tables
    who = visitor(request)
    if not body.topic.strip():
        raise HTTPException(422, "topic_required")
    if body.mode == "compatible" and not settings.live_available:
        raise HTTPException(400, "api_key_not_configured")
    # The local UI explicitly replaces its table. Serialize cancellation and creation
    # so simultaneous submissions from different tabs cannot leave competing loops.
    if who != "local" and shared_tables >= settings.share_max_tables:
        raise HTTPException(429, "share_limit")
    async with session_creation_lock:
        # Replacing a table only ends the caller's own tables, so a friend and this PC never cut each other off.
        active = [s for key, s in sessions.items() if s.status != "ended" and owners.get(key, "local") == who]
        if body.replace_active:
            await asyncio.gather(*(s.end("new_topic") for s in active))
        elif sum(s.status != "ended" for s in sessions.values()) >= 4:
            raise HTTPException(429, "active_session_limit")
        for key in list(sessions):
            if len(sessions) < 20:
                break
            if sessions[key].status == "ended":
                del sessions[key]
                owners.pop(key, None)
        session = Session(body.topic.strip(), live if body.mode == "compatible" else mock, settings, body.mode,
                          agent_ids=list(dict.fromkeys(body.agent_ids)), theme=body.theme,
                          conversation_style=body.conversation_style, goal=body.goal, drift=body.drift)
        sessions[session.id] = session
        owners[session.id] = who
        shared_tables += who != "local"
        if who != "local":  # saved with the record, so share-link tables stay findable after a restart
            session.source, session.visitor = "share", who
        await session.start(wait_for_user=True)
        return session.snapshot()


@app.get("/api/sessions")
async def list_sessions(request: Request):
    who = visitor(request)
    items = {key: {"id": key, "topic": value.topic, "status": value.status, "mode": value.mode,
                   "updated_at": value.events[-1]["timestamp"] if value.events else 0}
             for key, value in sessions.items() if owns(key, who)}
    if who != "local":  # saved records in data/ stay private to this PC
        return sorted(items.values(), key=lambda item: item["updated_at"], reverse=True)
    for path in Path(settings.data_dir).glob("*.json"):
        if path.stem in items:
            continue
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            items[path.stem] = {"id": saved["id"], "topic": saved["topic"], "status": "archived", "mode": saved["mode"],
                                "updated_at": path.stat().st_mtime}
        except (ValueError, KeyError, OSError):
            continue
    return sorted(items.values(), key=lambda item: item["updated_at"], reverse=True)


@app.get("/api/sessions/{session_id}")
async def history(session_id: str, request: Request):
    if session_id in sessions or visitor(request) != "local":
        return get_session(session_id, visitor(request)).snapshot()
    # UUID validation avoids path traversal for archived files.
    from uuid import UUID
    try:
        UUID(session_id)
    except ValueError:
        raise HTTPException(404, "session_not_found")
    path = Path(settings.data_dir) / f"{session_id}.json"
    if not path.exists():
        raise HTTPException(404, "session_not_found")
    saved = json.loads(path.read_text(encoding="utf-8"))
    saved["status"] = "archived"
    return saved


@app.post("/api/sessions/{session_id}/message")
async def user_message(session_id: str, body: UserInput, request: Request):
    if not body.text.strip():
        raise HTTPException(422, "message_required")
    try:
        await get_session(session_id, visitor(request)).user_message(body.text.strip())
    except ValueError:
        raise HTTPException(409, "session_ended")
    return {"ok": True}


@app.patch("/api/sessions/{session_id}")
async def update_topic(session_id: str, body: TopicUpdate, request: Request):
    if not body.topic.strip():
        raise HTTPException(422, "topic_required")
    session = get_session(session_id, visitor(request))
    try:
        await session.update_topic(body.topic.strip())
    except ValueError:
        raise HTTPException(409, "session_ended")
    return session.snapshot()


@app.post("/api/sessions/{session_id}/result")
async def result(session_id: str, request: Request):
    """The user's take-away for this table; assembled once per new line, never adds dialogue."""
    if session_id in sessions or visitor(request) != "local":
        return await get_session(session_id, visitor(request)).assemble_result()
    saved = await history(session_id, request)
    if saved.get("outcome"):
        return saved["outcome"]
    from .outcome import Ledger, fallback_outcome
    lines = [{"speaker": m["speaker"], "name": m["name"], "text": m["text"]} for m in saved.get("messages", []) if m.get("text")]
    return fallback_outcome(Ledger(lines, topic=saved.get("topic", "")), saved.get("end_reason") or "archived")


@app.get("/api/sessions/{session_id}/map")
async def mind_map(session_id: str, request: Request):
    """The mind-map tab's tree: computed from the saved lines with the ledger's links, no model call."""
    if session_id in sessions or visitor(request) != "local":
        session = get_session(session_id, visitor(request))
        topic, messages = session.topic, [m.public() for m in session.messages]
    else:
        saved = await history(session_id, request)
        topic, messages = saved.get("topic", ""), saved.get("messages", [])
    from .outcome import Ledger, idea_map
    lines = [{"id": m.get("id"), "speaker": m["speaker"], "name": m.get("name", ""), "text": m.get("text", "")}
             for m in messages if m.get("text")]
    return idea_map(Ledger(lines, topic=topic), topic)


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str, request: Request):
    """The user removes a table from their list. Its saved record moves to data/trash/, never erased."""
    who = visitor(request)
    if session_id in sessions:
        session = get_session(session_id, who)
        if session.status != "ended":
            await session.end("deleted")
        task = getattr(session, "outcome_task", None)
        if task and not task.done():
            task.cancel()
        del sessions[session_id]
        owners.pop(session_id, None)
    elif who != "local":
        raise HTTPException(404, "session_not_found")
    if who == "local":
        from uuid import UUID
        try:
            UUID(session_id)
        except ValueError:
            raise HTTPException(404, "session_not_found")
        directory = Path(settings.data_dir)
        trash = directory / "trash"
        for suffix in (".json", ".jsonl"):
            path = directory / f"{session_id}{suffix}"
            if path.exists():
                trash.mkdir(exist_ok=True)
                path.replace(trash / path.name)
    return {"ok": True}


@app.post("/api/sessions/{session_id}/{action}")
async def action(session_id: str, action: Literal["pause", "resume", "end"], request: Request):
    session = get_session(session_id, visitor(request))
    await getattr(session, action)()
    return session.snapshot()


@app.websocket("/ws/{session_id}")
async def websocket(websocket: WebSocket, session_id: str):
    if not same_origin(websocket.headers.get("origin"), websocket.headers.get("host")):
        await websocket.close(code=1008)
        return
    who = visitor_of(websocket)
    session = sessions.get(session_id) if who and owns(session_id, who) else None
    if not session:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    queue = asyncio.Queue(maxsize=256)
    session.subscribers.add(queue)
    if session.auto_paused:  # it only stopped because nobody was watching; a user pause stays paused
        await session.resume()
    # Subscribe before snapshot; the UI ignores seq <= snapshot.seq.
    await websocket.send_json({"type": "snapshot", "session_id": session.id, "agent_id": None,
                               "timestamp": __import__("time").time(), "seq": session.seq, "data": session.snapshot()})

    async def send():
        while True:
            event = await queue.get()
            if event is None:
                await websocket.close(code=1013)
                return
            await websocket.send_json(event)

    async def receive():
        # Commands use REST; receive watches disconnects, even when no agents are speaking.
        while True:
            await websocket.receive_text()

    sender, receiver = asyncio.create_task(send()), asyncio.create_task(receive())
    try:
        done, pending = await asyncio.wait([sender, receiver], return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        await asyncio.gather(*done, *pending, return_exceptions=True)
    except WebSocketDisconnect:
        pass
    finally:
        session.subscribers.discard(queue)
        sender.cancel()
        receiver.cancel()
        await asyncio.gather(sender, receiver, return_exceptions=True)
