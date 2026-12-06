import random

import pytest

from bstom.characters import make_agents
from bstom.config import Settings
from bstom.engine import Session
from bstom.models import Decision, Message
from bstom.prompts import speech_messages
from bstom.variety import DRIFT, turn_shape

RECENT = [{"speaker": "naru", "text": "한 줄"}, {"speaker": "sol", "text": "두 줄"}, {"speaker": "mio", "text": "세 줄"}]


def moves(drift, since_user=1):
    rng = random.Random(1)
    return [turn_shape(RECENT, [], [], 10, rng, drift=drift, since_user=since_user) for _ in range(60)]


def test_deep_tables_never_twist_and_always_stay_anchored():
    shapes = moves("deep")
    assert {s["move"] for s in shapes} <= {"build", "try", "pick", "branch"}
    assert all(s["anchor"] for s in shapes)


def test_balanced_tables_skip_leaps_and_come_back_after_a_few_lines():
    assert "leap" not in {s["move"] for s in moves("balanced")}
    assert not any(s["anchor"] for s in moves("balanced", since_user=2))
    assert all(s["anchor"] for s in moves("balanced", since_user=3))


def test_wild_tables_keep_every_move_and_never_pull_back():
    shapes = moves("wild", since_user=9)
    assert {s["move"] for s in shapes} == set(DRIFT["wild"]["moves"])
    assert not any(s["anchor"] for s in shapes)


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


def test_a_new_kind_of_idea_comes_in_every_few_lines():
    from bstom.variety import pick_move
    rng = random.Random(3)
    moves = []
    for _ in range(40):
        moves.append(pick_move(moves, 10, rng, drift="balanced"))
    assert all("branch" in moves[i:i + 5] for i in range(0, 36))
