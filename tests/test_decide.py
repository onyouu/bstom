"""The user asks the friends to choose: they pick, close on it and stop (bstom/compass.py _decide). No paid calls."""
import asyncio

import pytest

from bstom.compass import DECIDE_LINES, Compass
from bstom.engine import Session
from bstom.outcome import Ledger
from bstom.prompts import thinking_hints
from bstom.thinking import IdeaBoard
from bstom.variety import turn_shape
from test_compass import GOAL, NAMES, Varied, live_settings, until

TALK = [("user", "동아리 이름 지어 줘"), ("naru", "별을 본다는 뜻으로 별무리 어때."), ("sol", "밤마루가 부르기 쉬워."),
        ("mio", "은하수다도 재밌겠다.")]


def table(*lines):
    ledger = Ledger([{"speaker": who, "name": NAMES.get(who, "나"), "text": text, "id": f"m{i}"} for i, (who, text) in enumerate(lines)],
                    topic=GOAL)
    board = IdeaBoard(GOAL)
    board.sync(ledger.lines)
    return ledger.lines, board


def step(compass, *lines):
    rows, board = table(*lines)
    return compass.read(drift="balanced", goal=GOAL, lines=rows, board=board, count=len(rows), names=NAMES)


@pytest.mark.parametrize("text, kind", [
    ("하나만 골라 줘", "decide"), ("이제 하나로 정해 줘", "decide"), ("뭐가 제일 나아?", "decide"),
    ("The cafe is tiny and mostly parents come. Please pick one name.", "decide"), ("Which one is best?", "decide"),
    ("하나만 더 추천해 줘", "direction"), ("Can you pick up the pace?", "question"), ("별무리 말고 다른 걸로 골라 줘", "redirect")])
def test_a_request_to_choose_is_told_from_other_requests(text, kind):
    assert table(*TALK, ("user", text))[1].frame["last_kind"] == kind


def test_there_must_be_something_to_choose_from():
    board = table(("user", "점심 메뉴 하나만 골라 줘"))[1]
    assert board.frame["last_kind"] != "decide"
    board.apply_intent("decide")
    assert board.frame["last_kind"] == "direction"


def test_the_judges_reading_wins_but_a_plain_direction_does_not_undo_a_choice():
    board = table(*TALK, ("user", "하나만 골라 줘"))[1]
    board.apply_intent("direction")
    assert board.frame["last_kind"] == "decide"
    board = table(*TALK, ("user", "하나만 골라 줘"))[1]
    board.apply_intent("info")
    assert board.frame["last_kind"] == "info"
    board = table(*TALK, ("user", "슬슬 결론 내자"))[1]
    board.apply_intent("decide")
    assert board.frame["last_kind"] == "decide"


def test_pick_second_close_end():
    ask, c = [*TALK, ("user", "하나만 골라 줘")], Compass()
    first = step(c, *ask)
    assert first["kind"] == "decide" and first["stage"] == "gather" and not first["thin"]
    ask.append(("naru", "별무리로 하자, 뜻이 제일 잘 보여."))
    second = step(c, *ask)
    assert "민트" in second["hint"] and "별무리로 하자" in second["hint"] and "새 안은 꺼내지 마" in second["hint"]
    ask += [("sol", "별무리 좋아, 부르기도 쉽고."), ("mio", "나도 별무리, 로고 그리기도 편해.")]
    close = step(c, *ask)
    assert close["close"] and close["kind"] == "decide"
    c.use(close, len(ask))
    assert step(c, *ask)["kind"] == "conclude"
    c.new_stretch()
    assert not c.decided


def test_one_friend_talking_on_does_not_hold_the_choice_open():
    lines = [*TALK, ("user", "하나만 골라 줘"), *[("naru", f"별무리가 좋은 이유 {i}번째야.") for i in range(DECIDE_LINES)]]
    assert step(Compass(), *lines)["close"]


def test_asking_to_go_on_after_the_choice_is_an_ordinary_talk_again():
    c, lines = Compass(), [*TALK, ("user", "하나만 골라 줘"), ("naru", "별무리로 하자."), ("sol", "그래 별무리."), ("mio", "별무리 좋아.")]
    c.new_stretch(turn=len(lines))
    assert step(c, *lines).get("kind") not in ("decide", "conclude")


def test_the_choice_comes_before_the_usual_reply_to_the_user():
    rows = [{"speaker": who, "text": text} for who, text in (*TALK, ("user", "하나만 골라 줘"), ("naru", "별무리로 하자."))]
    shape = turn_shape(rows, [], [], 6, since_user=1, compass={"kind": "decide", "move": "decide", "hint": "정해"})
    assert (shape["move"], shape["move_hint"], shape["compass"]) == ("decide", "정해", "decide") and shape["shape"] != "quip"
    hints = thinking_hints({"thinking": {"user": {"latest": "decide", "directions": ["하나만 골라 줘"]}}})
    assert any("하나만 골라 줘" in hint for hint in hints)


@pytest.mark.asyncio
async def test_a_live_table_answers_a_request_to_choose_and_stops(tmp_path):
    provider = Varied(live_settings(tmp_path))
    s = Session(GOAL, provider, provider.settings, conversation_style="focused", drift="balanced")
    await s.start()
    try:
        await until(lambda: sum(m.speaker != "user" and m.finished for m in s.messages) >= 5)
        await s.user_message("이 중에서 하나만 골라 줘")
        await until(lambda: s.awaiting_user)
        asked = next(i for i, m in enumerate(s.messages) if m.speaker == "user" and "골라" in m.text)
        after = [m for m in s.messages[asked + 1:] if m.text]
        assert 3 <= len(after) <= DECIDE_LINES + 1 and s.concluded
        steps = [e["data"]["kind"] for e in s.events if e["type"] == "compass"][-len(after):]
        assert set(steps) == {"decide"}
        await s.continue_conversation()
        await until(lambda: len([m for m in s.messages if m.finished]) >= len(s.messages) - 1 and s.concluded is None)
    finally:
        await s.end("test")
