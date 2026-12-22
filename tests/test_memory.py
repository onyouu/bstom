"""The friends remember earlier tables with the same person: a memory tree, read from the top down (no model call)."""
import json

import pytest

from bstom.config import Settings
from bstom.engine import Session
from bstom.memory import PastTables, importance
from bstom.models import Decision, Message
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
    memory, cue = PastTables.load(past, "a").recall("저번에 카페 손님 늘리는 거 얘기했잖아")
    assert cue and memory["asked"] and memory["tables"][0]["topic"] == "동네 작은 카페에 손님을 늘리는 방법"
    assert memory["depth"] == "points" and "lines" not in memory["tables"][0]      # pointed at the table, not at a line
    assert any("쿠폰" in p or "쿠키" in p for p in memory["tables"][0]["points"])


def test_memory_never_crosses_between_people(past):
    assert [t["id"] for t in PastTables.load(past, "a").tables] == ["library", "cafe"]
    assert PastTables.load(past, "b").recall("로켓 발사대 설계 다시 하자")[0]["tables"][0]["topic"] == "로켓 발사대 설계"
    assert PastTables.load(past, "a").recall("로켓 발사대 설계 다시 하자")[0] is None
    assert [t["id"] for t in PastTables.load(past, "local").tables] == ["pc"]


def test_small_talk_and_unknown_things_recall_nothing(past):
    memory = PastTables.load(past, "a")
    assert memory.recall("응 좋아") == (None, False)
    assert memory.recall("오늘 점심 뭐 먹지") == (None, False)
    found, cue = memory.recall("전에 말한 화성 이주 계획 기억나?")
    assert cue and found is None  # pointed back at something that never happened: nothing to pretend about


def test_a_vague_pointer_back_gets_the_themes_and_the_latest_gist_only(past):
    memory, cue = PastTables.load(past, "a").recall("저번에 우리 뭐 얘기했었지?")
    assert cue and memory["depth"] == "themes"
    assert [t["topic"] for t in memory["themes"]] == ["동네 도서관 이용자 늘리기", "동네 작은 카페에 손님을 늘리는 방법"]
    assert memory["tables"][0]["topic"] == "동네 도서관 이용자 늘리기" and "points" not in memory["tables"][0]


@pytest.mark.asyncio
async def test_the_friends_hear_the_memory_only_while_answering_the_user(past):
    session = Session("새 주제", Dialogue(), Settings(_env_file=None, data_dir=str(past)), conversation_style="focused")
    session.source, session.visitor, session.status = "share", "a", "running"
    await session.user_message("저번에 카페 손님 늘리는 거 기억나?")
    plan = Decision(desire=.8, relevance=.9, novelty=.6, thought="", interest="")
    messages = speech_messages(session.agents[0], session.view(), plan)
    context = json.loads(messages[1]["content"])
    assert context["past_memory"]["tables"][0]["topic"] == "동네 작은 카페에 손님을 늘리는 방법"
    assert "memory_cue" not in context
    assert "past_memory에서 맞는 걸 알아채서" in messages[-1]["content"]
    assert "들어 있는 깊이까지만" in messages[-1]["content"]
    recalled = next(e for e in session.events if e["type"] == "memory_recalled")
    assert recalled["data"]["depth"] == "points" and recalled["data"]["asked"]
    # Small talk afterwards drops the memory again, so it costs nothing on ordinary turns.
    await session.user_message("응 좋아")
    assert "past_memory" not in json.loads(speech_messages(session.agents[0], session.view(), plan)[1]["content"])
    await session.end()


@pytest.mark.asyncio
async def test_unknown_memory_makes_the_friends_ask_instead_of_pretending(past):
    session = Session("새 주제", Dialogue(), Settings(_env_file=None, data_dir=str(past)), conversation_style="focused")
    session.source, session.visitor, session.status = "share", "a", "running"
    await session.user_message("전에 말한 화성 이주 계획 기억나?")
    messages = speech_messages(session.agents[0], session.view(), Decision(desire=.8, relevance=.9, novelty=.6, thought="", interest=""))
    assert "아는 척하지 말고" in messages[-1]["content"]
    await session.end()


# ------------------------------------------------------------------ the tree: abstract first, specific only when asked


def rich(tmp_path, sid, topic, lines, ts, ideas=None, deliverable=""):
    messages = [{"speaker": who, "name": who, "text": text, "id": f"{sid}-{i}", "timestamp": ts + i,
                 "interrupted": False, "finished": True} for i, (who, text) in enumerate(lines)]
    data = {"id": sid, "topic": topic, "mode": "compatible", "messages": messages, "source": "share", "visitor": "a",
            "memory": {"ideas": {f"i{n}": {"source": f"{sid}-{i}", **idea} for n, (i, idea) in enumerate((ideas or {}).items())}},
            "outcome": {"deliverable": deliverable, "highlights": []}}
    (tmp_path / f"{sid}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


NOW = 1_797_000_000


@pytest.fixture
def food(tmp_path):
    rich(tmp_path, "food", "세상에서 가장 맛있는 음식이 뭘까",
         [("user", "세상에서 가장 맛있는 음식이 뭘까"),
          ("mio", "배고플 때 먹는 따뜻한 국물 첫 숟가락이 최고야"),
          ("naru", "똠얌 국물에 살얼음 띄운 면을 적셔 먹으면 온도 차가 짜릿해"),
          ("sol", "레몬 셔벗으로 입안을 리셋하는 것도 좋아"),
          ("user", "결국 결핍이 맛을 만든다는 거네")],
         ts=NOW - 86400,
         ideas={1: {"label": "배고플 때의 첫 숟가락", "status": "adopted", "supporters": ["mio", "sol"], "objectors": []},
                2: {"label": "똠얌 살얼음 면", "status": "open", "supporters": ["naru"], "objectors": ["mio"]},
                3: {"label": "레몬 셔벗 입가심", "status": "open", "supporters": ["sol"], "objectors": []}})
    return tmp_path


def test_the_tree_holds_a_gist_and_ranked_points_per_table(food):
    table = PastTables.load(food, "a").tables[0]
    assert table["gist"] == "‘배고플 때의 첫 숟가락’ 쪽으로 정했음"
    assert table["points"][0] == "‘배고플 때의 첫 숟가락’(정함)" and "‘똠얌 살얼음 면’(의견 갈림)" in table["points"]


def test_the_same_subject_unasked_gives_the_gist_only_never_an_old_specific_case(food):
    memory, cue = PastTables.load(food, "a").recall("세상에서 가장 맛있는 음식이 무엇일까?")
    assert not cue and memory["depth"] == "gist" and not memory["asked"]
    shown = json.dumps(memory, ensure_ascii=False)
    assert "똠얌" not in shown and "points" not in shown and "lines" not in shown


def test_pointing_back_opens_the_points_and_naming_a_detail_opens_those_lines(food):
    past = PastTables.load(food, "a")
    memory, _ = past.recall("저번에 맛있는 음식 얘기 기억나?")
    assert memory["depth"] == "points" and "lines" not in memory["tables"][0]
    detail, _ = past.recall("저번에 말한 똠얌 국물에 살얼음 띄운 면 그거 다시 얘기해 보자")
    assert detail["depth"] == "lines"
    assert [l["text"] for l in detail["tables"][0]["lines"]] == ["똠얌 국물에 살얼음 띄운 면을 적셔 먹으면 온도 차가 짜릿해"]


@pytest.mark.asyncio
async def test_unasked_memory_tells_the_friends_not_to_bring_it_up(food):
    session = Session("새 주제", Dialogue(), Settings(_env_file=None, data_dir=str(food)), conversation_style="focused")
    session.source, session.visitor, session.status = "share", "a", "running"
    await session.user_message("세상에서 가장 맛있는 음식이 무엇일까?")
    messages = speech_messages(session.agents[0], session.view(), Decision(desire=.8, relevance=.9, novelty=.6, thought="", interest=""))
    assert "먼저 꺼내지 마" in messages[-1]["content"]
    assert json.loads(messages[1]["content"])["past_memory"]["depth"] == "gist"
    await session.end()


def test_importance_comes_from_the_saved_record_without_a_model():
    signals = {"ideas": {"x": {"status": "adopted", "supporters": ["a", "b"], "objectors": ["c"]}}, "highlights": ["좋은 안"]}
    assert importance({"id": "x", "speaker": "naru", "text": "좋은 안"}, signals) == 1.0
    assert importance({"id": "y", "speaker": "user", "text": "그냥 말"}, signals) == .6


# ------------------------------------------------------------------ long lines, and this very table (30-day run 2026-12-22)


@pytest.fixture
def cafe(tmp_path):
    record(tmp_path, "open", "전주 동네 상가 11평 카페, 3월 27일 개업. 아메리카노 가격을 정해야 합니다.",
           [("user", "전주 동네 상가 11평 카페, 3월 27일 개업. 아메리카노 가격을 정해야 합니다."),
            ("mint", "옆 가게 줄 선 사람부터 세어 보자"),
            ("user", "옆 골목 저가 프랜차이즈는 1,800원이고 저는 직접 볶은 원두라 3,500원을 생각합니다.")], visitor="a")
    record(tmp_path, "novel", "조선 배송 기사 로맨스 소설의 첫 장면",
           [("user", "조선 배송 기사 로맨스 소설의 첫 장면"), ("mint", "폭우에 가마를 세우자")], visitor="a", ts=1_796_200_000)
    return tmp_path


def test_a_long_first_message_on_the_same_subject_still_finds_the_table(cafe):
    memory, cue = PastTables.load(cafe, "a").recall(
        "개업 3일째 월요일입니다. 오전 손님 3명, 앞 건물 직장인들은 저가 프랜차이즈 1,800원 커피를 들고 지나갑니다. "
        "11평이라 앉을 자리도 적습니다. 전주 날씨는 춥고 원두는 남습니다. 이번 주에 무엇을 바꿔야 합니까?")
    assert not cue and memory["depth"] == "gist" and "카페" in memory["tables"][0]["topic"]
    assert any("3,500원" in said for said in memory["tables"][0]["user_said"])  # what they told us, so nobody asks again
    assert "points" not in memory["tables"][0] and "lines" not in memory["tables"][0]  # unasked: background only


def test_a_story_word_is_not_a_pointer_back(cafe):
    found, asked = PastTables.load(cafe, "a").recall("근데 지금 떠올랐어. 그때 곤장 맞은 사람이 남자 주인공이면 어때?")
    assert found is None and not asked  # nothing found, and nobody is told to say they forgot


@pytest.mark.asyncio
async def test_pointing_back_searches_the_earlier_part_of_this_table_first(cafe):
    session = Session("동네 카페에 손님이 올 이유", Dialogue(), Settings(_env_file=None, data_dir=str(cafe)), conversation_style="focused")
    session.source, session.visitor, session.status = "share", "a", "running"
    said = ["손님 취향을 포스트잇에 적어 두고 그대로 내주는 가게로 하자", "문 앞에 화분을 두자", "음악을 낮추자", "컵을 바꾸자", "창가를 비우자", "간판을 닦자"]
    session.messages += [Message("purple", "보라", text, finished=True) for text in said]
    await session.user_message('지난번 "취향 적어두는 가게"로 정했습니다. 홍보비 30만원으로 어디에 알려야 합니까?')
    assert session.recalled["tables"][0]["lines"] == [{"name": "보라", "text": said[0]}]
    messages = speech_messages(session.agents[0], session.view(), Decision(desire=.8, relevance=.9, novelty=.6, thought="", interest=""))
    assert "past_memory에서 맞는 걸 알아채서" in messages[-1]["content"] and "아는 척하지 말고" not in messages[-1]["content"]
    assert "포스트잇" in messages[1]["content"]
    await session.end()
