"""The door for other people's AI assistants (bstom/agentdoor.py) and the OpenClaw skill. No paid calls."""
import importlib.util
import json
import re
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import bstom.app as appmod
from bstom.agentdoor import MAX_SAYS, DoorCap
from bstom.app import app, settings
from bstom.guard import Limiter
from bstom.memory import PastTables, owner_of
from developer import sign_in_developer

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://demo-share.trycloudflare.com"
ASK = {"topic": "Name ideas for a book swap", "agent": "OpenClaw assistant", "owner_agreed": True}


@pytest.fixture
def door(tmp_path, monkeypatch):
    for key, value in {"data_dir": str(tmp_path), "share_code": "", "share_open": True, "dev_email": "dev@example.com",
                       "bstom_mode": "compatible", "openrouter_api_key": "fake", "llm_provider": "openrouter",
                       "mock_chunk_delay": 0, "agent_spend_cap_usd": 1.0}.items():
        monkeypatch.setattr(settings, key, value)
    for name in ("visitors", "sessions", "owners", "account_books", "credit_books", "spend_caps"):
        monkeypatch.setattr(appmod, name, {})
    monkeypatch.setattr(appmod, "limiter", Limiter())
    monkeypatch.setattr(appmod, "agent_says", {})
    monkeypatch.setattr(appmod, "shared_tables", 0)
    monkeypatch.setattr(appmod, "live", appmod.mock)
    # No Origin header and no cookie jar in use, like curl.
    with TestClient(app, base_url=SITE, client=("8.8.8.8", 50000)) as curl:
        yield curl


def opened(curl, **more):
    reply = curl.post("/api/agent/tables", json={**ASK, **more})
    assert reply.status_code == 201, reply.text
    data = reply.json()
    return f"/api/agent/tables/{data['table']}", {"x-table-key": data["key"]}, data


def test_closed_until_it_has_a_budget(door, monkeypatch):
    monkeypatch.setattr(settings, "agent_spend_cap_usd", 0.0)
    assert door.get("/api/agent").json()["open"] is False
    reply = door.post("/api/agent/tables", json=ASK)
    assert (reply.status_code, reply.json()["detail"]) == (503, "closed") and not appmod.sessions


def test_the_cap_treats_zero_as_closed(tmp_path):
    cap = DoorCap(tmp_path / "agent_cap.json", 0)
    assert cap.reached()
    cap.configure(limit=1)
    assert not cap.reached()
    cap.add(1)
    assert cap.reached()


def test_an_assistant_needs_its_owners_yes_and_a_name(door):
    reply = door.post("/api/agent/tables", json={**ASK, "owner_agreed": False})
    assert (reply.status_code, reply.json()["detail"]) == (403, "ask_your_owner_first")
    assert door.post("/api/agent/tables", json={**ASK, "agent": "  "}).status_code == 422
    assert door.post("/api/agent/tables", json={"topic": "x", "owner_agreed": True}).status_code == 422
    assert not appmod.sessions


def test_open_listen_speak_and_take_the_summary_home(door):
    url, key, first = opened(door, message="We meet monthly.")
    assert [line["text"] for line in first["lines"]] == ["We meet monthly."] and first["lines"][0]["who"] == "you"
    seen, after, until = [], first["next"], time.time() + 20
    while time.time() < until and len(seen) < 2:
        news = door.get(url, params={"after": after, "wait": 1}, headers=key).json()
        assert all(line["n"] >= after for line in news["lines"])
        seen, after = seen + news["lines"], news["next"]
    assert len(seen) >= 2 and len({line["n"] for line in seen}) == len(seen) and all(line["who"] != "you" for line in seen)
    said = door.post(url + "/say", json={"text": "Shorter names please"}, headers=key)
    assert said.json() == {"ok": True, "lines_left": MAX_SAYS - 1}
    last = door.post(url + "/end", params={"after": after}, headers=key).json()
    assert last["state"] == "ended" and last["summary"]["text"]
    assert "Shorter names please" in [line["text"] for line in last["lines"]]
    reply = door.post(url + "/say", json={"text": "more"}, headers=key)
    assert (reply.status_code, reply.json()["detail"]) == (409, "table_ended")


def test_only_the_tables_own_key_opens_it(door):
    url, key, _ = opened(door)
    _, other, _ = opened(door)
    for headers in ({}, {"x-table-key": "guess"}, {"x-table-key": "é".encode()}, other):
        assert door.get(url, headers=headers).status_code == 404
        assert door.post(url + "/say", json={"text": "hi"}, headers=headers).status_code == 404
        assert door.post(url + "/end", headers=headers).status_code == 404
    assert door.get(url, headers=key).status_code == 200
    # A person in a browser cannot reach it either.
    person = url.replace("/agent/tables", "/sessions")
    assert door.get(person).status_code == 404 and door.get("/api/sessions").json() == []


def test_an_assistant_is_not_a_visitor_and_spends_its_own_budget(door):
    url, key, data = opened(door)
    reply = door.get(url, headers=key)
    assert "set-cookie" not in reply.headers and appmod.visitors == {}
    session = appmod.sessions[data["table"]]
    assert session.spend_cap is appmod.agent_cap() and session.spend_cap is not appmod.spend_cap()
    assert session.wallet is None and appmod.shared_tables == 0
    appmod.agent_cap().add(1)
    assert appmod.spend_cap().view()["spent"] == 0
    assert door.post(url + "/say", json={"text": "hi"}, headers=key).json()["detail"] == "closed"
    assert door.get("/api/agent").json()["open"] is False


def test_its_table_is_remembered_by_nobody(door, tmp_path):
    url, key, data = opened(door, message="The blue lighthouse festival plan")
    door.post(url + "/end", headers=key)
    record = json.loads((tmp_path / f"{data['table']}.json").read_text(encoding="utf-8"))
    assert record["source"] == "agent" and record["visitor"] is None and owner_of(record) is None
    assert data["key"] not in (tmp_path / f"{data['table']}.json").read_text(encoding="utf-8")
    assert PastTables.load(str(tmp_path), "local", "x").tables == []
    assert PastTables.load(str(tmp_path), "agent", "x").tables == []


def test_limits_per_address_per_day_per_table_and_at_once(door, monkeypatch):
    monkeypatch.setattr(settings, "agent_tables_per_address", 2)
    url, key, _ = opened(door)
    opened(door)
    assert door.post("/api/agent/tables", json=ASK).json()["detail"] == "your_tables_used_up_today"
    monkeypatch.setattr(settings, "agent_tables_per_day", 2)
    assert door.post("/api/agent/tables", json=ASK).json()["detail"] == "full_today"
    assert door.get("/api/agent").json()["open"] is False
    monkeypatch.setattr(appmod, "MAX_TALKING", 0)
    assert door.post("/api/agent/tables", json=ASK).json()["detail"] == "busy_try_later"
    appmod.agent_says[url.rsplit("/", 1)[1]] = MAX_SAYS
    assert door.post(url + "/say", json={"text": "hi"}, headers=key).json()["detail"] == "no_lines_left"


def test_reading_wakes_a_table_that_paused_because_nobody_looked(door):
    url, key, data = opened(door)
    session = appmod.sessions[data["table"]]
    door.portal.call(session.pause, "no_viewer")
    assert door.get(url, headers=key).json()["state"] == "talking" and session.status == "running"


def test_only_the_developer_changes_the_budget(door):
    assert door.get("/api/dev/agents").status_code == 403
    assert door.put("/api/dev/agents", json={"limit": 50}).status_code == 403
    sign_in_developer(door)
    assert door.get("/api/dev/agents").json()["limit"] == 1
    assert door.put("/api/dev/agents", json={"limit": 0}, headers={"origin": SITE}).json()["reached"] is True


REVIEW = {"owner": "partly", "owner_words": "Too many jokes", "liked": "Short names", "missing": "", "owner_agreed": True}


def test_one_review_per_finished_table_even_after_a_restart(door, tmp_path):
    url, key, data = opened(door)
    send = lambda headers=key, **more: door.post(url + "/review", json={**REVIEW, **more}, headers=headers)
    assert send().json()["detail"] == "end_the_table_first"
    door.post(url + "/end", headers=key)
    appmod.sessions.clear()  # what a restart leaves: the saved record only
    appmod.agent_cap().configure(limit=0)
    assert send(headers={}).status_code == 404 and send(headers={"x-table-key": "guess"}).status_code == 404
    assert send(owner_agreed=False).json()["detail"] == "ask_your_owner_first"
    assert send(owner=None, owner_words=" ", liked="").json()["detail"] == "review_empty"
    assert send(owner="great").status_code == 422 and send(liked="x" * 301).status_code == 422
    assert send().status_code == 201 and send().json()["detail"] == "already_reviewed"
    assert door.get("/api/dev/agents").status_code == 403
    sign_in_developer(door)
    view = door.get("/api/dev/agents").json()
    assert view["owners"] == {"useful": 0, "partly": 1, "not_useful": 0}
    row = view["reviews"][0]
    assert (row["table"], row["agent"], row["topic"], row["owner_words"], row["liked"]) == (
        data["table"], ASK["agent"], ASK["topic"], "Too many jokes", "Short names")
    with (tmp_path / "agent_reviews.jsonl").open("a", encoding="utf-8") as out:
        out.write("broken\n")
    assert len(door.get("/api/dev/agents").json()["reviews"]) == 1


def test_the_daily_report_keeps_assistants_apart(tmp_path):
    spec = importlib.util.spec_from_file_location("usage_report", ROOT / "tools" / "usage_report.py")
    report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report)
    (tmp_path / "a.json").write_text(json.dumps({"source": "agent", "visitor": None}), encoding="utf-8")
    now = time.time()
    rows = [{"type": "session_started", "timestamp": now}, {"type": "user_spoke", "timestamp": now},
            {"type": "usage", "timestamp": now, "data": {"cost": .02, "call": "speech"}}]
    (tmp_path / "a.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    seen = report.table_stats(str(tmp_path), now - 9, now + 9)
    (tmp_path / "agent_reviews.jsonl").write_text(json.dumps({"at": now, "table": "a", "owner": "useful"}), encoding="utf-8")
    assert report.agent_reviews(str(tmp_path), now - 9, now + 9) == {"useful": 1, "partly": 0, "not_useful": 0, None: 0}
    assert (seen["agent_tables"], seen["agent_cost"], seen["visitor_tables"], seen["visitors"]) == (1, .02, 0, set())


def test_the_skill_matches_the_server():
    text = (ROOT / "openclaw" / "bstom" / "SKILL.md").read_text(encoding="utf-8")
    front = text.split("---")[1]
    description = re.search(r"^description: (.+)$", front, re.M).group(1)
    assert re.search(r"^name: bstom$", front, re.M) and len(description) < 160
    source = (ROOT / "bstom" / "app.py").read_text(encoding="utf-8")
    for code in ("ask_your_owner_first", "closed", "full_today", "your_tables_used_up_today", "busy_try_later",
                 "no_lines_left", "table_ended", "table_not_found", "end_the_table_first", "already_reviewed", "review_empty"):
        assert f"`{code}`" in text and f'"{code}"' in source, code
    example, review = map(json.loads, re.findall(r"```json\n(.+?)```", text, re.S))
    assert set(review) == set(appmod.AgentReview.model_fields) and appmod.AgentReview(**review).owner == "partly"
    assert appmod.AgentTable(**example).owner_agreed and f"; {MAX_SAYS} is the limit" in text
    assert not re.search(r"@(gmail|naver)|sk-or-|GOCSPX", text)
