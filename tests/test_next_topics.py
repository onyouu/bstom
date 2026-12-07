"""'이건 어때요?' next topics after a table ends, and the visitor feedback box."""
import json

import pytest
from fastapi.testclient import TestClient

from bstom.app import app, settings
from bstom.nexttopics import fallback_topics, parse_topics
from bstom.outcome import Ledger
from test_outcome import Writer, seeded


LINES = [{"speaker": "user", "name": "나", "text": "급식 잔반 줄이기"},
         {"speaker": "mint", "name": "민트", "text": "식판에 칸마다 눈금 테이프를 붙이자."},
         {"speaker": "purple", "name": "보라", "text": "근데 식판 테이프는 세척하다가 다 떨어질 텐데."},
         {"speaker": "pink", "name": "핑크", "text": "그럼 눈금을 식판에 새겨 버리자."}]


def test_the_best_three_are_kept_with_the_real_line_each_grew_from():
    ledger = Ledger(LINES, topic="급식 잔반 줄이기")
    raw = "```json\n" + json.dumps({"candidates": [
        {"topic": "급식 잔반 줄이기", "kind": "deepen", "from_turn": 2, "hook": "원래 주제"},
        {"topic": "식판에 새긴 눈금이 세척에도 남게 하려면 어떤 방법이 있을까?", "kind": "resolve", "from_turn": 3, "hook": "보라의 반론"},
        {"topic": "학생이 직접 먹을 양을 고르게 하려면 배식을 어떻게 바꿀까?", "kind": "widen", "from_turn": "T4", "hook": "새 관점"},
        {"topic": "눈금 식판을 한 반에서 먼저 써 보려면 무엇이 필요할까?", "kind": "deepen", "from_turn": 4, "hook": "바로 해 보기"},
        {"topic": "식판에 새긴 눈금이 세척에도 남게 하려면 어떤 방법이 있을까?", "kind": "odd", "from_turn": 99, "hook": "중복"}],
        "best": [1, 3, 0, 7]}, ensure_ascii=False) + "\n```"
    topics = parse_topics(raw, ledger)
    assert [t["kind"] for t in topics] == ["resolve", "deepen", "widen"]  # the picks, the repeat of the topic dropped
    assert topics[0]["source"] == {"turn": 3, "speaker": "purple", "name": "보라", "text": "근데 식판 테이프는 세척하다가 다 떨어질 텐데."}
    assert topics[2]["source"]["turn"] == 4
    with pytest.raises(ValueError):
        parse_topics("모르겠어요", ledger)


def test_without_a_model_the_ledger_still_offers_where_to_go_next():
    topics = fallback_topics(Ledger(LINES, topic="급식 잔반 줄이기"))
    assert 1 <= len(topics) <= 3 and all(t["topic"] and t["hook"] and t["kind"] for t in topics)
    assert any(t["kind"] == "resolve" and t["source"]["name"] == "보라" for t in topics)
    assert all(t["topic"].startswith("급식 잔반 줄이기") for t in topics)  # each one makes sense on its own


@pytest.mark.asyncio
async def test_a_finished_table_asks_once_and_keeps_the_answer(tmp_path):
    reply = json.dumps({"candidates": [{"topic": "사진 칸을 먼저 보내는 규칙은 어떻게 정할까?", "kind": "deepen", "from_turn": 3, "hook": "T3"},
                                       {"topic": "편지 칸을 줄이면 무엇을 잃게 될까?", "kind": "resolve", "from_turn": 5, "hook": "T5"}],
                        "best": [0, 1]}, ensure_ascii=False)
    provider = Writer(reply)
    session = seeded(tmp_path, provider)
    session.status = "running"
    assert await session.suggest_next() == []  # nothing is suggested while the friends are still talking
    await session.end("user")
    first = await session.suggest_next()
    again = await session.suggest_next()
    assert [t["topic"] for t in first] == ["사진 칸을 먼저 보내는 규칙은 어떻게 정할까?", "편지 칸을 줄이면 무엇을 잃게 될까?"] and again == first
    assert first[0]["source"]["turn"] == 3 and first[0]["source"]["text"]
    assert len(provider.calls) == 1
    assert json.loads(session.history_path.read_text(encoding="utf-8"))["next_topics"] == first


@pytest.mark.asyncio
async def test_a_failed_call_falls_back_to_the_ledger(tmp_path):
    session = seeded(tmp_path, Writer(fail=True))
    session.status = "running"
    await session.end("user")
    topics = await session.suggest_next()
    assert topics and all(t["topic"] for t in topics)


def test_feedback_is_kept_for_the_developer_only(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    with TestClient(app) as client:
        assert client.post("/api/feedback", json={"text": "   ", "kind": "idea"}).status_code == 422
        assert client.post("/api/feedback", json={"text": "지도 글씨가 조금 작아요", "kind": "bug"}).status_code == 201
        items = client.get("/api/dev/feedback").json()["items"]  # this PC counts as the developer
        assert items[0]["text"] == "지도 글씨가 조금 작아요" and items[0]["kind"] == "bug"
        assert (tmp_path / "feedback.jsonl").exists()


def test_the_developer_can_mark_a_note_handled_and_old_notes_get_an_id(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    (tmp_path / "feedback.jsonl").write_text(json.dumps({"at": 1.5, "visitor": "abcd", "kind": "good", "text": "예전 의견"},
                                                        ensure_ascii=False) + "\n", encoding="utf-8")
    with TestClient(app) as client:
        client.post("/api/feedback", json={"text": "새 의견", "kind": "idea"})
        items = client.get("/api/dev/feedback").json()["items"]
        assert [i["text"] for i in items] == ["새 의견", "예전 의견"] and all(i["id"] and not i["done"] for i in items)
        assert client.post(f"/api/dev/feedback/{items[1]['id']}/done", json={"done": True}).json()["done"] is True
        assert [i["done"] for i in client.get("/api/dev/feedback").json()["items"]] == [False, True]
        client.post(f"/api/dev/feedback/{items[1]['id']}/done", json={"done": False})
        assert not any(i["done"] for i in client.get("/api/dev/feedback").json()["items"])
        assert client.post("/api/dev/feedback/../x/done", json={"done": True}).status_code == 404
