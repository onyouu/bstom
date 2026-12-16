"""Credits (one friend line on screen = one credit, a daily or monthly grant + coupon credits) and coupons.
Stand-in providers and fake credentials only; no paid calls."""
import asyncio
import time

import pytest
from fastapi.testclient import TestClient

import bstom.app as appmod
from bstom.app import app, settings
from bstom.config import Settings
from bstom.credits import CreditBook, Wallet, next_reset, period
from bstom.engine import Session
from bstom.models import Decision, Message

SITE = "https://demo-share.trycloudflare.com"
DEC_2026 = time.mktime((2026, 12, 15, 12, 0, 0, 0, 0, -1))
JAN_2027 = time.mktime((2027, 1, 2, 12, 0, 0, 0, 0, -1))


def book(tmp_path, grant=5, cycle="month"):
    return CreditBook(tmp_path / "meta" / "credits.json", grant, cycle)


def test_the_grant_is_spent_first_then_coupon_credits(tmp_path):
    b = book(tmp_path, grant=3)
    b.grant("v1", 2)
    assert b.remaining("v1") == 5
    view = b.spend("v1", 4)
    assert view["grant_left"] == 0 and view["bonus"] == 1 and view["remaining"] == 1
    assert b.spend("v1", 3)["remaining"] == 0  # never below zero


def test_the_monthly_grant_refills_each_month_and_coupon_credits_stay(tmp_path):
    b = book(tmp_path, grant=3)
    b.grant("v1", 2)
    with b.lock:
        entry = b.wallet("v1", DEC_2026)
    entry["used"] = 3
    assert period(DEC_2026) == "2026-12" and period(JAN_2027) == "2027-01"
    with b.lock:
        entry = b.wallet("v1", JAN_2027)
    assert entry["used"] == 0 and entry["bonus"] == 2
    assert next_reset(DEC_2026) > DEC_2026


def test_the_daily_grant_refills_at_korean_midnight_and_coupon_credits_stay(tmp_path):
    b = book(tmp_path, grant=100, cycle="day")
    b.grant("v1", 2)
    day1 = 1797346800 + 3600            # 2026-12-16 01:00 KST
    with b.lock:
        entry = b.wallet("v1", day1)
    entry["used"] = 100
    assert period(day1, "day") == "2026-12-16" and period(day1 + 22 * 3600, "day") == "2026-12-16"
    assert next_reset(day1, "day") == 1797346800 + 86400
    with b.lock:
        entry = b.wallet("v1", day1 + 23 * 3600)   # 2026-12-17 00:00 KST
    assert entry["used"] == 0 and entry["bonus"] == 2


def test_the_book_is_saved_and_the_grant_and_cycle_can_be_changed(tmp_path):
    b = book(tmp_path, grant=3)
    b.spend("v1", 2)
    b.configure(grant=10)
    again = book(tmp_path, grant=3)
    assert again.grant_size == 10 and again.remaining("v1") == 8
    again.configure(cycle="day")
    assert book(tmp_path, grant=3).cycle == "day" and again.remaining("v1") == 10   # a new cycle: refilled
    with pytest.raises(ValueError):
        again.configure(cycle="week")


def test_an_older_monthly_amount_in_the_book_is_not_read(tmp_path):
    path = tmp_path / "meta" / "credits.json"
    path.parent.mkdir(parents=True)
    path.write_text('{"config": {"monthly": 300}, "wallets": {}, "coupons": {}}', encoding="utf-8")
    b = CreditBook(path, 100, "day")
    assert b.grant_size == 100 and b.cycle == "day" and b.remaining("v1") == 100


def test_a_coupon_adds_credits_once_per_visitor_until_used_up(tmp_path):
    b = book(tmp_path, grant=0)
    coupon = b.create_coupon(50, max_uses=2, note="테스트")
    code = coupon["code"]
    assert b.redeem("v1", code.lower().replace("-", " "))["added"] == 50
    assert b.remaining("v1") == 50
    with pytest.raises(ValueError, match="coupon_already_used"):
        b.redeem("v1", code)
    b.redeem("v2", code)
    with pytest.raises(ValueError, match="coupon_used_up"):
        b.redeem("v3", code)
    assert b.coupons()[0]["uses"] == 2


def test_expired_disabled_and_unknown_coupons_are_refused(tmp_path):
    b = book(tmp_path)
    old = b.create_coupon(10, expires_days=1, now=time.time() - 2 * 86400)
    with pytest.raises(ValueError, match="coupon_expired"):
        b.redeem("v1", old["code"])
    named = b.create_coupon(10, code="welcome-2026")
    with pytest.raises(ValueError, match="coupon_code_taken"):
        b.create_coupon(10, code="WELCOME 2026")
    assert b.disable_coupon("WELCOME2026")
    with pytest.raises(ValueError, match="coupon_not_found"):
        b.redeem("v1", named["code"])


def test_guessing_codes_is_slowed_down(tmp_path):
    b = book(tmp_path)
    real = b.create_coupon(10)
    for i in range(8):
        with pytest.raises(ValueError, match="coupon_not_found"):
            b.redeem("v1", f"NOPE{i}")
    with pytest.raises(ValueError, match="coupon_too_many_tries"):
        b.redeem("v1", real["code"])
    assert b.redeem("v2", real["code"])["added"] == 10  # another visitor is not affected


# ---- the engine charges lines that reach the screen and stops when the credits run out ----------------------

def cfg(tmp_path, **kwargs):
    base = dict(_env_file=None, data_dir=str(tmp_path), jev_api_key="fake", reevaluate_seconds=.05, speech_cooldown=0,
                turn_pause_seconds=0, turn_reading_chars_per_second=0, brainstorm_pause_seconds=.05, max_autonomous_turns=0,
                adaptive_prefetch=False, quiet=False)
    return Settings(**{**base, **kwargs})


class Talker:
    """Bills one decision and one speech call per line, like the real pipeline."""
    def __init__(self):
        self.speech = 0
        self.decisions = 0

    async def decide_all(self, session):
        record = session.open_call("decision", "stub")
        self.decisions += 1
        session.close_call(record, "ok")
        last = session.messages[-1].speaker if session.messages else ""
        speaker = "sol" if last == "naru" else "naru"
        return {a.id: Decision(desire=.9 if a.id == speaker else .1, relevance=.9, novelty=.5,
                               thought="말" if a.id == speaker else "", interest="") for a in session.agents}

    async def stream(self, agent, view, decision, session):
        record = session.open_call("speech", "stub")
        record.usage = {"cost": 0.001}
        self.speech += 1
        try:
            for part in ("이건 ", "끝까지 ", "말하는 줄이야."):
                await asyncio.sleep(.03)
                yield part
        finally:
            session.close_call(record, "ok")


async def wait_for(check, seconds=5):
    async with asyncio.timeout(seconds):
        while not check():
            await asyncio.sleep(.02)


@pytest.mark.asyncio
async def test_lines_cost_one_credit_each_and_the_last_line_finishes_before_the_table_waits(tmp_path):
    b = book(tmp_path, grant=2)
    provider = Talker()
    s = Session("테이블", provider, cfg(tmp_path), conversation_style="focused")
    s.wallet = Wallet(b, "v1")
    s.messages.append(Message("user", "나", "주제 얘기하자", finished=True))
    await s.start()
    try:
        await wait_for(lambda: s.status == "paused")
        await asyncio.sleep(.2)
        friends = [m for m in s.messages if m.speaker != "user"]
        assert len(friends) == 2 and not any(m.interrupted for m in friends)
        assert all(m.text == "이건 끝까지 말하는 줄이야." for m in friends)
        assert s.pause_reason == "credits" and provider.speech == 2 and b.remaining("v1") == 0
        assert s.snapshot()["credits"]["remaining"] == 0
        assert any(e["type"] == "budget_reached" and e["data"].get("scope") == "credits" for e in s.events)
        assert sum(e["type"] == "credits" for e in s.events) == 2
        await s.resume()
        assert s.status == "paused"  # no credits, no resume
        b.grant("v1", 1)
        await s.resume()
        assert s.status == "running"
        await wait_for(lambda: s.status == "paused")
        assert len([m for m in s.messages if m.speaker != "user"]) == 3 and provider.speech == 3
    finally:
        await s.end("test")


@pytest.mark.asyncio
async def test_a_table_without_a_wallet_is_not_charged(tmp_path):
    provider = Talker()
    s = Session("테이블", provider, cfg(tmp_path), conversation_style="focused")
    s.messages.append(Message("user", "나", "주제 얘기하자", finished=True))
    await s.start()
    try:
        await wait_for(lambda: provider.speech >= 3)
        assert s.status == "running" and s.snapshot()["credits"] is None
    finally:
        await s.end("test")


# ---- API --------------------------------------------------------------------------------------------------

@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "share_open", True)
    monkeypatch.setattr(settings, "share_code", "fake-share-code")
    monkeypatch.setattr(settings, "dev_key", "fake-dev-key")
    monkeypatch.setattr(settings, "credits_grant", 100)
    monkeypatch.setattr(settings, "credits_cycle", "day")
    monkeypatch.setattr(settings, "openrouter_api_key", "fake-openrouter-key")
    monkeypatch.setattr(settings, "llm_provider", "openrouter")
    monkeypatch.setattr(settings, "decision_provider", "jev")
    monkeypatch.setattr(settings, "jev_backend", "openrouter_jev")
    monkeypatch.setattr(appmod, "visitors", {})
    monkeypatch.setattr(appmod, "credit_books", {})
    monkeypatch.setattr(appmod, "shared_tables", 0)
    with TestClient(app) as local, TestClient(app, base_url=SITE, headers={"origin": SITE}) as guest:
        guest.get("/")
        yield local, guest


def test_a_visitor_sees_credits_and_this_pc_is_free(site):
    local, guest = site
    assert local.get("/api/credits").json() == {"enabled": False}
    view = guest.get("/api/credits").json()
    assert view["enabled"] and view["remaining"] == 100 and view["per_line"] == 1
    assert view["cycle"] == "day" and view["grant"] == 100 and view["resets_at"] > time.time()


def test_coupons_are_made_by_the_developer_and_redeemed_by_visitors(site):
    local, guest = site
    assert guest.post("/api/dev/coupons", json={"credits": 100}).status_code == 403
    coupon = local.post("/api/dev/coupons", json={"credits": 100, "max_uses": 0, "note": "친구들"}).json()
    reply = guest.post("/api/credits/redeem", json={"code": coupon["code"]})
    assert reply.status_code == 200 and reply.json()["remaining"] == 200 and reply.json()["added"] == 100
    again = guest.post("/api/credits/redeem", json={"code": coupon["code"]})
    assert again.status_code == 400 and again.json()["detail"] == "coupon_already_used"
    listing = local.get("/api/dev/credits").json()
    assert listing["coupons"][0]["uses"] == 1 and listing["wallets"][0]["bonus"] == 100
    assert local.post(f"/api/dev/coupons/{coupon['code']}/disable").json() == {"ok": True}


def test_a_visitor_without_credits_cannot_open_a_model_table(site):
    local, guest = site
    assert local.put("/api/dev/credits/config", json={"grant": 0}).json() == {"grant": 0, "cycle": "day"}
    assert local.put("/api/dev/credits/config", json={"cycle": "week"}).status_code == 422
    body = {"topic": "주제", "mode": "compatible"}
    reply = guest.post("/api/sessions", json=body)
    assert reply.status_code == 402 and reply.json()["detail"] == "credits_exhausted"
    assert guest.post("/api/sessions", json={"topic": "주제", "mode": "mock"}).status_code == 201
    visitor = local.get("/api/dev/credits").json()["wallets"][0]["visitor"]
    local.post("/api/dev/credits/grant", json={"visitor": visitor, "credits": 5})
    table = guest.post("/api/sessions", json={**body, "replace_active": True})
    assert table.status_code == 201 and table.json()["credits"]["remaining"] == 5
    guest.delete(f"/api/sessions/{table.json()['id']}")


def test_a_browser_with_the_developer_key_is_free(site):
    _, guest = site
    assert guest.get("/api/credits").json()["enabled"]
    guest.post("/api/dev/login", json={"key": "fake-dev-key"})
    assert guest.get("/api/credits").json() == {"enabled": False}
