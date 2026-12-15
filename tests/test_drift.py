import random

import pytest

from bstom.characters import make_agents
from bstom.config import Settings
from bstom.engine import Session
from bstom.models import Decision, Message
from bstom.prompts import speech_messages
from bstom.variety import DRIFT, SITUATIONAL, turn_shape

RECENT = [{"speaker": "naru", "text": "한 줄"}, {"speaker": "sol", "text": "두 줄"}, {"speaker": "mio", "text": "세 줄"}]


def moves(drift, since_user=1, **kwargs):
    rng = random.Random(1)
    return [turn_shape(RECENT, [], [], 10, rng, drift=drift, since_user=since_user, **kwargs) for _ in range(60)]


def test_deep_tables_dig_instead_of_leaping_and_stay_on_the_core_question():
    shapes = moves("deep")
    assert {s["move"] for s in shapes} <= set(DRIFT["deep"]["moves"]) - SITUATIONAL
    assert not {"leap", "twist", "tease", "branch"} & {s["move"] for s in shapes}
    assert {"why", "hypothesis"} <= {s["move"] for s in shapes}
    assert all(s["anchor"] for s in shapes)


def test_balanced_tables_skip_leaps_and_come_back_when_the_run_is_long_not_after_a_fixed_three():
    assert "leap" not in {s["move"] for s in moves("balanced")}
    assert "combine" in {s["move"] for s in moves("balanced")}
    assert not any(s["anchor"] for s in moves("balanced", since_user=3))  # moving well: no pull back yet
    assert all(s["anchor"] for s in moves("balanced", since_user=8))
    stuck = moves("balanced", since_user=4, flow="detail", redirected_lately=True)
    assert all(s["anchor"] for s in stuck)


def test_wild_tables_keep_their_moves_and_pull_back_only_when_drifting():
    shapes = moves("wild", since_user=9)
    assert {s["move"] for s in shapes} == set(DRIFT["wild"]["moves"]) - SITUATIONAL
    assert not any(s["anchor"] for s in shapes)
    assert all(s["anchor"] for s in moves("wild", since_user=9, flow="drifting", redirected_lately=True))


def test_a_stuck_table_is_moved_on_by_its_mode_once_not_by_a_schedule():
    from bstom.variety import REDIRECT, pick_move
    for drift, expected in (("wild", "leap"), ("balanced", "combine"), ("deep", "why")):
        shape = turn_shape(RECENT, [], [], 10, random.Random(0), drift=drift, since_user=9, flow="repeating")
        assert shape["move"] == expected == REDIRECT["repeating"][drift][0] and shape["redirect"]
        again = turn_shape(RECENT, [], [], 10, random.Random(0), drift=drift, since_user=9, flow="repeating",
                           redirected_lately=True)
        assert not again["redirect"]
    rng = random.Random(3)
    drawn = []
    for _ in range(40):
        drawn.append(pick_move(drawn, 10, rng, drift="balanced"))
    assert not ({"revise", "ask", "react"} & set(drawn))  # moves for a moment, never drawn at random
    # 'branch' is no longer forced every few lines
    assert not all("branch" in drawn[i:i + 5] for i in range(0, 36))


def test_jev_move_is_used_when_it_fits_the_mode():
    assert turn_shape(RECENT, [], [], 10, random.Random(0), drift="deep", move="hypothesis")["move"] == "hypothesis"
    # a move from another mode is not taken; the local draw stays within the mode
    assert turn_shape(RECENT, [], [], 10, random.Random(0), drift="deep", move="leap")["move"] in DRIFT["deep"]["moves"]
    react = turn_shape(RECENT, [], [], 10, random.Random(0), drift="balanced", move="react")
    assert react["shape"] == "quip"


def test_earlier_user_questions_stay_in_view_after_scrolling_out(tmp_path):
    s = Session("주제", None, Settings(_env_file=None, data_dir=str(tmp_path)), conversation_style="focused")
    s.messages.append(Message("user", "나", "첫 질문: 왜 다들 시험 끝나면 피곤할까?", id="u1"))
    s.messages += [Message("naru", "민트", f"말 {i}", id=f"a{i}") for i in range(4)]
    s.messages.append(Message("user", "나", "두 번째 질문: 그럼 쉬는 법은?", id="u2"))
    s.messages += [Message("sol", "보라", f"말 {i}", id=f"b{i}") for i in range(7)]
    view = s.view()
    assert all(m["id"] not in ("u1", "u2") for m in view["recent"])
    assert view["user_questions"] == ["첫 질문: 왜 다들 시험 끝나면 피곤할까?", "두 번째 질문: 그럼 쉬는 법은?"]
    assert s.since_user() == 7
    prompt = speech_messages(make_agents(["naru"])[0], view, Decision(desire=.9, relevance=.8, novelty=.5, thought="", interest=""))
    assert "두 번째 질문: 그럼 쉬는 법은?" in prompt[1]["content"]


def test_drift_is_validated(tmp_path):
    with pytest.raises(ValueError):
        Session("주제", None, Settings(_env_file=None, data_dir=str(tmp_path)), drift="sideways")
