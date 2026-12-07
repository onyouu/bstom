"""The friends remember earlier tables with the same person (saved records only, no model call)."""
import json

import pytest

from bstom.config import Settings
from bstom.engine import Session
from bstom.memory import PastTables
from bstom.models import Decision
from bstom.prompts import speech_messages
from test_conversation_tempo import Dialogue


def record(tmp_path, sid, topic, lines, visitor=None, ts=1_796_000_000):
    messages = [{"speaker": who, "name": "나" if who == "user" else who, "text": text, "id": f"{sid}-{i}",
                 "timestamp": ts + i, "interrupted": False, "finished": True} for i, (who, text) in enumerate(lines)]
    data = {"id": sid, "topic": topic, "mode": "compatible", "messages": messages,
            **({"source": "share", "visitor": visitor} if visitor else {"source": "local", "visitor": None})}
    (tmp_path / f"{sid}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def past(tmp_path):
    record(tmp_path, "cafe", "동네 작은 카페에 손님을 늘리는 방법",
           [("user", "동네 작은 카페에 손님을 늘리는 방법"), ("mint", "도장 쿠폰 말고 단골 이름을 컵에 써 주자"),
            ("purple", "오전 열 시 전 손님에게 쿠키 하나 얹어 주는 건 어때")], visitor="a", ts=1_796_000_000)
    record(tmp_path, "library", "동네 도서관 이용자 늘리기",
           [("user", "동네 도서관 이용자 늘리기"), ("pink", "밤에 여는 조용한 열람실 이벤트")], visitor="a", ts=1_796_100_000)
    record(tmp_path, "rocket", "로켓 발사대 설계", [("user", "로켓 발사대 설계"), ("mint", "연료 탱크 위치부터")], visitor="b")
    record(tmp_path, "pc", "이 PC에서 연 캠핑 계획", [("user", "캠핑 계획"), ("mint", "텐트는 두 개")])
    return tmp_path


def test_recall_finds_the_table_the_user_points_back_to(past):
    tables, cue = PastTables.load(past, "a").recall("저번에 카페 손님 늘리는 거 얘기했잖아")
    assert cue and tables[0]["topic"] == "동네 작은 카페에 손님을 늘리는 방법"
    assert any("쿠폰" in line["text"] or "쿠키" in line["text"] for line in tables[0]["lines"])


def test_memory_never_crosses_between_people(past):
    assert [t["id"] for t in PastTables.load(past, "a").tables] == ["library", "cafe"]
    assert PastTables.load(past, "b").recall("로켓 발사대 설계 다시 하자")[0][0]["topic"] == "로켓 발사대 설계"
    assert PastTables.load(past, "a").recall("로켓 발사대 설계 다시 하자")[0] == []
    assert [t["id"] for t in PastTables.load(past, "local").tables] == ["pc"]


def test_small_talk_and_unknown_things_recall_nothing(past):
    memory = PastTables.load(past, "a")
    assert memory.recall("응 좋아") == ([], False)
    assert memory.recall("오늘 점심 뭐 먹지") == ([], False)
    tables, cue = memory.recall("전에 말한 화성 이주 계획 기억나?")
    assert cue and tables == []  # pointed back at something that never happened: nothing to pretend about


def test_a_vague_pointer_back_means_the_latest_table(past):
    tables, cue = PastTables.load(past, "a").recall("저번에 우리 뭐 얘기했었지?")
    assert cue and tables[0]["topic"] == "동네 도서관 이용자 늘리기"


@pytest.mark.asyncio
async def test_the_friends_hear_the_memory_only_while_answering_the_user(past):
    session = Session("새 주제", Dialogue(), Settings(_env_file=None, data_dir=str(past)), conversation_style="focused")
    session.source, session.visitor, session.status = "share", "a", "running"
    await session.user_message("저번에 카페 손님 늘리는 거 기억나?")
    plan = Decision(desire=.8, relevance=.9, novelty=.6, thought="", interest="")
    messages = speech_messages(session.agents[0], session.view(), plan)
    context = json.loads(messages[1]["content"])
    assert context["past_tables"][0]["topic"] == "동네 작은 카페에 손님을 늘리는 방법"
    assert "memory_cue" not in context
    assert "past_tables에서 맞는 걸 알아채서" in messages[-1]["content"]
    assert any(e["type"] == "memory_recalled" for e in session.events)
    # Small talk afterwards drops the memory again, so it costs nothing on ordinary turns.
    await session.user_message("응 좋아")
    assert "past_tables" not in json.loads(speech_messages(session.agents[0], session.view(), plan)[1]["content"])
    await session.end()


@pytest.mark.asyncio
async def test_unknown_memory_makes_the_friends_ask_instead_of_pretending(past):
    session = Session("새 주제", Dialogue(), Settings(_env_file=None, data_dir=str(past)), conversation_style="focused")
    session.source, session.visitor, session.status = "share", "a", "running"
    await session.user_message("전에 말한 화성 이주 계획 기억나?")
    messages = speech_messages(session.agents[0], session.view(), Decision(desire=.8, relevance=.9, novelty=.6, thought="", interest=""))
    assert "아는 척하지 말고" in messages[-1]["content"]
    await session.end()
