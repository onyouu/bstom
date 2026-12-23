"""Optional sign-in with Google, so the same person has the same tables and credits on every device.

Without signing in nothing changes: each browser is its own visitor (a signed cookie). An account is one visitor id
that several browsers share. Signing in gives the browser the account's id; the tables and credits it had as a guest
move to the account when the user wants that. Signing out gives it a guest id again.

Kept in data/meta/accounts.json (owner-only): Google's id for the person, the e-mail address, the visitor id and two
dates. No password, no name or picture, no Google token: the tokens are read once at sign-in and thrown away.

The flow is Google's server flow (OpenID Connect): state ties the answer to the browser that asked, PKCE ties the code
to this server's request, and nonce ties the ID token to both. https://developers.google.com/identity/openid-connect/openid-connect
"""
import base64
import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

import httpx

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
LOGIN_SECONDS = 10 * 60   # to finish on Google's page
MAX_PENDING = 2000        # sign-ins waiting at once; the oldest are forgotten
CLOCK_SKEW = 60


class LoginError(Exception):
    """The sign-in did not complete. The message is a short code, never what Google sent."""


class AccountBook:
    """Google person -> visitor id, in one small JSON file (written whole after each change)."""

    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.accounts = {}
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            self.accounts = {k: v for k, v in saved["accounts"].items() if isinstance(v, dict) and v.get("visitor")}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            # Unreadable: keep it aside instead of writing over the only link between people and their tables.
            try:
                self.path.replace(self.path.with_suffix(f".broken-{int(time.time())}"))
            except OSError:
                pass

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump({"accounts": self.accounts}, out, ensure_ascii=False)
        temp.replace(self.path)

    def of_visitor(self, visitor):
        """(account key, account) this visitor id belongs to, or (None, None) for a guest."""
        with self.lock:
            return next(((key, dict(a)) for key, a in self.accounts.items() if a["visitor"] == visitor), (None, None))

    def sign_in(self, key, email, new_visitor):
        """The account's visitor id. A person seen for the first time gets new_visitor."""
        with self.lock:
            now = round(time.time())
            account = self.accounts.setdefault(key, {"visitor": new_visitor, "created": now})
            account.update(email=email, last_login=now)
            self._save()
            return account["visitor"]

    def remove(self, key):
        with self.lock:
            if self.accounts.pop(key, None) is not None:
                self._save()


def space_of(key):
    """A short name for the account, so one browser keeps each account's notes and ideas apart. Not a secret."""
    return hashlib.sha256(key.encode()).hexdigest()[:12]


class PendingLogins:
    """Sign-ins on their way through Google's page (memory only; a restart just means pressing the button again)."""

    def __init__(self):
        self.items = {}

    def start(self, visitor, keep):
        now = time.time()
        self.items = {k: v for k, v in self.items.items() if now - v["at"] < LOGIN_SECONDS}
        while len(self.items) >= MAX_PENDING:
            self.items.pop(next(iter(self.items)))
        state = secrets.token_urlsafe(32)
        login = self.items[state] = {"visitor": visitor, "keep": keep, "at": now, "nonce": secrets.token_urlsafe(24),
                                     "verifier": secrets.token_urlsafe(48)}
        return state, login

    def take(self, state, visitor):
        """The sign-in this state belongs to, once, and only for the browser that started it."""
        login = self.items.pop(state, None)
        if not login or time.time() - login["at"] >= LOGIN_SECONDS or login["visitor"] != visitor:
            raise LoginError("login_expired")
        return login


def google_url(client_id, redirect, state, login):
    challenge = base64.urlsafe_b64encode(hashlib.sha256(login["verifier"].encode()).digest()).rstrip(b"=").decode()
    return AUTH_URL + "?" + urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": "openid email",
        "state": state, "nonce": login["nonce"], "code_challenge": challenge, "code_challenge_method": "S256",
        "prompt": "select_account"})


def read_id_token(token, client_id, nonce, now=None):
    """(account key, e-mail) from an ID token. Only for a token that came straight from Google's token endpoint: that
    TLS connection vouches for the issuer in place of the signature (OpenID Connect Core 3.1.3.7, step 6)."""
    now = now or time.time()
    try:
        body = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        good = (claims["iss"] in ISSUERS and claims["aud"] == client_id and claims["exp"] > now - CLOCK_SKEW
                and secrets.compare_digest(str(claims["nonce"]).encode(), nonce.encode()))
        subject = claims["sub"]
        # Only an address Google has confirmed: the developer is recognised by it.
        email = claims.get("email") if claims.get("email_verified") in (True, "true") else ""
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise LoginError("login_failed") from None
    if not good or not isinstance(subject, str) or not subject:
        raise LoginError("login_failed")
    return f"google:{subject}", email[:254] if isinstance(email, str) else ""


async def google_person(settings, code, redirect, login):
    """Trade the one-time code for the person's Google id and e-mail."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(TOKEN_URL, data={
                "code": code, "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
                "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": login["verifier"]})
        token = response.json()["id_token"] if response.status_code == 200 else None
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        token = None
    if not token:
        raise LoginError("login_failed")
    return read_id_token(token, settings.google_client_id, login["nonce"])
