"""Optional sign-in with Google: one person, the same tables and credits on every device. Google itself is faked."""
import base64
import json
import time
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

import bstom.accounts as accounts
import bstom.app as appmod
from bstom.app import app, settings
from bstom.credits import CreditBook

HOST = "bstom.example.com"
SITE = f"https://{HOST}"
CLIENT = "fake-client.apps.googleusercontent.com"


def id_token(sub, nonce, /, **changes):
    claims = {"iss": "https://accounts.google.com", "aud": CLIENT, "exp": time.time() + 3600, "sub": sub,
              "email": f"{sub}@example.com", "email_verified": True, "nonce": nonce, **changes}
    part = lambda value: base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()
    return ".".join([part({"alg": "RS256"}), part({k: v for k, v in claims.items() if v is not None}), "sig"])


@pytest.fixture
def server(tmp_path, monkeypatch):
    for key, value in {"data_dir": str(tmp_path), "share_code": "", "share_open": True, "public_host": HOST, "dev_email": "",
                       "bstom_mode": "mock", "google_client_id": CLIENT, "google_client_secret": "fake-secret"}.items():
        monkeypatch.setattr(settings, key, value)
    for name in ("visitors", "sessions", "owners", "account_books", "credit_books"):
        monkeypatch.setattr(appmod, name, {})
    monkeypatch.setattr(appmod, "pending_logins", accounts.PendingLogins())
    # The app's host list is fixed when the module loads, before this test's address is set.
    monkeypatch.setattr("starlette.middleware.trustedhost.TrustedHostMiddleware.__call__",
                        lambda self, scope, receive, send: self.app(scope, receive, send))
    sent = {}

    async def google(config, code, redirect, login):
        sent.update(code=code, redirect=redirect, login=login)
        return accounts.read_id_token(id_token(code, login["nonce"]), CLIENT, login["nonce"])
    monkeypatch.setattr(appmod, "google_person", google)
    # One running server for every browser in the test: tables live in its event loop.
    with TestClient(app, base_url=SITE) as running:
        monkeypatch.setattr(TestClient, "shared_portal", running.portal, raising=False)
        yield tmp_path, sent


def browser(url=SITE):
    page = TestClient(app, base_url=url, headers={"origin": url}, follow_redirects=False)
    page.portal = TestClient.shared_portal
    page.get("/")
    return page


def me(page):
    return page.cookies["bstom_share"].partition(".")[0]


def sign_in(page, person, keep=True):
    url = page.post("/api/account/google", json={"keep": keep}).json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    return page.get("/auth/google/callback", params={"state": state, "code": person})


def table(page, topic):
    return page.post("/api/sessions", json={"topic": topic}).json()["id"]


def talk(page, topic):
    made = table(page, topic)
    assert page.post(f"/api/sessions/{made}/message", json={"text": topic}).status_code == 200
    page.post(f"/api/sessions/{made}/end")
    return made


def tables(page):
    return {row["id"] for row in page.get("/api/sessions").json()}


def test_the_same_person_finds_the_same_tables_on_a_phone_and_a_pc(server):
    pc, phone, stranger = browser(), browser(), browser()
    first = talk(pc, "카페 이름")
    guest = me(pc)
    assert pc.get("/api/account").json() == {"available": True, "signed_in": False, "email": "", "developer": False, "space": "", "tables": 1}
    done = sign_in(pc, "mina")
    assert done.status_code == 303 and done.headers["location"] == "/?login=kept"
    assert me(pc) != guest and tables(pc) == {first}       # a new id, so an id planted in the browser is worth nothing
    second = talk(phone, "간판 문구")
    sign_in(phone, "mina")
    assert me(phone) == me(pc) and tables(pc) == tables(phone) == {first, second}
    assert pc.get("/api/account").json()["email"] == "mina@example.com"
    assert pc.get(f"/api/sessions/{second}").status_code == 200
    sign_in(stranger, "other")
    assert tables(stranger) == set() and stranger.get(f"/api/sessions/{first}").status_code == 404


def test_saved_records_move_too_and_keep_their_place_in_the_list(server):
    data, _ = server
    page = browser()
    made = talk(page, "오래된 이야기")
    appmod.sessions.clear(), appmod.owners.clear()          # as after a restart
    path = data / f"{made}.json"
    import os
    os.utime(path, (1_700_000_000, 1_700_000_000))
    sign_in(page, "mina")
    assert tables(page) == {made} and json.loads(path.read_text(encoding="utf-8"))["visitor"] == me(page)
    assert path.stat().st_mtime == 1_700_000_000 and not list(data.glob("*.moving"))


def test_guest_tables_can_stay_out_and_come_back_after_signing_out(server):
    shared = browser()
    made, guest = talk(shared, "언니 이야기"), me(shared)
    assert sign_in(shared, "friend", keep=False).headers["location"] == "/?login=ok"
    assert tables(shared) == set()
    assert shared.post("/api/account/logout").status_code == 200
    assert me(shared) == guest and tables(shared) == {made}
    sign_in(shared, "friend")
    account = me(shared)
    shared.post("/api/account/logout")
    assert me(shared) not in (guest, account) and tables(shared) == set()  # the account keeps them


def test_unlinking_forgets_the_address_and_cuts_off_other_devices(server):
    data, _ = server
    pc, lost = browser(), browser()
    made = talk(pc, "카페")
    sign_in(pc, "mina"), sign_in(lost, "mina")
    assert pc.post("/api/account/unlink").status_code == 200
    assert "mina" not in (data / "meta" / "accounts.json").read_text(encoding="utf-8")
    assert tables(pc) == {made} and tables(lost) == set()
    assert not pc.get("/api/account").json()["signed_in"] and not lost.get("/api/account").json()["signed_in"]


def test_unlinking_in_a_shared_browser_does_not_lose_the_guests_tables(server):
    shared = browser()
    made, guest = talk(shared, "먼저 쓰던 손님"), me(shared)
    sign_in(shared, "friend", keep=False)
    mine = talk(shared, "계정에서 한 이야기")
    shared.post("/api/account/unlink")
    assert me(shared) == guest and tables(shared) == {made, mine}


def test_a_sign_in_only_finishes_in_the_browser_that_started_it_and_only_once(server):
    mine, other = browser(), browser()
    url = mine.post("/api/account/google", json={}).json()["url"]
    query = parse_qs(urlparse(url).query)
    assert query["scope"] == ["openid email"] and query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"] == [SITE + "/auth/google/callback"] and "fake-secret" not in url
    answer = {"state": query["state"][0], "code": "mina"}
    assert other.get("/auth/google/callback", params=answer).headers["location"] == "/?login=failed"
    assert mine.get("/auth/google/callback", params={**answer, "state": "guess"}).headers["location"] == "/?login=failed"
    assert not other.get("/api/account").json()["signed_in"] and not mine.get("/api/account").json()["signed_in"]
    assert sign_in(mine, "mina").headers["location"] == "/?login=kept"
    assert mine.post("/api/account/google", json={}).status_code == 409
    assert mine.get("/auth/google/callback", params=answer).headers["location"] == "/?login=failed"
    assert mine.get("/api/account").json()["signed_in"]


def test_cancelling_on_googles_page_changes_nothing(server):
    page = browser()
    made, guest = talk(page, "그대로"), me(page)
    state = parse_qs(urlparse(page.post("/api/account/google", json={}).json()["url"]).query)["state"][0]
    back = page.get("/auth/google/callback", params={"state": state, "error": "access_denied"})
    assert back.headers["location"] == "/?login=cancelled" and me(page) == guest and tables(page) == {made}


@pytest.mark.parametrize("bad", [{"aud": "someone-else"}, {"iss": "https://evil.example"}, {"exp": 1}, {"nonce": "old"},
                                 {"nonce": None}, {"sub": None}, {"sub": ""}])
def test_an_id_token_meant_for_someone_else_is_refused(bad):
    assert accounts.read_id_token(id_token("mina", "n1"), CLIENT, "n1") == ("google:mina", "mina@example.com")
    assert accounts.read_id_token(id_token("mina", "n1", email_verified=False), CLIENT, "n1") == ("google:mina", "")
    with pytest.raises(accounts.LoginError):
        accounts.read_id_token(id_token("mina", "n1", **bad), CLIENT, "n1")
    for junk in ("", "a.b", "a.b.c", None):
        with pytest.raises(accounts.LoginError):
            accounts.read_id_token(junk, CLIENT, "n1")


def test_no_sign_in_without_the_keys_or_at_another_address(server, monkeypatch):
    page, pc = browser(), browser("http://localhost:8000")
    assert not pc.get("/api/account").json()["available"] and pc.post("/api/account/google", json={}).status_code == 400
    monkeypatch.setattr(settings, "google_client_secret", "")
    assert not page.get("/api/account").json()["available"] and page.post("/api/account/google", json={}).status_code == 400


def test_credits_join_without_a_second_daily_grant_or_a_coupon_paid_twice(tmp_path):
    book = CreditBook(tmp_path / "credits.json", 100, "day")
    book.create_coupon(50, max_uses=0, code="HELLO")
    for who in ("guest", "account"):
        book.redeem(who, "HELLO")
    book.spend("guest", 70), book.spend("account", 60)
    book.merge("guest", "account")
    view = book.view("account")
    assert view["grant_left"] == 0 and view["bonus"] == 50 and "guest" not in book.data["wallets"]
    with pytest.raises(ValueError):
        book.redeem("account", "HELLO")


def test_a_damaged_account_file_is_kept_aside_not_overwritten(tmp_path):
    path = tmp_path / "accounts.json"
    path.write_text("{broken", encoding="utf-8")
    accounts.AccountBook(path).sign_in("google:a", "a@example.com", "0" * 16)
    assert [p.read_text(encoding="utf-8") for p in tmp_path.glob("*.broken-*")] == ["{broken"]


def test_the_code_is_traded_with_google_and_any_trouble_is_a_plain_failure(monkeypatch):
    import asyncio
    import httpx
    from types import SimpleNamespace
    config = SimpleNamespace(google_client_id=CLIENT, google_client_secret="fake-secret")
    login = {"nonce": "n1", "verifier": "v1"}
    real, asked = httpx.AsyncClient, {}

    def trade(answer):
        def handler(request):
            asked.update(url=str(request.url), **{k: v[0] for k, v in parse_qs(request.content.decode()).items()})
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setattr(accounts.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
        return asyncio.run(accounts.google_person(config, "code1", SITE + "/auth/google/callback", login))

    assert trade(httpx.Response(200, json={"id_token": id_token("mina", "n1"), "access_token": "x"})) == ("google:mina", "mina@example.com")
    assert asked == {"url": accounts.TOKEN_URL, "code": "code1", "client_id": CLIENT, "client_secret": "fake-secret",
                     "redirect_uri": SITE + "/auth/google/callback", "grant_type": "authorization_code", "code_verifier": "v1"}
    for trouble in (httpx.Response(400, json={"error": "invalid_grant"}), httpx.Response(200, text="<html>"),
                    httpx.Response(200, json={}), httpx.Response(200, json=[]), httpx.ConnectError("down")):
        with pytest.raises(accounts.LoginError):
            trade(trouble)
