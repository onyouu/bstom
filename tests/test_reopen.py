"""Ending a table is never final: the user can go on talking at the same table (same lines, friends and memory),
whether they pressed finish or it reached its length limit, even after a server restart."""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

import bstom.app as appmod
from bstom.app import app, settings
from bstom.config import Settings
from bstom.engine import Session
from bstom.llm import MockLLM
from bstom.models import Message


def seeded(tmp_path, **kwargs):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), **kwargs)
    session = Session("축제 부스", MockLLM(cfg), cfg, agent_ids=["naru", "mio"])
    for i, (who, text) in enumerate([("user", "축제 부스 아이디어"), ("naru", "즉석 사진관을 열자"), ("mio", "보물찾기 지도도 좋아")]):
        session.messages.append(Message(who, who, text, finished=True))
    return session


@pytest.mark.asyncio
async def test_an_ended_table_goes_on_with_its_lines_and_a_fresh_length_limit(tmp_path):
    session = seeded(tmp_path, session_max_messages=3)
    session.status = "running"
    await session.end("message_budget")
    assert session.status == "ended"
    assert await session.reopen()
    assert session.status == "running" and len(session.messages) == 3 and session.end_reason is None
    assert session.table_lines() == 0                     # the length limit counts from the reopen
    assert any(e["type"] == "session_reopened" for e in session.events)
    await session.user_message("이번엔 먹거리 부스도 생각해 보자")   # no "session_ended"
    assert session.messages[-1].text == "이번엔 먹거리 부스도 생각해 보자"
    assert not await session.reopen()                     # only an ended table reopens
    await session.end()


@pytest.mark.asyncio
async def test_a_table_rebuilt_from_its_record_keeps_everything(tmp_path):
    session = seeded(tmp_path)
    session.status = "running"
    session.source, session.visitor = "share", "abc"
    await session.end("user")
    record = json.loads(session.history_path.read_text(encoding="utf-8"))
    again = Session.restore(record, MockLLM(session.settings), session.settings)
    assert again.id == session.id and again.history_path == session.history_path
    assert [m.text for m in again.messages] == [m.text for m in session.messages]
    assert [a.id for a in again.agents] == ["naru", "mio"] and again.visitor == "abc" and again.status == "ended"
    assert again.outcome == session.outcome
    assert await again.reopen()
    assert again.status == "running"
    await again.end()


def test_reopen_over_http_after_a_restart_and_only_for_the_owner(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "share_code", "test-code")
    with TestClient(app) as local:
        table = local.post("/api/sessions", json={"topic": "축제 부스", "mode": "mock"}).json()
        sid = table["id"]
        local.post(f"/api/sessions/{sid}/message", json={"text": "부스 아이디어 내 보자"})
        local.post(f"/api/sessions/{sid}/end")
        reopened = local.post(f"/api/sessions/{sid}/reopen").json()
        assert reopened["status"] == "running" and reopened["id"] == sid
        assert any(m["text"] == "부스 아이디어 내 보자" for m in reopened["messages"])
        local.post(f"/api/sessions/{sid}/end")
        # A restart forgets the live table; the saved record brings it back.
        appmod.sessions.pop(sid)
        appmod.owners.pop(sid, None)
        back = local.post(f"/api/sessions/{sid}/reopen")
        assert back.status_code == 200 and back.json()["status"] == "running"
        assert any(m["text"] == "부스 아이디어 내 보자" for m in back.json()["messages"])
        local.post(f"/api/sessions/{sid}/end")
        assert local.post("/api/sessions/not-a-table/reopen").status_code == 404
    tunnel = "https://demo-share.trycloudflare.com"
    with TestClient(app, base_url=tunnel) as visitor:
        visitor.post("/share", data={"code": "test-code"}, headers={"origin": tunnel}, follow_redirects=False)
        appmod.sessions.pop(sid, None)
        assert visitor.post(f"/api/sessions/{sid}/reopen", headers={"origin": tunnel}).status_code == 404
