"""The user asks the friends to choose: they pick, close on it and stop (bstom/compass.py _decide). No paid calls."""
import asyncio

import pytest

from bstom.compass import DECIDE_LINES, Compass, skipped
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


@pytest.mark.parametrize("text, named", [
    ("잠깐, 1학년이 발음하기 쉬운지는 아무도 안 봤어.", True), ("나도 별무리. 잠깐, 포스터에 크게 쓰면 읽히나?", True),
    ("Wait, nobody checked whether the name is taken nearby.", True), ("잠깐, 너무 빨리 정한 것 같아.", False),
    ("Wait, that was too fast.", False), ("잠깐 쉬는 공간이 좋아 보여.", False), ("I cannot wait to see the poster with stars.", False)])
def test_one_more_look_has_to_name_what_was_skipped(text, named):
    assert bool(skipped(text)) is named


def test_a_skipped_point_is_answered_once_and_the_closing_line_deals_with_it():
    ask, c = [*TALK, ("user", "하나만 골라 줘"), ("naru", "별무리로 하자.")], Compass()
    assert "잠깐," in step(c, *ask)["hint"]
    ask.append(("sol", "나도 별무리. 잠깐, 1학년이 발음하기 쉬운지는 아무도 안 봤어."))
    look = step(c, *ask)
    assert look["recheck"] and look["kind"] == "decide" and not look.get("close")
    assert look["reply_to"] == f"m{len(ask) - 1}" and "보라" in look["hint"] and "발음하기 쉬운지" in look["hint"]
    ask.append(("mio", "세 글자라 1학년도 바로 읽어, 별무리로 가자."))
    close = step(c, *ask)
    assert close["close"] and "발음하기 쉬운지" in close["hint"]


def test_the_last_friend_may_call_it_and_a_second_call_is_not_heard():
    c, ask = Compass(), [*TALK, ("user", "하나만 골라 줘"), ("naru", "별무리로 하자."), ("sol", "별무리 좋아."),
                         ("mio", "잠깐, 옆 학교 동아리랑 이름이 겹치는지 봤어?")]
    assert step(c, *ask)["recheck"]
    ask.append(("naru", "잠깐, 겹치면 학교 이름을 앞에 붙이면 돼."))
    close = step(c, *ask)
    assert close["close"] and not close.get("recheck")


def test_the_one_who_called_talking_on_does_not_hold_the_choice_open():
    lines = [*TALK, ("user", "하나만 골라 줘"), ("naru", "별무리로 하자."),
             *[("sol", f"잠깐, 포스터에 크게 쓰면 읽히는지 {i}번 더 봐야 해.") for i in range(DECIDE_LINES)]]
    assert step(Compass(), *lines)["close"]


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


class Caller(Varied):
    """The second line after the request calls for one more look."""

    async def stream(self, agent, view, decision, session):
        after = session.since_user()
        said = [m for m in session.messages if m.speaker != "user" and "잠깐," in m.text]
        async for part in super().stream(agent, view, decision, session):
            yield "잠깐, 비 오는 날에 할 수 있는지는 아무도 안 봤어." if after >= 1 and not said and session.asked_to_choose else part


@pytest.mark.asyncio
async def test_a_live_table_takes_one_more_look_then_stops(tmp_path):
    provider = Caller(live_settings(tmp_path))
    s = Session(GOAL, provider, provider.settings, conversation_style="focused", drift="balanced")
    s.asked_to_choose = False
    await s.start()
    try:
        await until(lambda: sum(m.speaker != "user" and m.finished for m in s.messages) >= 5)
        s.asked_to_choose = True
        await s.user_message("이 중에서 하나만 골라 줘")
        await until(lambda: s.awaiting_user)
        asked = next(i for i, m in enumerate(s.messages) if m.speaker == "user" and "골라" in m.text)
        after = [m for m in s.messages[asked + 1:] if m.text]
        call = next(m for m in after if "잠깐," in m.text)
        answer = after[after.index(call) + 1]
        assert answer.reply_to == call.id and answer.speaker != call.speaker
        assert len(after) <= DECIDE_LINES + 2 and s.concluded
        hints = [e["data"]["hint"] for e in s.events if e["type"] == "compass"][-len(after):]
        assert sum("빠뜨린 걸 짚었어" in h for h in hints) == 1 and "비 오는 날" in hints[-1]
    finally:
        await s.end("test")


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
