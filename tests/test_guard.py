"""Brakes against abuse (bstom/guard.py), safe headers and the first-visit coupon. No paid calls."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import bstom.app as appmod
from bstom.app import app, settings
from bstom.guard import Limiter, address_of
from developer import sign_in_developer

SITE = "https://demo-share.trycloudflare.com"
HOME, CAFE = ("8.8.8.8", 50000), ("9.9.9.9", 50000)
TABLE = {"topic": "주제", "mode": "compatible", "replace_active": True}


@pytest.fixture
def site(tmp_path, monkeypatch):
    for key, value in {"data_dir": str(tmp_path), "share_code": "", "share_open": True, "dev_email": "dev@example.com",
                       "bstom_mode": "compatible", "openrouter_api_key": "fake", "llm_provider": "openrouter"}.items():
        monkeypatch.setattr(settings, key, value)
    for name in ("visitors", "sessions", "owners", "account_books", "credit_books", "spend_caps"):
        monkeypatch.setattr(appmod, name, {})
    monkeypatch.setattr(appmod, "limiter", Limiter())
    monkeypatch.setattr(appmod, "live", appmod.mock)
    with TestClient(app, base_url=SITE) as running:
        def browser(client=HOME, url=SITE):
            page = TestClient(app, base_url=url, headers={"origin": url}, client=client)
            page.portal = running.portal
            page.get("/")
            return page
        yield browser


def test_limits_count_per_address_and_forget_with_time():
    limiter = Limiter()
    assert [limiter.allow("t", "a", 2, 60, now=100) for _ in range(3)] == [True, True, False]
    assert limiter.allow("t", "b", 2, 60, now=100) and limiter.allow("t", "a", 2, 60, now=161)
    assert all(limiter.allow("g", "a", 1, 60, item="same", now=100) for _ in range(3))
    assert not limiter.allow("g", "a", 1, 60, item="other", now=100)
    assert all(limiter.allow("t", None, 1, 60) and limiter.allow("off", "a", 0, 60) for _ in range(3))


def test_private_networks_are_not_counted_and_an_ipv6_home_is_one_address():
    of = lambda host: address_of(SimpleNamespace(client=SimpleNamespace(host=host)))
    assert [of(h) for h in ("127.0.0.1", "192.168.0.7", "172.18.0.1", "::1", "testclient")] == [None] * 5
    assert of("8.8.8.8") == of("::ffff:8.8.8.8") == "8.8.8.8"
    assert of("2001:4860:4860::1") == of("2001:4860:4860::2") == "2001:4860:4860::/64"


def test_new_private_windows_cannot_keep_opening_tables(site, monkeypatch):
    monkeypatch.setattr(settings, "guard_guests_per_day", 2)
    first, second, third = site(), site(), site()
    assert [p.post("/api/sessions", json=TABLE).status_code for p in (first, second, first)] == [201] * 3
    reply = third.post("/api/sessions", json=TABLE)
    assert reply.status_code == 429 and reply.json()["detail"] == "too_many_guests"
    assert site(CAFE).post("/api/sessions", json=TABLE).status_code == 201  # another address is not affected
    sign_in_developer(third, "someone@example.com")
    assert third.post("/api/sessions", json=TABLE).status_code == 201       # nor is a signed-in person


def test_tables_and_messages_have_a_pace(site, monkeypatch):
    monkeypatch.setattr(settings, "guard_tables_per_hour", 2)
    monkeypatch.setattr(settings, "guard_messages_per_minute", 2)
    page = site()
    made = [page.post("/api/sessions", json=TABLE) for _ in range(3)]
    assert [r.status_code for r in made] == [201, 201, 429] and made[2].json()["detail"] == "too_many_tables"
    said = [page.post(f"/api/sessions/{made[1].json()['id']}/message", json={"text": "안녕"}) for _ in range(3)]
    assert [r.status_code for r in said] == [200, 200, 429] and said[2].json()["detail"] == "too_many_messages"


def test_floods_and_huge_bodies_are_refused_early(site, monkeypatch):
    page = site()
    assert page.post("/api/feedback", content=b"x" * 70000).status_code == 413
    assert page.post("/api/feedback", content=iter([b"x" * 10])).status_code == 411
    monkeypatch.setattr(settings, "guard_requests_per_minute", 3)
    codes = [page.get("/api/config").status_code for _ in range(6)]
    assert codes[-1] == 429 and page.get("/").status_code == 200


def test_entry_codes_cannot_be_guessed_forever(site, monkeypatch):
    monkeypatch.setattr(settings, "share_open", False)
    monkeypatch.setattr(settings, "share_code", "fake-share-code")
    page = site()
    tries = [page.post("/share", data={"code": f"wrong{i}"}).status_code for i in range(10)]
    assert tries == [403] * 8 + [429] * 2
    assert page.post("/share", data={"code": "fake-share-code"}, follow_redirects=False).status_code == 429
    assert site(CAFE).post("/share", data={"code": "fake-share-code"}, follow_redirects=False).status_code == 303


def test_quiet_tables_make_room_and_can_be_opened_again(site, monkeypatch):
    monkeypatch.setattr(settings, "max_open_tables", 10)
    pages = [site((f"8.8.4.{i}", 1)) for i in range(1, 14)]
    ids = [p.post("/api/sessions", json=TABLE).json()["id"] for p in pages]
    assert len(appmod.sessions) <= 10 and ids[0] not in appmod.sessions and ids[-1] in appmod.sessions


def test_going_on_with_a_table_does_not_depend_on_other_peoples_tables(site):
    page = site()
    mine = page.post("/api/sessions", json=TABLE).json()["id"]
    page.post(f"/api/sessions/{mine}/message", json={"text": "안녕"})
    page.post(f"/api/sessions/{mine}/end")
    others = [site((f"8.8.4.{i}", 1)) for i in range(1, 7)]
    assert all(p.post("/api/sessions", json=TABLE).status_code == 201 for p in others)
    assert page.post(f"/api/sessions/{mine}/reopen").status_code == 200


def test_every_answer_carries_safe_headers_and_no_api_list(site):
    page = site()
    for path in ("/", "/privacy", "/api/config", "/static/prototype/app.js", "/nowhere"):
        head = page.get(path).headers
        assert head["x-frame-options"] == "DENY" and head["x-content-type-options"] == "nosniff"
        assert head["strict-transport-security"] and head["referrer-policy"] == "same-origin"
        assert "'unsafe" not in head["content-security-policy"]
    policy = page.get("/").headers["content-security-policy"]
    assert "wss://demo-share.trycloudflare.com;" in policy and " wss:;" not in policy
    assert [page.get(p).status_code for p in ("/docs", "/redoc", "/openapi.json")] == [404] * 3


def test_a_table_takes_a_bounded_number_of_viewers(site, monkeypatch):
    monkeypatch.setattr(appmod, "MAX_VIEWERS", 1)
    page = site()
    table = page.post("/api/sessions", json=TABLE).json()["id"]
    with page.websocket_connect(f"wss://demo-share.trycloudflare.com/ws/{table}") as one:
        assert one.receive_json()["type"] == "snapshot"
        with pytest.raises(WebSocketDisconnect), page.websocket_connect(f"wss://demo-share.trycloudflare.com/ws/{table}") as two:
            two.receive_json()


def make_welcome(site, **extra):
    boss = site(CAFE)
    sign_in_developer(boss)
    reply = boss.post("/api/dev/coupons", json={"credits": 100, "max_uses": 0, "code": "WELCOME", "welcome": True, **extra})
    assert reply.status_code == 201
    return boss


def test_only_browsers_that_come_after_it_was_made_are_offered_the_welcome_coupon(site):
    old = site()
    who = old.cookies["bstom_share"].partition(".")[0]
    appmod.visitors[who]["first_seen"] -= 60
    make_welcome(site)
    assert "welcome" not in old.get("/api/credits").json()
    assert old.post("/api/credits/redeem", json={"code": "welcome"}).json()["detail"] == "coupon_first_visit_only"
    new = site()
    assert new.get("/api/credits").json()["welcome"] == {"code": "WELCOME", "credits": 100}
    got = new.post("/api/credits/redeem", json={"code": "WELCOME"}).json()
    assert got["added"] == 100 and got["remaining"] == got["grant"] + 100
    assert "welcome" not in new.get("/api/credits").json()
    assert new.post("/api/credits/redeem", json={"code": "WELCOME"}).json()["detail"] == "coupon_already_used"


def test_the_welcome_coupon_stops_when_disabled_used_up_or_taken_too_often_from_one_address(site, monkeypatch):
    monkeypatch.setattr(settings, "guard_welcome_per_day", 1)
    boss = make_welcome(site, max_uses=2)
    assert site().post("/api/credits/redeem", json={"code": "WELCOME"}).status_code == 200
    assert site().post("/api/credits/redeem", json={"code": "WELCOME"}).json()["detail"] == "welcome_limit"
    assert "welcome" in site(("8.8.4.4", 1)).get("/api/credits").json()
    assert site(("8.8.4.4", 1)).post("/api/credits/redeem", json={"code": "WELCOME"}).status_code == 200
    assert "welcome" not in site(("8.8.4.5", 1)).get("/api/credits").json()  # both uses are gone
    boss.post("/api/dev/coupons", json={"credits": 50, "max_uses": 0, "code": "WELCOME2", "welcome": True})
    boss.post("/api/dev/coupons/WELCOME2/disable")
    assert "welcome" not in site(("8.8.4.6", 1)).get("/api/credits").json()


def test_looking_at_credits_does_not_write_a_wallet(site):
    site().get("/api/credits")
    assert appmod.credit_book().data["wallets"] == {}
