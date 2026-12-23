"""The shared visitor spend cap (bstom/spendcap.py). Stand-in providers and fake credentials only; no paid calls."""
import asyncio

import pytest
from fastapi.testclient import TestClient

import bstom.app as appmod
from bstom.app import app, settings
from bstom.credits import Wallet
from bstom.engine import Session
from bstom.models import Message
from bstom.spendcap import SpendCap, period_of
from tests.test_credits import SITE, Talker, book, cfg, wait_for


def test_the_cap_adds_real_cost_and_is_reached_at_the_limit(tmp_path):
    cap = SpendCap(tmp_path / "meta" / "spend_cap.json", limit=0.01)
    assert not cap.reached()
    cap.add(0.006)
    cap.add(-1)        # never subtracts
    cap.add("x")       # ignores junk
    assert not cap.reached() and cap.view()["remaining"] == 0.004
    cap.add(0.004)
    assert cap.reached() and cap.view()["reached"]
    again = SpendCap(tmp_path / "meta" / "spend_cap.json", limit=99)  # the saved limit wins over the env default
    assert again.reached() and again.view()["limit"] == 0.01


def test_zero_means_no_cap_and_the_operator_can_raise_reset_or_change_the_cycle(tmp_path):
    cap = SpendCap(tmp_path / "spend_cap.json")
    cap.add(50)
    assert not cap.reached() and cap.view()["remaining"] is None
    assert cap.configure(limit=10)["reached"]
    assert not cap.configure(limit=60)["reached"]
    view = cap.configure(reset=True)
    assert view["spent"] == 0 and view["limit"] == 60
    cap.add(5)
    view = cap.configure(cycle="day")  # a new cycle starts counting from zero
    assert view["cycle"] == "day" and view["spent"] == 0


def test_a_daily_cap_starts_again_on_a_new_korean_day(tmp_path):
    cap = SpendCap(tmp_path / "spend_cap.json", limit=1, cycle="day")
    cap.add(2)
    assert cap.reached()
    cap.data["period"] = "2000-01-01"  # as if the cap was last used on an earlier day
    assert not cap.reached() and cap.view()["spent"] == 0
    assert period_of("total") == "total" and len(period_of("month")) == 7


@pytest.mark.asyncio
async def test_a_reached_cap_pauses_the_table_after_its_line_and_raising_it_lets_it_go_on(tmp_path):
    cap = SpendCap(tmp_path / "meta" / "spend_cap.json", limit=0.0015)
    provider = Talker()  # each line reports $0.001
    s = Session("테이블", provider, cfg(tmp_path), conversation_style="focused")
    s.wallet = Wallet(book(tmp_path, grant=100), "v1")
    s.spend_cap = cap
    s.messages.append(Message("user", "나", "주제 얘기하자", finished=True))
    await s.start()
    try:
        await wait_for(lambda: s.status == "paused")
        await asyncio.sleep(.2)
        friends = [m for m in s.messages if m.speaker != "user"]
        assert len(friends) == 2 and not any(m.interrupted for m in friends)
        assert s.pause_reason == "spend_cap" and cap.reached()
        assert any(e["type"] == "budget_reached" and e["data"].get("scope") == "spend_cap" for e in s.events)
        await s.resume()
        assert s.status == "paused"  # still over the cap
        cap.configure(limit=1)
        await s.resume()
        assert s.status == "running"
    finally:
        await s.end("test")


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "share_open", True)
    monkeypatch.setattr(settings, "share_code", "fake-share-code")
    monkeypatch.setattr(settings, "dev_email", "dev@example.com")
    monkeypatch.setattr(settings, "openrouter_api_key", "fake-openrouter-key")
    monkeypatch.setattr(settings, "llm_provider", "openrouter")
    monkeypatch.setattr(settings, "decision_provider", "jev")
    monkeypatch.setattr(settings, "jev_backend", "openrouter_jev")
    monkeypatch.setattr(settings, "spend_cap_usd", 10.0)
    monkeypatch.setattr(appmod, "visitors", {})
    monkeypatch.setattr(appmod, "credit_books", {})
    monkeypatch.setattr(appmod, "spend_caps", {})
    monkeypatch.setattr(appmod, "shared_tables", 0)
    with TestClient(app) as local, TestClient(app, base_url=SITE, headers={"origin": SITE}) as guest:
        guest.get("/")
        yield local, guest


def test_the_developer_sees_and_changes_the_cap_and_visitors_only_learn_it_is_full(site):
    local, guest = site
    cap = local.get("/api/dev/credits").json()["spend_cap"]
    assert cap["limit"] == 10 and cap["spent"] == 0 and cap["cycle"] == "total"
    assert guest.put("/api/dev/spend-cap", json={"limit": 100}).status_code == 403
    assert guest.get("/api/credits").json()["service_full"] is False
    appmod.spend_cap().add(10)
    view = guest.get("/api/credits").json()
    assert view["service_full"] is True and "spent" not in view and "limit" not in view
    reply = guest.post("/api/sessions", json={"topic": "주제", "mode": "compatible"})
    assert reply.status_code == 402 and reply.json()["detail"] == "spend_cap"
    assert guest.post("/api/sessions", json={"topic": "주제", "mode": "mock"}).status_code == 201
    raised = local.put("/api/dev/spend-cap", json={"limit": 20}).json()
    assert raised["limit"] == 20 and not raised["reached"]
    assert local.put("/api/dev/spend-cap", json={"reset": True}).json()["spent"] == 0
    assert local.put("/api/dev/spend-cap", json={"cycle": "week"}).status_code == 422
