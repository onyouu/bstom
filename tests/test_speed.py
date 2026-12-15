"""Each table has its own talking speed: it scales the pause between friends' lines, never the user's turn."""
import asyncio
import time

import pytest
from fastapi.testclient import TestClient

import bstom.app as appmod
from bstom.app import app, settings
from bstom.config import Settings
from bstom.engine import Session
from bstom.models import Decision, Request
from test_conversation_tempo import Dialogue, until


def cfg(tmp_path, **kwargs):
    return Settings(_env_file=None, data_dir=str(tmp_path), **kwargs)


async def first_gap(tmp_path, speed, last_speaker="mio"):
    session = Session("학교", Dialogue(), cfg(tmp_path), speed=speed)
    session.status = "running"
    session.last_finished_at = time.monotonic()
    session.last_finished_text = "x" * 90  # ten seconds of reading at 9 characters a second
    session.last_finished_speaker = last_speaker
    session.begin_speech(Request(session.agents[0], Decision(desire=.8, relevance=.9, novelty=.8, thought="반응", interest="학교"), 0, 0))
    if last_speaker == "user":
        await until(lambda: any(e["type"] == "speech_timing" for e in session.events))
        gap = next(e["data"]["reading_gap_seconds"] for e in session.events if e["type"] == "speech_timing")
    else:
        await until(lambda: any(e["type"] == "turn_gap" for e in session.events))
        gap = next(e["data"]["seconds"] for e in session.events if e["type"] == "turn_gap")
    await session.end()
    return gap


@pytest.mark.asyncio
async def test_speed_scales_the_pause_between_friends(tmp_path):
    slow, normal, fast = [await first_gap(tmp_path / s, s) for s in ("slow", "normal", "fast")]
    assert 9.8 <= normal <= 10
    assert 24.8 <= slow <= 25
    assert 2.8 <= fast <= 3
    # The spread must be easy to feel: slow waits well over twice as long as normal, fast a third of it.
    assert slow >= 2.4 * normal and fast <= normal / 3


def test_long_lines_stay_readable_but_never_stall(tmp_path):
    from bstom.pacing import turn_gap
    settings = cfg(tmp_path)
    assert turn_gap(settings, "slow", "x" * 2000) == 25
    assert turn_gap(settings, "normal", "x" * 2000) == 12
    assert turn_gap(settings, "fast", "x" * 2000) == pytest.approx(3.6)
    assert turn_gap(cfg(tmp_path, turn_pause_seconds=0), "slow", "x" * 90) == 0


@pytest.mark.asyncio
async def test_a_reply_to_the_user_never_waits_at_any_speed(tmp_path):
    assert await first_gap(tmp_path, "slow", last_speaker="user") == 0


def test_unknown_speed_is_refused(tmp_path):
    with pytest.raises(ValueError):
        Session("학교", Dialogue(), cfg(tmp_path), speed="warp")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    with TestClient(app) as local:
        yield local


def test_speed_is_chosen_at_the_start_and_changed_mid_table(client):
    made = client.post("/api/sessions", json={"topic": "축제", "mode": "mock", "speed": "fast"}).json()
    assert made["speed"] == "fast"
    assert client.post(f"/api/sessions/{made['id']}/speed", json={"speed": "slow"}).json() == {"ok": True, "speed": "slow"}
    assert appmod.sessions[made["id"]].speed == "slow"
    assert client.get(f"/api/sessions/{made['id']}").json()["speed"] == "slow"
    assert client.post(f"/api/sessions/{made['id']}/speed", json={"speed": "warp"}).status_code == 422
    client.post(f"/api/sessions/{made['id']}/end")
    assert client.post(f"/api/sessions/{made['id']}/speed", json={"speed": "normal"}).status_code == 409


def test_a_visitor_cannot_change_someone_elses_table(client, monkeypatch):
    made = client.post("/api/sessions", json={"topic": "축제", "mode": "mock"}).json()
    monkeypatch.setattr(settings, "share_open", True)
    monkeypatch.setattr(settings, "share_code", "fake-share-code")
    site = "https://demo-share.trycloudflare.com"
    with TestClient(app, base_url=site, headers={"origin": site}) as stranger:
        stranger.get("/")
        assert stranger.post(f"/api/sessions/{made['id']}/speed", json={"speed": "fast"}).status_code == 404
    client.post(f"/api/sessions/{made['id']}/end")


def test_english_line_reads_faster_per_letter_than_korean():
    from bstom.config import Settings
    from bstom.pacing import turn_gap
    cfg = Settings(_env_file=None)
    korean, english = "가" * 100, "a" * 220
    assert abs(turn_gap(cfg, "normal", korean) - turn_gap(cfg, "normal", english, "en")) < .2
    assert turn_gap(cfg, "normal", english, "en") < turn_gap(cfg, "normal", english)
