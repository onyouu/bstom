import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path
from typing import Literal
from uuid import uuid4
from urllib.parse import parse_qs, urlparse

import httpx

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .accounts import AccountBook, LoginError, PendingLogins, google_person, google_url, space_of
from .agentdoor import MAX_SAYS, MAX_TALKING, MAX_WAIT, NOTICE, DoorCap, state_of, view_of
from .config import APP_REVISION, Settings
from .credits import CreditBook, Wallet
from .spendcap import SpendCap
from .engine import Session
from .guard import Limiter, address_of
from .llm import CallGate, make_provider, MockLLM

settings = Settings()
gate = CallGate(settings)
mock = MockLLM(settings)
live = make_provider(settings, gate)
sessions: dict[str, Session] = {}
owners: dict[str, str] = {}  # session id -> "local" or a share visitor id
# Share visitor id (one per phone or PC browser, kept in a cookie) -> visit counts for the developer view.
# Counts, device label and name are saved in data/meta/visitors.json; the IP address stays in memory only.
visitors: dict[str, dict] = {}
MAX_VISITORS = 5000
VISIT_GAP = 30 * 60  # coming back after this long counts as a new visit
COOKIE_DAYS = 365  # how long a phone or PC is remembered without a login
shared_tables = 0
session_creation_lock = asyncio.Lock()
STATIC = Path(__file__).resolve().parent.parent / "static"
WORKSPACE_ID = hashlib.sha256(str(STATIC.parent).casefold().encode("utf-8")).hexdigest()[:16]


def visitors_path():
    return Path(settings.data_dir) / "meta" / "visitors.json"


def load_visitors():
    try:
        saved = json.loads(visitors_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    visitors.clear()
    if isinstance(saved, dict):
        visitors.update({key: value for key, value in saved.items() if isinstance(value, dict) and "last_seen" in value})


def save_visitors():
    path = visitors_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Only browsers that came back with their cookie are kept; one-shot requests never reach the disk.
        keep = {key: {k: v for k, v in value.items() if k != "ip"} for key, value in visitors.items() if value.get("real")}
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)
    except OSError:
        pass


@asynccontextmanager
async def lifespan(app):
    load_visitors()
    yield
    save_visitors()
    await asyncio.gather(*(session.end("server_shutdown") for session in sessions.values()))
    await live.close()


# No /docs or /openapi.json: visitors do not need a list of every address, developer ones included.
app = FastAPI(title="Bstom Conversation Engine", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
limiter = Limiter()
MAX_BODY = 64 * 1024  # bytes; the longest thing anyone sends is a 2000-letter message
MAX_VIEWERS = 20      # live connections to one table
# Configured public and tunnel hosts still meet the share-code gate in origin_guard.
allowed_hosts = ["127.0.0.1", "localhost", "testserver", "*.trycloudflare.com",
                 "*.ngrok-free.app", "*.ngrok-free.dev", "*.ngrok.app"]
if settings.public_host:
    allowed_hosts.append(settings.public_host)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
# Compress text responses (bundle, styles, JSON); the share link goes through a slow tunnel.
app.add_middleware(GZipMiddleware, minimum_size=1024)


def same_origin(origin, host):
    if not origin:
        return True  # local CLI clients have no Origin header
    parsed = urlparse(origin)
    return parsed.scheme in ("http", "https") and parsed.netloc == host


PUBLIC_PAGES = {"/privacy", "/static/privacy.css"}
LOCAL_HOSTS = {"127.0.0.1", "localhost", "testserver"}
# "local" also needs the connection itself to come from this machine. The Host header alone is set by the client, so
# behind a published port (Docker, a LAN server) anyone could send "Host: localhost". "testclient" is the test client.
LOOPBACK_CLIENTS = {"127.0.0.1", "::1", "testclient"}
SHARE_COOKIE = "bstom_share"


# Visitor ids are only ever issued as secrets.token_hex(8); "local" (this PC) can never come from a cookie.
VISITOR_ID = re.compile(r"[0-9a-f]{16}")
visitor_keys: dict[str, bytes] = {}


def visitor_key():
    """The key that signs visitor cookies. It is never the share code: friends are given that code, and
    whoever holds the signing key can mint any visitor. VISITOR_KEY when set, otherwise a random key kept in
    <data_dir>/meta/visitor_key (owner-only) so remembered phones and PCs survive a restart."""
    if settings.visitor_key:
        return settings.visitor_key.encode()
    path = Path(settings.data_dir) / "meta" / "visitor_key"
    key = visitor_keys.get(str(path))
    if key is None:
        try:
            key = bytes.fromhex(path.read_text(encoding="ascii").strip())
            if len(key) < 32:
                raise ValueError("visitor key too short")
        except (OSError, ValueError):
            key = secrets.token_bytes(32)
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                temp = path.with_suffix(".tmp")
                handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(handle, "w", encoding="ascii") as out:
                    out.write(key.hex())
                temp.replace(path)
            except OSError:
                pass  # this run still signs consistently; cookies just will not outlive a restart
        visitor_keys[str(path)] = key
    return key


def share_sign(visitor, key=None):
    return hmac.new(key or visitor_key(), visitor.encode(), hashlib.sha256).hexdigest()


def cookie_visitor(conn):
    """(visitor id, whether the cookie should be re-signed) from the visitor cookie, or (None, False)."""
    visitor, _, signature = conn.cookies.get(SHARE_COOKIE, "").partition(".")
    if not VISITOR_ID.fullmatch(visitor) or not signature.isascii():
        return None, False
    if hmac.compare_digest(signature.encode(), share_sign(visitor).encode()):
        return visitor, False
    # Cookies issued before 2026-12-15 were signed with the share code. They still name a real phone or PC,
    # so they are accepted once and re-signed; the id check above keeps "local" out of reach either way.
    if settings.share_code and hmac.compare_digest(signature.encode(),
                                                   share_sign(visitor, settings.share_code.encode()).encode()):
        return visitor, True
    return None, False


def give_visitor_cookie(response, request, visitor):
    response.set_cookie(SHARE_COOKIE, f"{visitor}.{share_sign(visitor)}", max_age=COOKIE_DAYS * 24 * 3600,
                        httponly=True, secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https",
                        samesite="lax")


def visitor_of(conn):
    """"local" on this PC, a visitor id for a friend who entered the share code (or any visitor of an open server), otherwise None."""
    client = conn.client.host if conn.client else ""
    if (conn.headers.get("host") or "").rsplit(":", 1)[0] in LOCAL_HOSTS and client in LOOPBACK_CLIENTS:
        return "local"
    if not settings.share_code and not settings.share_open:
        return None
    return cookie_visitor(conn)[0]


def device_of(agent):
    """A short "OS · browser" label from a User-Agent header."""
    systems = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"),
               ("Macintosh", "Mac"), ("CrOS", "Chromebook"), ("Linux", "Linux"))
    browsers = (("SamsungBrowser", "삼성 인터넷"), ("Whale", "웨일"), ("Edg", "Edge"), ("OPR", "Opera"),
                ("Firefox", "Firefox"), ("CriOS", "Chrome"), ("Chrome", "Chrome"), ("Safari", "Safari"))
    system = next((label for key, label in systems if key in agent), "")
    browser = next((label for key, label in browsers if key in agent), "")
    return " · ".join(part for part in (system, browser) if part) or (agent[:40] or "알 수 없음")


def korea_day(timestamp):
    return time.strftime("%Y-%m-%d", time.gmtime(timestamp + 9 * 3600))


def is_developer_conn(conn):
    """Whether this browser is signed in with Google as the operator (DEV_EMAIL). Names and keys do not count. An old
    cookie signed with the share code does not either: friends know that code."""
    who, old_signature = cookie_visitor(conn)
    if not settings.dev_email.strip() or not who or old_signature:
        return False
    _, mine = account_book().of_visitor(who)
    return bool(mine) and mine.get("email", "").strip().casefold() == settings.dev_email.strip().casefold()


def note_visitor(conn, who, newcomer=False):
    """Count visits per remembered phone or PC. Returns True when a new visit starts (the cookie is then renewed).

    A brand-new id only counts once its browser sends the cookie back, so one-shot scanners never become visitors."""
    ip = conn.client.host if conn.client else ""
    # The proxy passes each visitor's real address; a loopback one is the server checking itself.
    if who in (None, "local") or ip.startswith("127.") or ip == "::1":
        return False
    now, changed, started = time.time(), False, False
    day = korea_day(now)
    seen = visitors.get(who)
    if seen is None:
        if len(visitors) >= MAX_VISITORS:  # forget whoever has been away longest
            visitors.pop(min(visitors, key=lambda key: visitors[key]["last_seen"]))
        seen = visitors[who] = {"first_seen": now, "last_seen": now, "name": "", "visits": 1, "days": 1,
                                "last_day": day, "real": False}
        started = not newcomer
    else:
        if now - seen.get("last_seen", 0) > VISIT_GAP:
            seen["visits"] = seen.get("visits", 1) + 1
            started = True
        if seen.get("last_day") != day:
            seen["days"] = seen.get("days", 1) + 1
            seen["last_day"] = day
            changed = True
    if not newcomer and not seen.get("real"):
        seen["real"] = changed = True
    if not seen.get("developer") and is_developer_conn(conn):
        seen["developer"] = changed = True
    seen.update(last_seen=now, ip=ip, device=device_of(conn.headers.get("user-agent") or ""))
    if (started or changed) and seen.get("real"):
        save_visitors()
    return started


def without_addresses(record):
    """uvicorn writes a line with the visitor's IP address whenever a table's live connection opens, even with its
    access log off. The notice says addresses are not stored, so those lines are dropped."""
    return '"WebSocket ' not in str(record.msg)


logging.getLogger("uvicorn.error").addFilter(without_addresses)


def content_policy(request):
    # Only this very address for live connections. The port part of Host is not checked elsewhere, so keep it plain.
    host = request.headers.get("host") or ""
    live_at = f" ws://{host} wss://{host}" if re.fullmatch(r"[A-Za-z0-9.-]+(:[0-9]{1,5})?", host) else ""
    return (f"default-src 'self'; connect-src 'self'{live_at}; img-src 'self' blob: data:; style-src 'self'; "
            "script-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


@app.middleware("http")
async def origin_guard(request: Request, call_next):
    if request.method in ("GET", "HEAD") and request.url.path in PUBLIC_PAGES:
        # Readable by anyone, also Google and people without an entry code; nobody gets a cookie for reading it.
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        return response
    if request.method not in ("GET", "HEAD", "OPTIONS") and not same_origin(request.headers.get("origin"), request.headers.get("host")):
        return JSONResponse({"detail": "origin_denied"}, status_code=403)
    if request.url.path == "/api/agent" or request.url.path.startswith("/api/agent/"):
        # Other people's AI assistants: no cookie, no visit counted; each table has its own key.
        request.state.visitor = None
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
    request.state.visitor = visitor_of(request)
    resign = request.state.visitor not in (None, "local") and cookie_visitor(request)[1]
    newcomer = None
    if request.state.visitor is None and settings.share_open:
        # Open server: every new browser gets its own visitor id, so it still sees only its own tables.
        newcomer = request.state.visitor = secrets.token_hex(8)
    renew = note_visitor(request, request.state.visitor, newcomer=bool(newcomer))
    if request.state.visitor is None and request.url.path != "/share":
        if not settings.share_code:
            return JSONResponse({"detail": "sharing_off"}, status_code=403)
        if request.method == "GET" and not request.url.path.startswith(("/api/", "/static/")):
            return RedirectResponse("/share", status_code=303)
        return JSONResponse({"detail": "share_code_required"}, status_code=401)
    response = await call_next(request)
    # Signing in or out changes who this browser is; the handler leaves the new id in request.state.
    changed = getattr(request.state, "identity_changed", False)
    if newcomer or renew or resign or changed:  # a returning phone or PC is remembered for another year
        give_visitor_cookie(response, request, request.state.visitor)
    if request.url.path.startswith("/static/"):
        # Versioned bundles (?v=) never change under the same URL; images and fonts change rarely.
        # "private": these sit behind the share gate, so only the visitor's own browser keeps them.
        response.headers["Cache-Control"] = ("private, max-age=31536000, immutable" if "v=" in request.url.query
                                             else "private, max-age=86400")
    else:
        response.headers["Cache-Control"] = "no-store"  # pages and API answers stay fresh
    response.headers["Content-Security-Policy"] = content_policy(request)
    return response


@app.middleware("http")
async def safe_headers(request: Request, call_next):
    """Outermost: refuses oversized bodies and floods before anything reads them, and every answer gets the headers."""
    size = request.headers.get("content-length", "0")
    if "transfer-encoding" in request.headers:
        response = JSONResponse({"detail": "length_required"}, status_code=411)
    elif not size.isdigit() or int(size) > MAX_BODY:
        response = JSONResponse({"detail": "too_large"}, status_code=413)
    elif request.url.path.startswith("/api/") and not limiter.allow(
            "request", address_of(request), settings.guard_requests_per_minute, 60):
        response = JSONResponse({"detail": "too_many_requests"}, status_code=429)
    else:
        response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    if is_https(request):
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.get("/privacy")
async def privacy():
    return FileResponse(STATIC / "privacy.html", headers={"Cache-Control": "no-cache"})


# The page's name and introduction, as a link preview (Reddit, KakaoTalk, search) and the browser tab show them.
SHARE_CARD = "/static/assets/pastel/branding/share-card.jpg"  # 1200 x 630
INTRO = {
    "ko": ("BSTOM · 생각이 자라는 원탁",
           "성격이 다른 AI 친구 셋과 원탁에 둘러앉아 생각을 키워요. 주제를 하나 꺼내면 친구들이 이야기를 나누고, "
           "끝나면 정리까지 해 줘요. 가입 없이 바로 시작할 수 있어요.", "ko_KR", "BSTOM 로고와 네 친구"),
    "en": ("BSTOM · A round table where ideas grow",
           "Brainstorm with three AI friends who each see things their own way. Bring a topic, listen in or join the "
           "talk, and leave with a summary. No sign-up needed.", "en_US", "The BSTOM logo with its four friends"),
}


def intro_language(request):
    """Korean for browsers that ask for it first and for KakaoTalk's previews; English for everyone else, since most
    preview readers name no language."""
    first = request.headers.get("accept-language", "").strip().lower()
    return "ko" if first.startswith("ko") or "kakaotalk" in request.headers.get("user-agent", "").lower() else "en"


@app.api_route("/", methods=["GET", "HEAD"])  # some preview readers ask with HEAD first
async def index(request: Request):
    language = intro_language(request)
    title, about, locale, alt = INTRO[language]
    # Previews need full addresses. TrustedHostMiddleware has already checked the host name; escape() covers the port.
    site = f"{'https' if is_https(request) else 'http'}://{request.headers.get('host', '')}"
    tags = "".join(f'<meta {kind}="{name}" content="{escape(value)}">' for kind, name, value in (
        ("name", "description", about), ("property", "og:type", "website"), ("property", "og:site_name", "BSTOM"),
        ("property", "og:title", title), ("property", "og:description", about), ("property", "og:locale", locale),
        ("property", "og:url", site + "/"), ("property", "og:image", site + SHARE_CARD),
        ("property", "og:image:width", "1200"), ("property", "og:image:height", "630"),
        ("property", "og:image:alt", alt), ("name", "twitter:card", "summary_large_image")))
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    page = re.sub(r'<meta name="description"[^>]*><title>[^<]*</title>', lambda _: f"{tags}<title>{escape(title)}</title>", page)
    return HTMLResponse(page.replace('<html lang="ko">', f'<html lang="{language}">'), headers={"Vary": "Accept-Language"})


SHARE_PAGE = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BSTOM</title></head><body><main><h1>BSTOM</h1><p>{message}</p>
<form method="post" action="/share"><label>입장 코드 <input name="code" autocomplete="off" autofocus required></label>
<button type="submit">들어가기</button></form></main></body></html>"""


@app.get("/share")
async def share_page():
    if settings.share_open:
        return RedirectResponse("/", status_code=303)
    return HTMLResponse(SHARE_PAGE.format(message="받은 입장 코드를 입력해 주세요."))


def guess_allowed(request):
    """Whether this address may still try an entry code. The second count is for guesses spread over many addresses."""
    host = request.client.host if request.client else ""
    if host in LOOPBACK_CLIENTS:
        return True
    limit = settings.guard_wrong_codes_per_hour
    return not (limiter.full("wrong_code", address_of(request) or host, limit, 3600)
                or limiter.full("wrong_code", "everyone", limit * 25, 24 * 3600))


def note_wrong_guess(request):
    host = request.client.host if request.client else ""
    if host not in LOOPBACK_CLIENTS:
        limit = settings.guard_wrong_codes_per_hour
        limiter.allow("wrong_code", address_of(request) or host, limit, 3600)
        limiter.allow("wrong_code", "everyone", limit * 25, 24 * 3600)


@app.post("/share")
async def share_login(request: Request):
    if not guess_allowed(request):
        return HTMLResponse(SHARE_PAGE.format(message="여러 번 틀렸어요. 한 시간 뒤에 다시 해 주세요."), status_code=429)
    code = parse_qs((await request.body()).decode("utf-8", "replace")).get("code", [""])[0].strip()
    if not settings.share_code or not hmac.compare_digest(code.encode(), settings.share_code.encode()):
        note_wrong_guess(request)
        return HTMLResponse(SHARE_PAGE.format(message="코드가 맞지 않아요. 다시 확인해 주세요."), status_code=403)
    visitor = secrets.token_hex(8)
    response = RedirectResponse("/", status_code=303)
    give_visitor_cookie(response, request, visitor)
    return response


def visitor(request: Request):
    return request.state.visitor


@app.post("/api/sessions/{session_id}/continue")
async def continue_conversation(session_id: str, request: Request):
    session = get_session(session_id, visitor(request))
    await session.continue_conversation()
    return session.snapshot()


@app.post("/api/sessions/{session_id}/reopen")
async def reopen_table(session_id: str, request: Request):
    """Go on talking at a table that ended (the user finished it, or it reached its length limit). A table archived
    by a restart is rebuilt from its saved record. Only its owner may reopen it; their other running tables end,
    as when they open a new one."""
    who = visitor(request)
    async with session_creation_lock:
        session = sessions.get(session_id) if owns(session_id, who) else None
        if session is None:
            from uuid import UUID
            try:
                UUID(session_id)
            except ValueError:
                raise HTTPException(404, "session_not_found")
            path = Path(settings.data_dir) / f"{session_id}.json"
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raise HTTPException(404, "session_not_found")
            if not isinstance(saved, dict) or (who != "local" and saved.get("visitor") != who):
                raise HTTPException(404, "session_not_found")
            if saved.get("mode") == "compatible" and not settings.live_available:
                raise HTTPException(400, "api_key_not_configured")
            try:
                session = Session.restore(saved, live if saved.get("mode") == "compatible" else mock, settings)
            except (KeyError, TypeError, ValueError):
                raise HTTPException(404, "session_not_found")
            sessions[session.id] = session
            owners[session.id] = who
        if session.status != "ended":
            return session.snapshot()
        others = [s for key, s in sessions.items() if s is not session and s.status != "ended" and owners.get(key, "local") == who]
        await asyncio.gather(*(s.end("new_topic") for s in others))
        if session.mode == "compatible" and metered(request) and session.wallet is None:
            session.wallet = Wallet(credit_book(), who)
            session.spend_cap = spend_cap()
        await session.reopen()
    return session.snapshot()


class CouponRedeem(BaseModel):
    code: str = Field(min_length=1, max_length=64)


@app.get("/api/credits")
async def my_credits(request: Request):
    """This visitor's credits: what is left this month, coupon credits, and when the month refills."""
    return credit_view(request)


@app.post("/api/credits/redeem")
async def redeem_coupon(body: CouponRedeem, request: Request):
    who = visitor(request)
    if not metered(request):
        raise HTTPException(400, "credits_not_used")
    book, address = credit_book(), address_of(request)
    welcome = book.is_welcome(body.code)
    if welcome and limiter.full("welcome", address, settings.guard_welcome_per_day, 24 * 3600):
        raise HTTPException(429, "welcome_limit")
    try:
        view = book.redeem(who, body.code, first_seen=first_seen(who))
        if welcome:
            limiter.allow("welcome", address, settings.guard_welcome_per_day, 24 * 3600)
    except ValueError as error:
        await asyncio.sleep(.5)  # slows guessing
        raise HTTPException(400, str(error))
    for key, session in sessions.items():
        if owners.get(key) == who and session.status != "ended":
            session.emit("credits", **{k: v for k, v in view.items() if k != "added"})
    return view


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
    user_name: str = Field(default="", max_length=24)
    mode: Literal["mock", "compatible"] = "mock"
    agent_ids: list[Literal["naru", "sol", "mio"]] = Field(default_factory=lambda: ["naru", "sol", "mio"], min_length=1, max_length=3)
    theme: Literal["mint", "purple", "peach"] = "mint"
    replace_active: bool = False
    conversation_style: Literal["free", "focused"] = "focused"
    goal: str = Field(default="", max_length=500)
    drift: Literal["deep", "balanced", "wild"] = "balanced"
    speed: Literal["slow", "normal", "fast"] = "normal"
    language: Literal["ko", "en"] = "ko"


class UserInput(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class TopicUpdate(BaseModel):
    topic: str = Field(min_length=1, max_length=500)


class SpeedUpdate(BaseModel):
    speed: Literal["slow", "normal", "fast"]


def owns(session_id, who):
    """This PC sees every table; a share visitor sees only the tables they opened."""
    return who == "local" or owners.get(session_id) == who


def get_session(session_id, who="local"):
    if session_id not in sessions or not owns(session_id, who):
        raise HTTPException(404, "session_not_found")
    return sessions[session_id]


credit_books: dict[str, CreditBook] = {}


spend_caps: dict = {}


def spend_cap():
    """The shared visitor spend cap of the current data directory (data/meta/spend_cap.json), read once."""
    path = str(Path(settings.data_dir) / "meta" / "spend_cap.json")
    cap = spend_caps.get(path)
    if cap is None:
        cap = spend_caps[path] = SpendCap(path, settings.spend_cap_usd, settings.spend_cap_cycle)
    return cap


def credit_book():
    """The credit book of the current data directory (data/meta/credits.json), read once."""
    path = str(Path(settings.data_dir) / "meta" / "credits.json")
    book = credit_books.get(path)
    if book is None or (book.default_grant, book.default_cycle) != (settings.credits_grant, settings.credits_cycle):
        book = credit_books[path] = CreditBook(path, settings.credits_grant, settings.credits_cycle)
    return book


def metered(request):
    """Whether this visitor's model tables use credits. This PC (unless credits_local) and the signed-in developer
    are free."""
    who = request.state.visitor
    if not settings.credits_enabled or not who or (who == "local" and not settings.credits_local):
        return False
    return who == "local" or not is_developer_conn(request)


def credit_view(request):
    if not metered(request):
        return {"enabled": False}
    # Visitors only learn whether the shared cap is used up, never its amount.
    who = request.state.visitor
    view = {**credit_book().view(who), "service_full": spend_cap().reached()}
    offer = credit_book().welcome_for(who, first_seen(who))
    return {**view, "welcome": offer} if offer else view


def first_seen(who):
    """When this browser first came, or None when that is not known (then it counts as new)."""
    return visitors.get(who, {}).get("first_seen")


def check_table_limits(request, who):
    """Refuses a paid table when this address opened many, or when many new browsers came from it today."""
    address = address_of(request)
    if not account_book().of_visitor(who)[0] and not limiter.allow(
            "guest", address, settings.guard_guests_per_day, 24 * 3600, item=who):
        raise HTTPException(429, "too_many_guests")
    if not limiter.allow("table", address, settings.guard_tables_per_hour, 3600):
        raise HTTPException(429, "too_many_tables")


async def make_room():
    """Tables nobody is watching go to history when too many are in memory; their owners can go on from there."""
    extra = len(sessions) - settings.max_open_tables + 1
    if extra <= 0:
        return
    quiet = sorted((key for key, s in sessions.items() if not s.watching()),
                   key=lambda key: sessions[key].events[-1]["timestamp"] if sessions[key].events else 0)
    for key in quiet[:extra]:
        await sessions[key].end("server_shutdown")
        del sessions[key]
        owners.pop(key, None)


@app.post("/api/sessions", status_code=201)
async def create_session(body: NewSession, request: Request):
    global shared_tables
    who = visitor(request)
    if not body.topic.strip():
        raise HTTPException(422, "topic_required")
    if body.mode == "compatible" and not settings.live_available:
        raise HTTPException(400, "api_key_not_configured")
    if body.mode == "compatible" and metered(request) and credit_book().remaining(who) < 1:
        raise HTTPException(402, "credits_exhausted")
    if body.mode == "compatible" and metered(request) and spend_cap().reached():
        raise HTTPException(402, "spend_cap")
    if body.mode == "compatible" and metered(request):
        check_table_limits(request, who)
    elif not limiter.allow("table", address_of(request), settings.guard_tables_per_hour, 3600):
        raise HTTPException(429, "too_many_tables")
    # The local UI explicitly replaces its table. Serialize cancellation and creation
    # so simultaneous submissions from different tabs cannot leave competing loops.
    if who != "local" and settings.share_max_tables and shared_tables >= settings.share_max_tables:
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
        await make_room()
        session = Session(body.topic.strip(), live if body.mode == "compatible" else mock, settings, body.mode,
                          agent_ids=list(dict.fromkeys(body.agent_ids)), theme=body.theme,
                          conversation_style=body.conversation_style, goal=body.goal, drift=body.drift,
                          speed=body.speed, language=body.language)
        session.user_name = body.user_name.strip()
        if body.mode == "compatible" and metered(request):
            session.wallet = Wallet(credit_book(), who)
            session.spend_cap = spend_cap()
        if who in visitors and session.user_name and visitors[who].get("name") != session.user_name:
            visitors[who]["name"] = session.user_name
            save_visitors()
        sessions[session.id] = session
        owners[session.id] = who
        shared_tables += who != "local"
        if who != "local":  # saved with the record, so share-link tables stay findable after a restart
            session.source, session.visitor = "share", who
        await session.start(wait_for_user=True)
        return session.snapshot()


def saved_owner_matches(text, who):
    """This PC reads every saved record; a remembered phone or PC reads only the records it opened."""
    return who == "local" or f'"visitor": "{who}"' in text


@app.get("/api/sessions")
async def list_sessions(request: Request):
    who = visitor(request)
    items = {key: {"id": key, "topic": value.topic, "status": value.status, "mode": value.mode,
                   "updated_at": value.events[-1]["timestamp"] if value.events else 0}
             for key, value in sessions.items() if owns(key, who)}
    for path in Path(settings.data_dir).glob("*.json"):
        if path.stem in items:
            continue
        try:
            text = path.read_text(encoding="utf-8")
            if not saved_owner_matches(text, who):
                continue
            saved = json.loads(text)
            if who != "local" and saved.get("visitor") != who:
                continue
            items[path.stem] = {"id": saved["id"], "topic": saved["topic"], "status": "archived", "mode": saved["mode"],
                                "updated_at": path.stat().st_mtime}
        except (ValueError, KeyError, OSError):
            continue
    return sorted(items.values(), key=lambda item: item["updated_at"], reverse=True)


@app.get("/api/sessions/{session_id}")
async def history(session_id: str, request: Request):
    who = visitor(request)
    if session_id in sessions:
        return get_session(session_id, who).snapshot()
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
    if who != "local" and saved.get("visitor") != who:  # a phone or PC reads only its own saved records
        raise HTTPException(404, "session_not_found")
    saved["status"] = "archived"
    return saved


class Consent(BaseModel):
    version: str = Field(min_length=1, max_length=40)


@app.post("/api/consent")
async def consent(body: Consent, request: Request):
    """The visitor agreed to the entry notice; kept next to this phone's or PC's visit counts."""
    who = visitor(request)
    if who in visitors:
        visitors[who]["consent"] = {"version": body.version, "at": time.time()}
        visitors[who]["real"] = True
        save_visitors()
    return {"ok": True}


# ---------------------------------------------------------------- optional sign-in (bstom/accounts.py)

GUEST_COOKIE = "bstom_guest"   # the guest this browser was, when its tables stayed out of the account
CALLBACK = "/auth/google/callback"
account_books: dict[str, AccountBook] = {}
pending_logins = PendingLogins()


def account_book():
    path = str(Path(settings.data_dir) / "meta" / "accounts.json")
    if path not in account_books:
        account_books[path] = AccountBook(path)
    return account_books[path]


def login_site(request):
    """"https://host" when sign-in works at this address, else None. Google only sends people back to the one public
    address, so this PC and tunnels have no sign-in."""
    host = request.headers.get("host") or ""
    name = host.rsplit(":", 1)[0]
    if not (settings.google_client_id and settings.google_client_secret and settings.public_host) or name != settings.public_host:
        return None
    return f"{'http' if name.endswith('.localhost') else 'https'}://{host}"


def is_https(request):
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


def login_cookie(request):
    """Name of the cookie for the sign-in this browser started, while it is on Google's page. The __Host- prefix keeps
    another site under the same parent domain from planting one."""
    return "__Host-bstom_login" if is_https(request) else "bstom_login"


def saved_records(who):
    """(path, record) of this visitor's saved tables that are not open in memory."""
    for path in Path(settings.data_dir).glob("*.json"):
        if path.stem in sessions:
            continue
        try:
            text = path.read_text(encoding="utf-8")
            record = json.loads(text) if saved_owner_matches(text, who) else None
        except (OSError, ValueError):
            continue
        if isinstance(record, dict) and record.get("visitor") == who and record.get("messages"):
            yield path, record


def table_count(who):
    return sum(owner == who and bool(sessions[key].messages) for key, owner in owners.items() if key in sessions) + sum(
        1 for _ in saved_records(who))


def move_visitor(source, target):
    """Everything this server keeps for one visitor id goes over to another: tables, credits and visit counts."""
    for path, record in saved_records(source):
        stamp = path.stat()
        record["visitor"] = target
        temp = path.with_suffix(".moving")
        temp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(path)
        os.utime(path, (stamp.st_atime, stamp.st_mtime))  # the list is ordered by when a table was last used
    for key, owner in list(owners.items()):
        if owner == source and key in sessions:
            session = sessions[key]
            owners[key] = session.visitor = target
            session.past = None  # its friends may now recall the account's other tables
            if session.wallet is not None:
                session.wallet.visitor = target
            session.save()
    credit_book().merge(source, target)
    old = visitors.pop(source, None)
    if old:
        new = visitors.setdefault(target, {**old, "visits": 0, "days": 0})
        new["first_seen"] = min(new["first_seen"], old["first_seen"])
        new["last_seen"] = max(new["last_seen"], old["last_seen"])
        new["visits"] = new.get("visits", 0) + old.get("visits", 1)
        new["days"] = max(new.get("days", 1), old.get("days", 1))
        for field in ("name", "consent", "developer", "real"):
            if old.get(field) and not new.get(field):
                new[field] = old[field]
        save_visitors()


def become(request, who):
    """This browser is now `who`; origin_guard sends the cookie."""
    request.state.visitor, request.state.identity_changed = who, True


@app.get("/api/account")
async def account(request: Request):
    who = visitor(request)
    key, mine = account_book().of_visitor(who)
    available = login_site(request) is not None
    return {"available": available, "signed_in": bool(key), "email": mine["email"] if key else "",
            "developer": who == "local" or is_developer_conn(request), "space": space_of(key) if key else "", "tables": table_count(who) if available and not key else 0}


class LoginStart(BaseModel):
    keep: bool = True  # bring this browser's guest tables and credits along


@app.post("/api/account/google")
async def start_login(body: LoginStart, request: Request):
    who, site = visitor(request), login_site(request)
    if not site or who == "local":
        raise HTTPException(400, "login_unavailable")
    if account_book().of_visitor(who)[0]:
        raise HTTPException(409, "already_signed_in")
    state, login = pending_logins.start(who, body.keep)
    response = JSONResponse({"url": google_url(settings.google_client_id, site + CALLBACK, state, login)})
    response.set_cookie(login_cookie(request), state, max_age=600, httponly=True, samesite="lax", secure=is_https(request))
    return response


@app.get(CALLBACK)
async def finish_login(request: Request, state: str = "", code: str = "", error: str = ""):
    who, site = visitor(request), login_site(request)
    result = "failed"
    try:
        if not site or not state or not hmac.compare_digest(request.cookies.get(login_cookie(request), "").encode(), state.encode()):
            raise LoginError("login_expired")
        login = pending_logins.take(state, who)
        if error or not code:
            result = "cancelled"
            raise LoginError("login_cancelled")
        key, email = await google_person(settings, code, site + CALLBACK, login)
        # Never the id the browser came with: an id someone else might have planted or copied must not become an account.
        account_visitor = account_book().sign_in(key, email, secrets.token_hex(8))
        if login["keep"]:
            move_visitor(who, account_visitor)
        become(request, account_visitor)
        response = RedirectResponse(f"/?login={'kept' if login['keep'] else 'ok'}", status_code=303)
        if not login["keep"]:
            response.set_cookie(GUEST_COOKIE, f"{who}.{share_sign(who)}", max_age=COOKIE_DAYS * 24 * 3600, httponly=True,
                                samesite="lax", secure=is_https(request))
    except (LoginError, OSError):
        response = RedirectResponse(f"/?login={result}", status_code=303)
    response.delete_cookie(login_cookie(request), secure=is_https(request), httponly=True, samesite="lax")
    return response


def guest_again(request):
    """The guest this browser was before signing in, or a new one."""
    who, _, signature = request.cookies.get(GUEST_COOKIE, "").partition(".")
    if (VISITOR_ID.fullmatch(who) and hmac.compare_digest(signature.encode(), share_sign(who).encode())
            and not account_book().of_visitor(who)[0]):
        return who
    return secrets.token_hex(8)


@app.post("/api/account/logout")
async def logout(request: Request):
    if not account_book().of_visitor(visitor(request))[0]:
        raise HTTPException(409, "not_signed_in")
    become(request, guest_again(request))
    response = JSONResponse({"ok": True})
    response.delete_cookie(GUEST_COOKIE)
    return response


@app.post("/api/account/unlink")
async def unlink(request: Request):
    """Forget the Google id and e-mail. The tables go to this browser's guest (the one from before signing in, or a new
    one), so other devices that were signed in no longer reach them."""
    who = visitor(request)
    key, _ = account_book().of_visitor(who)
    if not key:
        raise HTTPException(409, "not_signed_in")
    guest = guest_again(request)
    move_visitor(who, guest)
    account_book().remove(key)
    become(request, guest)
    response = JSONResponse({"ok": True})
    response.delete_cookie(GUEST_COOKIE)
    return response


def require_developer(request: Request):
    if request.state.visitor == "local":
        return
    if not is_developer_conn(request):
        raise HTTPException(403, "developer_only")


def dev_row(data, live_session=None, updated=0.0):
    messages = data.get("messages") or []
    return {"id": data.get("id"), "topic": data.get("topic", ""), "mode": data.get("mode"),
            "status": data.get("status") if live_session else "archived",
            "source": data.get("source") or "local", "visitor": data.get("visitor"),
            "user_name": data.get("user_name") or "", "messages": len(messages),
            "user_lines": sum(m.get("speaker") == "user" for m in messages),
            "watching": len(live_session.subscribers) if live_session else 0,
            "visible": live_session.visible_count() if live_session else 0,
            "pause_reason": data.get("pause_reason"), "calls": data.get("calls") or 0,
            "phase": data.get("phase"), "quiet_reason": data.get("quiet_reason") if data.get("phase") in ("quiet", "consolidating") else None,
            # Tables saved before 2026-12-09 have no cost record (None, not 0).
            "cost": round(usage.get("cost", 0) + usage.get("estimated_cost", 0), 4) if (usage := data.get("usage")) else None,
            "unused_cost": round((usage.get("unused") or {}).get("cost", 0), 4) if usage else None,
            "created": messages[0]["timestamp"] if messages else updated, "updated_at": updated}


def visit_stats(people, now):
    """Return visits from phones and PCs other than the developer's own."""
    outside = [p for p in people if not p.get("developer")]
    today, week_ago = korea_day(now), now - 7 * 24 * 3600
    returning = sum(p.get("visits", 1) >= 2 for p in outside)
    return {"visitors": len(outside), "returning": returning,
            "return_rate": round(returning / len(outside), 3) if outside else 0,
            "multi_day": sum(p.get("days", 1) >= 2 for p in outside),
            "consented": sum(bool(p.get("consent")) for p in outside),
            "today": sum(p.get("last_day") == today for p in outside),
            "week": sum(p["last_seen"] >= week_ago for p in outside),
            "visits": sum(p.get("visits", 1) for p in outside)}


@app.get("/api/dev/overview")
async def dev_overview(request: Request):
    require_developer(request)
    now = time.time()
    tables = {}
    for key, value in sessions.items():
        snap = value.snapshot()
        tables[key] = dev_row(snap, value, value.events[-1]["timestamp"] if value.events else now)
    saved = sorted(Path(settings.data_dir).glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    for path in saved[:150]:
        if path.stem in tables:
            continue
        try:
            tables[path.stem] = dev_row(json.loads(path.read_text(encoding="utf-8")), updated=path.stat().st_mtime)
        except (ValueError, KeyError, OSError, TypeError):
            continue
    signed_in = {a["visitor"] for a in account_book().accounts.values()}
    people = [{"id": key, "ip": "", "visits": 1, "days": 1, **value, "online": now - value["last_seen"] < 90,
               "account": key in signed_in}  # whether they signed in, not their address
              for key, value in visitors.items() if value.get("real")]
    return {"now": now, "visitors": sorted(people, key=lambda item: item["last_seen"], reverse=True)[:300],
            "stats": visit_stats(people, now),
            "tables": sorted(tables.values(), key=lambda item: item["updated_at"], reverse=True),
            "share": {"open": settings.share_open, "tables": shared_tables, "max_tables": settings.share_max_tables}}


class FeedbackIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    kind: str = Field("", max_length=20)


FEEDBACK_PER_DAY = 20
feedback_sent: dict = {}


def feedback_path():
    return Path(settings.data_dir) / "feedback.jsonl"


@app.post("/api/feedback", status_code=201)
async def send_feedback(body: FeedbackIn, request: Request):
    """A visitor's note to the operator, appended to data/feedback.jsonl. Only developer mode reads it back."""
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "feedback_empty")
    who = visitor(request)
    key = (who, korea_day(time.time()))
    if feedback_sent.get(key, 0) >= FEEDBACK_PER_DAY:
        raise HTTPException(429, "feedback_limit")
    feedback_sent[key] = feedback_sent.get(key, 0) + 1
    row = {"id": uuid4().hex[:12], "at": time.time(), "visitor": who,
           "name": str(visitors.get(who, {}).get("name", ""))[:40], "kind": body.kind.strip()[:20], "text": text}
    path = feedback_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"ok": True}


def feedback_done_path():
    return Path(settings.data_dir) / "feedback_done.json"


def feedback_done():
    try:
        return set(json.loads(feedback_done_path().read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return set()


class LengthIn(BaseModel):
    answer: Literal["short", "right", "long"]


LENGTH_PER_DAY = 60  # answers one visitor may send a day; each change of mind counts
length_sent: dict = {}


def length_path():
    return Path(settings.data_dir) / "length.jsonl"


@app.post("/api/sessions/{session_id}/length", status_code=201)
async def rate_length(session_id: str, body: LengthIn, request: Request):
    """Was the talk too short, right or too long? Asked once a round is over; keeps numbers, never the words said.
    Answering again about the same round replaces the earlier answer (see length_summary)."""
    who = visitor(request)
    table = await history(session_id, request)  # 404 unless the table is the caller's own
    if table["status"] in ("running", "paused") and not table.get("concluded"):
        raise HTTPException(409, "still_talking")
    said = [m["speaker"] for m in table["messages"] if (m.get("text") or "").strip()]
    friends = [i for i, speaker in enumerate(said) if speaker != "user"]
    if not friends:
        raise HTTPException(409, "nothing_said")
    key = (who, korea_day(time.time()))
    if length_sent.get(key, 0) >= LENGTH_PER_DAY:
        raise HTTPException(429, "feedback_limit")
    length_sent[key] = length_sent.get(key, 0) + 1
    last_user = max((i for i, speaker in enumerate(said) if speaker == "user"), default=-1)
    ended_by = "friends" if table.get("concluded") or table.get("end_reason") in ("message_budget", "time_budget") else "user"
    row = {"at": time.time(), "session": table["id"], "answer": body.answer, "ended_by": ended_by,
           "cause": table.get("concluded") or "", "lines": sum(i > last_user for i in friends), "total": len(friends),
           "drift": table.get("drift", ""), "speed": table.get("speed", ""), "language": table.get("language", "")}
    path = length_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"ok": True, "answer": body.answer}


def length_summary(rows):
    """The last answer per round, counted per mode for the talks the friends ended; talks the user ended apart."""
    latest = {(r["session"], r["total"]): r for r in rows}.values()
    modes = {}
    for r in latest:
        if r["ended_by"] == "friends":
            modes.setdefault(r["drift"], {"short": [], "right": [], "long": []})[r["answer"]].append(r["lines"])
    count = lambda kept: {a: sum(r["answer"] == a for r in kept) for a in ("short", "right", "long")}
    return {"friends": count([r for r in latest if r["ended_by"] == "friends"]),
            "user": count([r for r in latest if r["ended_by"] == "user"]),
            "modes": {drift: {a: {"count": len(n), "lines": round(sum(n) / len(n), 1) if n else None}
                              for a, n in answers.items()} for drift, answers in modes.items()}}


@app.get("/api/dev/length")
async def dev_length(request: Request):
    require_developer(request)
    rows = []
    if length_path().exists():
        for line in length_path().read_text(encoding="utf-8").splitlines()[-5000:]:
            try:
                row = json.loads(line)
                if row["answer"] in ("short", "right", "long") and row["session"] and row["total"] and row["ended_by"]:
                    rows.append({"drift": "", "lines": row["total"], **row})
            except (ValueError, KeyError, TypeError):
                continue
    return length_summary(rows)


@app.get("/api/dev/feedback")
async def dev_feedback(request: Request):
    """Every note visitors sent, newest first, with whether the developer marked it handled."""
    require_developer(request)
    path = feedback_path()
    rows = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines()[-1000:]:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("text"):
                row.setdefault("id", f"t{int(row.get('at', 0) * 1000)}")  # notes saved before ids existed
                rows.append(row)
    done = feedback_done()
    return {"items": [{**row, "done": row["id"] in done} for row in reversed(rows)]}


class FeedbackDone(BaseModel):
    done: bool = True


@app.post("/api/dev/feedback/{note_id}/done")
async def dev_feedback_done(note_id: str, body: FeedbackDone, request: Request):
    """The developer marks a note handled (or not); kept beside the notes in data/feedback_done.json."""
    require_developer(request)
    if not re.fullmatch(r"[0-9a-zA-Z]{1,24}", note_id):
        raise HTTPException(404, "feedback_not_found")
    done = feedback_done()
    (done.add if body.done else done.discard)(note_id)
    feedback_done_path().write_text(json.dumps(sorted(done)), encoding="utf-8")
    return {"ok": True, "done": body.done}


OPENROUTER_KEY_URL = "https://openrouter.ai/api/v1/key"
USAGE_TTL = 60  # seconds; the developer page refreshes often, OpenRouter does not need to be asked that often
usage_cache: dict = {"at": 0.0, "data": None}
usage_transport = None  # tests swap in a fake OpenRouter


async def openrouter_usage():
    """Spend and limit of the server's OpenRouter key, in US dollars. Never returns the key itself."""
    key = settings.openrouter_api_key
    if not key:
        return {"available": False, "reason": "no_key"}
    async with httpx.AsyncClient(timeout=10, transport=usage_transport) as client:
        response = await client.get(OPENROUTER_KEY_URL, headers={"Authorization": f"Bearer {key}"})
    if response.status_code != 200:
        return {"available": False, "reason": f"http_{response.status_code}"}
    data = response.json().get("data") or {}
    return {"available": True, "limit": data.get("limit"), "used": data.get("usage"),
            "remaining": data.get("limit_remaining"), "resets": data.get("limit_reset"),
            "today": data.get("usage_daily"), "week": data.get("usage_weekly"), "month": data.get("usage_monthly")}


@app.get("/api/dev/usage")
async def dev_usage(request: Request, fresh: bool = False):
    require_developer(request)
    now = time.time()
    if fresh or usage_cache["data"] is None or now - usage_cache["at"] > USAGE_TTL:
        try:
            data = await openrouter_usage()
        except (httpx.HTTPError, ValueError):
            data = {"available": False, "reason": "unreachable"}
        usage_cache.update(at=now, data=data)
    calls = sum(value.calls for value in sessions.values())
    return {**usage_cache["data"], "checked_at": usage_cache["at"], "open_table_calls": calls}


class CouponIn(BaseModel):
    credits: int = Field(ge=1, le=1_000_000)
    max_uses: int = Field(1, ge=0, le=1_000_000)  # 0 = any number of visitors (each still once)
    expires_days: int = Field(0, ge=0, le=3650)   # 0 = never
    note: str = Field("", max_length=80)
    code: str = Field("", max_length=32)          # empty = a random code
    welcome: bool = False                         # offered in a window to browsers that come for the first time


class CreditGrant(BaseModel):
    visitor: str = Field(min_length=1, max_length=64)
    credits: int = Field(ge=-1_000_000, le=1_000_000)


class CreditConfig(BaseModel):
    grant: int | None = Field(None, ge=0, le=1_000_000)
    cycle: Literal["day", "month"] | None = None


@app.get("/api/dev/credits")
async def dev_credits(request: Request):
    """Credit settings, every coupon and every wallet (with the visitor's name when known)."""
    require_developer(request)
    book = credit_book()
    wallets = [{"visitor": key, "name": str(visitors.get(key, {}).get("name", ""))[:40], **value}
               for key, value in book.wallets().items()]
    wallets.sort(key=lambda row: -(row.get("last_used") or 0))
    return {"enabled": settings.credits_enabled, "grant": book.grant_size, "cycle": book.cycle,
            "local_free": not settings.credits_local,
            "per_line": 1, "coupons": book.coupons(), "wallets": wallets, "spend_cap": spend_cap().view()}


agent_says: dict[str, int] = {}  # assistant table -> lines the assistant added


def agent_cap():
    """What all assistant tables together may spend (data/meta/agent_cap.json), read once per data directory."""
    path = str(Path(settings.data_dir) / "meta" / "agent_cap.json")
    cap = spend_caps.get(path)
    if cap is None:
        cap = spend_caps[path] = DoorCap(path, settings.agent_spend_cap_usd, "total")
    return cap


def agent_tables_today():
    return len(limiter.recent("agent_table", "all", 24 * 3600))


class AgentTable(BaseModel):
    topic: str = Field(min_length=1, max_length=500)
    message: str = Field(default="", max_length=2000)   # the first line; the topic itself when empty
    agent: str = Field(min_length=1, max_length=40)     # what the assistant calls itself, for the operator
    language: Literal["ko", "en"] = "en"
    drift: Literal["deep", "balanced", "wild"] = "balanced"
    owner_agreed: bool = False


class AgentLine(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def agent_key(table):
    """Opens one assistant table. Signed, not stored, so a review still gets in after a restart."""
    return share_sign(f"agent-table:{table}")


def check_agent_key(table, request):
    if not hmac.compare_digest(agent_key(table).encode(), request.headers.get("x-table-key", "").encode()):
        raise HTTPException(404, "table_not_found")


def agent_session(table, request):
    """The assistant's own table. A wrong key and an unknown table look the same."""
    check_agent_key(table, request)
    if table not in sessions:
        raise HTTPException(404, "table_not_found")
    return sessions[table]


async def agent_answer(session, after, wait):
    """Waits until the friends have finished talking (or `wait` is over), then gives every new line at once."""
    until = time.monotonic() + wait
    while True:
        session.last_viewer = time.monotonic()  # an assistant that is reading keeps the table going
        if session.status == "paused" and session.auto_paused:
            await session.resume("viewer_returned")
        if time.monotonic() >= until or state_of(session) not in ("talking", "summing_up"):
            return view_of(session, after)
        await asyncio.sleep(.4)


@app.get("/api/agent")
async def agent_door():
    """Whether assistants are welcome right now, and what their owner should know first."""
    left = max(0, settings.agent_tables_per_day - agent_tables_today())
    return {"open": not agent_cap().reached() and left > 0, "tables_left_today": left, "notice": NOTICE,
            "privacy": "/privacy", "friends": ["Mint", "Violet", "Pink"], "lines_per_table": MAX_SAYS,
            "longest_wait_seconds": MAX_WAIT}


@app.post("/api/agent/tables", status_code=201)
async def agent_open(body: AgentTable, request: Request):
    if agent_cap().reached():
        raise HTTPException(503, "closed")
    if not body.owner_agreed:
        raise HTTPException(403, "ask_your_owner_first")
    topic, name = body.topic.strip(), " ".join(body.agent.split())
    if not topic or not name:
        raise HTTPException(422, "topic_and_agent_required")
    async with session_creation_lock:
        for gone in [t for t in agent_says if t not in sessions]:
            del agent_says[gone]
        if sum(s.source == "agent" and state_of(s) in ("talking", "summing_up") for s in sessions.values()) >= MAX_TALKING:
            raise HTTPException(429, "busy_try_later")
        if limiter.full("agent_table", "all", settings.agent_tables_per_day, 24 * 3600):
            raise HTTPException(429, "full_today")
        if not limiter.allow("agent_address", address_of(request), settings.agent_tables_per_address, 24 * 3600):
            raise HTTPException(429, "your_tables_used_up_today")
        limiter.allow("agent_table", "all", settings.agent_tables_per_day, 24 * 3600)
        await make_room()
        mode = "compatible" if settings.live_available else "mock"
        session = Session(topic, live if mode == "compatible" else mock, settings, mode, conversation_style="focused",
                          drift=body.drift, speed="fast", language=body.language)
        session.source, session.user_name, session.spend_cap = "agent", name, agent_cap()
        sessions[session.id], owners[session.id] = session, "agent"
        await session.start(wait_for_user=True)
        await session.user_message(body.message.strip() or topic)
    return {"key": agent_key(session.id), "notice": NOTICE, **view_of(session)}


@app.get("/api/agent/tables/{table}")
async def agent_read(table: str, request: Request, after: int = Query(0, ge=0), wait: int = Query(0, ge=0, le=MAX_WAIT)):
    return await agent_answer(agent_session(table, request), after, wait)


@app.post("/api/agent/tables/{table}/say")
async def agent_say(table: str, body: AgentLine, request: Request):
    session = agent_session(table, request)
    if not body.text.strip():
        raise HTTPException(422, "text_required")
    if session.status == "ended":
        raise HTTPException(409, "table_ended")
    if agent_cap().reached():
        raise HTTPException(503, "closed")
    if agent_says.get(table, 0) >= MAX_SAYS:
        raise HTTPException(409, "no_lines_left")
    agent_says[table] = agent_says.get(table, 0) + 1
    if session.status == "paused":
        await session.resume("viewer_returned")
    await session.user_message(body.text.strip())
    return {"ok": True, "lines_left": MAX_SAYS - agent_says[table]}


@app.post("/api/agent/tables/{table}/end")
async def agent_end(table: str, request: Request, after: int = Query(0, ge=0)):
    session = agent_session(table, request)
    await session.end()
    return await agent_answer(session, after, MAX_WAIT)


OWNER_ANSWERS = ("useful", "partly", "not_useful")


class AgentReview(BaseModel):
    owner: Literal["useful", "partly", "not_useful"] | None = None  # the owner's own answer; None = did not say
    owner_words: str = Field(default="", max_length=500)            # what the owner said, as they said it
    liked: str = Field(default="", max_length=300)                  # the assistant's opinion
    missing: str = Field(default="", max_length=300)                # the assistant's opinion
    owner_agreed: bool = False


def agent_reviews():
    path, rows = Path(settings.data_dir) / "agent_reviews.jsonl", []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines()[-5000:]:
            try:
                row = json.loads(line)
                rows.append({"owner": None, "owner_words": "", "liked": "", "missing": "", "agent": "", "topic": "",
                             "table": row["table"], "at": float(row["at"]), **row})
            except (ValueError, KeyError, TypeError):
                continue
    return rows


@app.post("/api/agent/tables/{table}/review", status_code=201)
async def agent_review(table: str, body: AgentReview, request: Request):
    """One review per finished table. It costs nothing, so it is welcome while the door is closed too."""
    check_agent_key(table, request)
    said = {key: getattr(body, key).strip() for key in ("owner_words", "liked", "missing")}
    if not body.owner_agreed:
        raise HTTPException(403, "ask_your_owner_first")
    if not body.owner and not any(said.values()):
        raise HTTPException(422, "review_empty")
    if table in sessions:
        if sessions[table].status != "ended":
            raise HTTPException(409, "end_the_table_first")
        saved = sessions[table].snapshot()
    else:  # the owner may answer hours later
        try:
            saved = json.loads((Path(settings.data_dir) / f"{table}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise HTTPException(404, "table_not_found")
    if any(row["table"] == table for row in agent_reviews()):
        raise HTTPException(409, "already_reviewed")
    row = {"at": time.time(), "table": table, "agent": saved.get("user_name", ""), "topic": saved.get("topic", ""),
           "owner": body.owner, **said}
    with (Path(settings.data_dir) / "agent_reviews.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"ok": True}


class AgentDoorConfig(BaseModel):
    limit: float = Field(ge=0, le=100000)
    reset: bool = False


def agent_door_view():
    rows = agent_reviews()
    return {**agent_cap().view(), "today": agent_tables_today(), "per_day": settings.agent_tables_per_day,
            "owners": {answer: sum(row["owner"] == answer for row in rows) for answer in OWNER_ANSWERS},
            "reviews": rows[::-1][:100]}


@app.get("/api/dev/agents")
async def dev_agents(request: Request):
    require_developer(request)
    return agent_door_view()


@app.put("/api/dev/agents")
async def dev_agents_config(body: AgentDoorConfig, request: Request):
    require_developer(request)
    agent_cap().configure(limit=body.limit, reset=body.reset)
    return agent_door_view()


class SpendCapConfig(BaseModel):
    limit: float | None = Field(None, ge=0, le=100000)
    cycle: Literal["total", "day", "month"] | None = None
    reset: bool = False


@app.put("/api/dev/spend-cap")
async def dev_spend_cap(body: SpendCapConfig, request: Request):
    require_developer(request)
    return spend_cap().configure(limit=body.limit, cycle=body.cycle, reset=body.reset)


@app.put("/api/dev/credits/config")
async def dev_credit_config(body: CreditConfig, request: Request):
    require_developer(request)
    book = credit_book()
    book.configure(grant=body.grant, cycle=body.cycle)
    return {"grant": book.grant_size, "cycle": book.cycle}


@app.post("/api/dev/coupons", status_code=201)
async def dev_create_coupon(body: CouponIn, request: Request):
    require_developer(request)
    try:
        return credit_book().create_coupon(body.credits, body.max_uses, body.expires_days, body.note, body.code.strip() or None,
                                           welcome=body.welcome)
    except ValueError as error:
        raise HTTPException(400, str(error))


@app.post("/api/dev/coupons/{code}/disable")
async def dev_disable_coupon(code: str, request: Request):
    require_developer(request)
    if not credit_book().disable_coupon(code):
        raise HTTPException(404, "coupon_not_found")
    return {"ok": True}


@app.post("/api/dev/credits/grant")
async def dev_grant_credits(body: CreditGrant, request: Request):
    require_developer(request)
    return credit_book().grant(body.visitor, body.credits)


@app.get("/api/dev/sessions/{session_id}")
async def dev_session(session_id: str, request: Request):
    require_developer(request)
    if session_id in sessions:
        return sessions[session_id].snapshot()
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
    # Each line makes the friends think again, so a flood of them costs money without showing (or charging) a line.
    if visitor(request) != "local" and not limiter.allow("message", visitor(request), settings.guard_messages_per_minute, 60):
        raise HTTPException(429, "too_many_messages")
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


@app.post("/api/sessions/{session_id}/speed")
async def update_speed(session_id: str, body: SpeedUpdate, request: Request):
    session = get_session(session_id, visitor(request))
    try:
        session.set_speed(body.speed)
    except ValueError:
        raise HTTPException(409, "session_ended")
    return {"ok": True, "speed": session.speed}


@app.post("/api/sessions/{session_id}/result")
async def result(session_id: str, request: Request):
    """The user's take-away for this table; assembled once per new line, never adds dialogue."""
    if session_id in sessions:
        return await get_session(session_id, visitor(request)).assemble_result()
    saved = await history(session_id, request)
    if (saved.get("outcome") or {}).get("source") == "model":
        return saved["outcome"]
    # A ledger summary is free to rebuild, so a saved table always gets the current shape of it.
    from .outcome import Ledger, fallback_outcome
    lines = [{"speaker": m["speaker"], "name": m["name"], "text": m["text"]} for m in saved.get("messages", []) if m.get("text")]
    return fallback_outcome(Ledger(lines, topic=saved.get("topic", ""), language=saved.get("language", "ko")),
                            saved.get("end_reason") or "archived")


@app.post("/api/sessions/{session_id}/next-topics")
async def next_topics(session_id: str, request: Request):
    """"이건 어때요?": three topics to brainstorm next, grown out of a finished table. Never adds dialogue."""
    if session_id in sessions:
        return {"topics": await get_session(session_id, visitor(request)).suggest_next()}
    saved = await history(session_id, request)
    from .nexttopics import current, fallback_topics, ledger_of
    if current(saved.get("next_topics")):
        return {"topics": saved["next_topics"]}
    messages = saved.get("messages", [])
    if sum(1 for m in messages if m.get("speaker") != "user" and m.get("text")) < 3:
        return {"topics": []}
    return {"topics": fallback_topics(ledger_of(messages, saved.get("topic", "")))}


@app.get("/api/sessions/{session_id}/map")
async def mind_map(session_id: str, request: Request):
    """The idea map: lines grouped into idea nodes and linked by the ledger's relations, no model call."""
    if session_id in sessions:
        session = get_session(session_id, visitor(request))
        topic, messages = session.topic, [m.public() for m in session.messages]
    else:
        saved = await history(session_id, request)
        topic, messages = saved.get("topic", ""), saved.get("messages", [])
    from .outcome import Ledger
    from .ideamap import idea_graph
    lines = [{"id": m.get("id"), "speaker": m["speaker"], "name": m.get("name", ""), "text": m.get("text", "")}
             for m in messages if m.get("text")]
    return idea_graph(Ledger(lines, topic=topic), topic)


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
    else:
        await history(session_id, request)  # 404 unless the saved record exists and is the caller's own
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
    note_visitor(websocket, who)
    session = sessions.get(session_id) if who and owns(session_id, who) else None
    if (not session or len(session.subscribers) >= MAX_VIEWERS
            or not limiter.allow("request", address_of(websocket), settings.guard_requests_per_minute, 60)):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    queue = asyncio.Queue(maxsize=256)
    session.subscribers.add(queue)
    # The page says whether it is visible (?visible=0 from a background tab); an older page that says nothing
    # counts as visible. Only a pause for having no viewer lifts when a visible page arrives.
    visible = websocket.query_params.get("visible") != "0"
    if session.set_presence(queue, visible, cause="join"):
        await session.resume("viewer_returned")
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
        # Commands use REST; the socket only carries the "user is typing" signal and watches disconnects.
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw) if len(raw) < 200 else {}
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("type") == "typing":
                session.set_user_typing(bool(data.get("on")))
            elif isinstance(data, dict) and data.get("type") == "presence" and queue in session.subscribers:
                if session.set_presence(queue, bool(data.get("visible"))):
                    await session.resume("viewer_returned")

    sender, receiver = asyncio.create_task(send()), asyncio.create_task(receive())
    try:
        done, pending = await asyncio.wait([sender, receiver], return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        await asyncio.gather(*done, *pending, return_exceptions=True)
    except WebSocketDisconnect:
        pass
    finally:
        if queue in session.subscribers or queue in session.viewers:
            session.set_presence(queue, left=True)
        sender.cancel()
        receiver.cancel()
        await asyncio.gather(sender, receiver, return_exceptions=True)
