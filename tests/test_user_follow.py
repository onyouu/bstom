"""The table follows the user: a friend the user names answers, and the next two lines stay on the user's line."""
import random

from bstom.characters import make_agents
from bstom.config import Settings
from bstom.engine import Session
from bstom.goal import goal_hint
from bstom.jev import JevSelector
from bstom.models import Decision, Message
from bstom.prompts import speech_messages
from bstom.variety import FOLLOW_HINT, MOVES, turn_shape


def table(tmp_path, **kwargs):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), jev_api_key="fake", **kwargs)
    return Session("테이블", None, cfg, conversation_style="focused")


def plans_for(session, pick):
    return {a.id: Decision(desire=.65 if a.id == pick else .3, relevance=.6, novelty=.6,
                           thought="말하기" if a.id == pick else "", interest="") for a in session.agents}


def chat(n_friend_after_user):
    lines = [{"speaker": "naru", "name": "민트", "text": "앞 이야기"}, {"speaker": "user", "name": "나", "text": "그럼 비 오는 날은?"}]
    names = [("sol", "보라"), ("mio", "핑크"), ("naru", "민트"), ("sol", "보라")]
    for speaker, name in names[:n_friend_after_user]:
        lines.append({"speaker": speaker, "name": name, "text": f"{name}의 말"})
    return lines


def test_a_named_friend_answers_the_user_mid_table(tmp_path):
    """Seen in a saved table: the user asked 보라 directly and 핑크, then 민트 answered first."""
    for balance in (True, False):
        s = table(tmp_path / str(balance), turn_balance=balance)
        s.messages += [Message("user", "나", "주제", id="u"), Message("naru", "민트", "첫 말", id="m1"),
                       Message("mio", "핑크", "둘째 말", id="m2"), Message("naru", "민트", "셋째 말", id="m3"),
                       Message("user", "나", "보라 너는 해 봤어?", id="u2")]
        plans = plans_for(s, "mio")
        assert JevSelector.share_floor(plans, "mio", s) == "sol"
        assert plans["sol"].thought and plans["mio"].desire < .5


def test_naming_two_friends_or_none_leaves_the_pick_alone(tmp_path):
    s = table(tmp_path, turn_balance=False)
    s.messages += [Message("user", "나", "주제", id="u"), Message("naru", "민트", "첫 말", id="m1"),
                   Message("user", "나", "보라랑 핑크는 어때?", id="u2")]
    assert JevSelector.share_floor(plans_for(s, "naru"), "naru", s) == "naru"


def test_rule_fallback_also_lets_the_named_friend_answer(tmp_path):
    s = table(tmp_path)
    s.messages += [Message("user", "나", "주제", id="u"), Message("naru", "민트", "첫 말", id="m1"),
                   Message("user", "나", "핑크야 너라면?", id="u2")]
    plans = JevSelector.__new__(JevSelector).fallback(s)
    assert max(plans, key=lambda k: plans[k].desire) == "mio"


def test_two_lines_after_the_first_answer_stay_on_the_user():
    rng = random.Random(1)
    for after in (1, 2):
        shape = turn_shape(chat(after), [], ["build", "twist"], 10, rng, drift="balanced", since_user=after)
        assert shape["move"] == "follow" and shape["move_hint"] == FOLLOW_HINT and shape["anchor"] is None
    later = turn_shape(chat(3), [], ["follow", "follow"], 10, rng, drift="balanced", since_user=3)
    assert later["move"] in MOVES and later["move"] != "branch"
    # Before the user has said anything beyond the topic line scrolled away, nothing is forced.
    no_user = [{"speaker": "naru", "name": "민트", "text": "a"}, {"speaker": "sol", "name": "보라", "text": "b"}]
    assert turn_shape(no_user, [], [], 10, rng, drift="balanced", since_user=1)["move"] != "follow"


def test_follow_hint_reaches_the_speech_prompt_and_goal_hint_no_longer_pushes_away():
    agent = make_agents(["mio"])[0]
    recent = [{**m, "id": f"m{i}", "interrupted": False} for i, m in enumerate(chat(1))]
    view = {"topic": "t", "conversation_style": "focused", "goal": "", "early": [], "dialogue": {}, "recent": recent,
            "since_user": 1, "turn_shape": turn_shape(chat(1), [], [], 10, random.Random(0), drift="balanced", since_user=1)}
    last = speech_messages(agent, view, Decision(desire=.9, relevance=.8, novelty=.7, thought="", interest=""))[-1]["content"]
    assert FOLLOW_HINT in last
    hint = " ".join(goal_hint("비 오는 날 할 일", False, 1))
    assert "따라가지 말고" not in hint and "사용자 말에 대한 네 생각" in hint
