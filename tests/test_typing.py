"""While the user types, friends finish the line they are on but start no new one; the hold lapses on its own."""
import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient

from bstom.app import app, settings
from bstom.config import Settings
from bstom.engine import Session
from bstom.llm import MockLLM


def config(tmp_path, **kwargs):
    return Settings(_env_file=None, data_dir=str(tmp_path), bstom_mode="mock", llm_api_key="",
                    **{"reevaluate_seconds": 0.12, "speech_cooldown": 0.05, "mock_chunk_delay": 0.001,
                       "session_max_calls": 400, "turn_pause_seconds": 0, "turn_reading_chars_per_second": 0,
                       "max_autonomous_turns": 0, "unwatched_pause_seconds": 0, **kwargs})


async def until(predicate, timeout=4):
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.005)


def lines(session):
    return [m for m in session.messages if m.speaker != "user" and m.text]


@pytest.mark.asyncio
async def test_no_new_line_starts_while_the_user_types(tmp_path):
    cfg = config(tmp_path, typing_hold_seconds=0.4)
    session = Session("주말 취미", MockLLM(cfg), cfg)
    await session.start()
    try:
        await until(lambda: len(lines(session)) >= 2)

        async def keep_typing():  # the browser refreshes the signal every couple of seconds while the user types
            while True:
                session.set_user_typing(True)
                await asyncio.sleep(0.1)

        typing = asyncio.create_task(keep_typing())
        try:
            await until(lambda: session.active_agent is None)  # the line in progress may finish
            held = len(lines(session))
            await asyncio.sleep(1.2)
            assert len(lines(session)) == held
            assert any(e["type"] == "user_typing" and e["data"]["on"] for e in session.events)
        finally:
            typing.cancel()
        session.set_user_typing(False)
        await until(lambda: len(lines(session)) > held)
    finally:
        await session.end()


@pytest.mark.asyncio
async def test_the_hold_lapses_without_a_refresh(tmp_path):
    cfg = config(tmp_path, typing_hold_seconds=0.3)
    session = Session("주말 취미", MockLLM(cfg), cfg)
    await session.start()
    try:
        await until(lambda: len(lines(session)) >= 1)
        session.set_user_typing(True)
        await until(lambda: session.active_agent is None)
        held = len(lines(session))
        await until(lambda: len(lines(session)) > held, timeout=4)  # a closed tab never freezes the table
    finally:
        await session.end()


@pytest.mark.asyncio
async def test_sending_clears_the_hold_and_friends_answer(tmp_path):
    cfg = config(tmp_path, typing_hold_seconds=30)
    session = Session("주말 취미", MockLLM(cfg), cfg)
    await session.start()
    try:
        await until(lambda: len(lines(session)) >= 1)
        session.set_user_typing(True)
        await session.user_message("돈은 안 들었으면 좋겠어")
        assert not session.user_typing()
        sent = len(session.messages)
        await until(lambda: any(m.speaker != "user" and m.text for m in session.messages[sent:]))
    finally:
        await session.end()


def test_typing_off_switch_and_not_running(tmp_path):
    cfg = config(tmp_path, typing_hold_seconds=0)
    session = Session("x", MockLLM(cfg), cfg)
    session.status = "running"
    session.set_user_typing(True)
    assert not session.user_typing()
    idle = Session("x", MockLLM(config(tmp_path / "b")), config(tmp_path / "b"))
    idle.set_user_typing(True)  # a table that is not running ignores it
    assert not idle.user_typing()


def test_typing_signal_over_the_websocket(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    with TestClient(app) as client:
        sid = client.post("/api/sessions", json={"topic": "카페", "mode": "mock"}).json()["id"]
        client.post(f"/api/sessions/{sid}/message", json={"text": "시작"})
        from bstom.app import sessions
        with client.websocket_connect(f"/ws/{sid}", headers={"origin": "http://testserver"}) as ws:
            ws.receive_json()  # snapshot
            ws.send_text(json.dumps({"type": "typing", "on": True}))
            ws.send_text("not json")
            deadline = time.time() + 3
            while not sessions[sid].user_typing() and time.time() < deadline:
                time.sleep(0.02)
            assert sessions[sid].user_typing()
            ws.send_text(json.dumps({"type": "typing", "on": False}))
            deadline = time.time() + 3
            while sessions[sid].user_typing() and time.time() < deadline:
                time.sleep(0.02)
            assert not sessions[sid].user_typing()
        client.post(f"/api/sessions/{sid}/end")
