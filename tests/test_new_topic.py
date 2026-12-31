"""The user moves on to another question: the coordinator follows it instead of pulling the table back to the first
topic. (The user's own table, 2026-12-31: six steps after "그럼 후식은 뭐 먹지" still named the grilled pork.)"""
import json

import pytest

from bstom.compass import Compass
from bstom.config import Settings
from bstom.engine import Session
from bstom.models import Message
from bstom.thinking import IdeaBoard, asked_part
from tests.test_compass import lines_of, node, read
from tests.test_phase2 import NAMES, answers, board_of, run_decision

TOPIC = "삼겹살과 최고의 조합"
FRIENDS = ("naru", "sol", "mio")
MEAL = [("naru", "구운 고사리를 얹어봐."), ("sol", "매콤한 파채랑 같이 싸 먹자."), ("mio", "새콤한 갓김치가 제일이야.")]
SWEET = [("naru", "차가운 귤이나 믹스커피 샤베트 어때."), ("sol", "새콤달콤한 딸기가 낫지."), ("mio", "엑설런트 아이스크림을 숟가락으로 긁어 먹자.")]
AWAY = [(FRIENDS[i % 3], f"우주 정거장 {i}호기에 고양이를 태우자") for i in range(5)]


def table(tmp_path, *pairs, **kwargs):
    s = Session(TOPIC, None, Settings(_env_file=None, data_dir=str(tmp_path), jev_api_key="fake", **kwargs), conversation_style="focused")
    for i, (who, text) in enumerate(pairs):
        s.messages.append(Message(who, NAMES.get(who, "나"), text, finished=True, id=f"m{i}"))
    return s


def test_a_new_question_becomes_the_goal_and_chat_after_it_does_not_undo_it(tmp_path):
    s = table(tmp_path, ("user", TOPIC), *MEAL, ("user", "이야 잘 먹었다! 그럼 후식은 뭐 먹지"))
    assert s.aim() == (TOPIC, None)
    s.note_reading("progressing", "new_topic")
    assert s.aim() == ("그럼 후식은 뭐 먹지", 5)
    assert s.thinking().frame["last_kind"] == "question"
    for i, (who, text) in enumerate([SWEET[0], ("user", "ㅋㅋ 좋네")]):
        s.messages.append(Message(who, NAMES.get(who, "나"), text, finished=True, id=f"x{i}"))
    s.note_reading("progressing", "chat")
    assert s.aim()[0] == "그럼 후식은 뭐 먹지"


@pytest.mark.parametrize("intent", ["question", "direction", "redirect", "opinion", "info", "chat", "decide", None])
def test_anything_but_a_new_question_keeps_the_topic(tmp_path, intent):
    s = table(tmp_path, ("user", TOPIC), *MEAL, ("user", "갓김치는 어디서 사?"))
    s.note_reading("progressing", intent)
    assert s.aim() == (TOPIC, None)


def test_the_opening_line_is_the_topic_not_a_new_question(tmp_path):
    s = table(tmp_path, ("user", "삼겹살에 뭐 곁들이지?"))
    s.note_reading("progressing", "new_topic")
    assert s.aim() == (TOPIC, None)


def test_no_step_names_the_old_topic_after_the_user_moved_on(tmp_path):
    talk = [("user", TOPIC), *MEAL, ("user", "그럼 후식은 뭐 먹지")]
    s = table(tmp_path, *talk)
    s.note_reading("progressing", "new_topic")
    seen = set()
    for i, (who, text) in enumerate([*SWEET, *AWAY, *AWAY, *AWAY]):
        s.messages.append(Message(who, NAMES[who], text, finished=True, id=f"a{i}"))
        reading = s.compass_reading()
        if reading.get("hint"):
            seen.add(reading["kind"])
            assert "삼겹살" not in reading["hint"]
            s.compass.use(reading, len(s.messages))
    assert "bridge" in seen


def test_answers_to_the_new_question_are_on_it_and_leaving_them_is_not():
    start = [("user", TOPIC), *MEAL, ("user", "그럼 후식은 뭐 먹지"), *SWEET]
    on = [("naru", "딸기를 얼려 두자"), ("sol", "샤베트 위에 견과를 뿌려"), ("mio", "아이스크림을 두 숟가락만"),
          ("naru", "차가운 접시에 담자"), ("sol", "딸기를 으깨 섞자")]
    ideas = [node(i) for i in range(6, 9)]
    lines = lines_of(*start, *on)
    goal = "그럼 후식은 뭐 먹지"
    c = Compass()
    assert c.read(drift="balanced", goal=goal, since=5, lines=lines, board=_board(ideas), count=len(lines), names=NAMES).get("kind") != "bridge"
    off = lines_of(*start, *AWAY)
    step = Compass().read(drift="balanced", goal=goal, since=5, lines=off, board=_board(ideas), count=len(off), names=NAMES)
    assert step["kind"] == "bridge" and "후식" in step["hint"]


def test_a_split_from_before_the_new_question_is_left_behind():
    lines = lines_of(("user", TOPIC), *MEAL, ("user", "그럼 후식은 뭐 먹지"), SWEET[0])
    split = node(4, supporters=["naru", "sol"], objectors=["mio"], last=4)
    assert read(Compass(), lines, [split])["kind"] == "settle"
    assert Compass().read(drift="balanced", goal="후식", since=5, lines=lines, board=_board([split]), count=6, names=NAMES).get("kind") != "settle"


def test_picking_for_a_new_question_finds_first_instead_of_choosing_from_the_old_talk():
    b = board_of([("user", TOPIC), *MEAL, ("user", "2차 갈 데도 하나 정해 줘")])
    assert b.frame["last_kind"] == "decide"
    assert b.apply_intent("new_topic") is True
    assert b.frame["last_kind"] == "direction"
    assert b.apply_intent("new_topic") is False      # one reading per user line


def test_the_goal_starts_at_the_sentence_that_asks():
    assert asked_part("이야 잘 먹었다! 그럼 후식은 뭐 먹지") == "그럼 후식은 뭐 먹지"
    assert asked_part("That was great. What about dessert?") == "What about dessert?"
    assert asked_part("후식 얘기") == "후식 얘기"


@pytest.mark.asyncio
async def test_jev_reads_it_in_the_call_it_already_makes_and_a_saved_table_keeps_it(tmp_path):
    s = table(tmp_path, ("user", TOPIC), *MEAL, ("user", "그럼 후식은 뭐 먹지"))
    _, seen = await run_decision(s, lambda p: answers(p, user_intent="new_topic"))
    assert len(seen) == 1 and "new_topic" in seen[0]["questions"]["user_intent"]["criteria"]
    assert s.aim()[0] == "그럼 후식은 뭐 먹지"
    back = Session.restore(json.loads(json.dumps(s.snapshot(), ensure_ascii=False)), None, s.settings)
    assert back.aim() == s.aim()


def _board(nodes):
    b = IdeaBoard(TOPIC)
    b.nodes = list(nodes)
    return b
