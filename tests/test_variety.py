import random

from bstom.characters import make_agents
from bstom.models import Decision
from bstom.prompts import speech_messages
from bstom.variety import MOVES, SHAPES, pick_move, pick_shape, repetition_notes, tidy_cut, turn_shape

RELAY = [
    {"speaker": "naru", "text": "다른 맛을 깨워주는 거면 토마토도 빼놓을 수 없지 않아? 진짜 신기해."},
    {"speaker": "sol", "text": "감칠맛이면 버섯도 세지 않아?"},
    {"speaker": "mio", "text": "국물이면 다시마도 만만치 않지 않아?"},
]


def test_cut_line_ends_at_a_sentence_not_mid_word():
    assert tidy_cut("소금이 간을 잡아. 식초는 침샘부터 돌게 만드는 게 진짜 신기") == "소금이 간을 잡아."
    assert tidy_cut("이미 끝난 문장이야!") == "이미 끝난 문장이야!"
    assert tidy_cut("마침표가 전혀 없는 아주 긴 한 줄 문장 끝") == "마침표가 전혀 없는 아주 긴 한 줄 문장…"


def test_lengths_stay_uneven_and_never_long_twice_in_a_row():
    rng = random.Random(3)
    shapes, history = [], []
    for _ in range(300):
        history.append(pick_shape(history[-1:], rng))
    shapes = history
    assert set(shapes) == set(SHAPES)
    assert not any(a == b == "two" for a, b in zip(shapes, shapes[1:]))
    assert all(SHAPES[name][1] <= 120 for name in SHAPES)


def test_moves_rotate_instead_of_repeating():
    rng = random.Random(1)
    moves = []
    for count in range(40):
        moves.append(pick_move(moves, count + 4, rng))
    assert all(m not in moves[i - 3:i] for i, m in enumerate(moves) if i >= 3)
    assert len(set(moves)) >= 5 and set(moves) <= set(MOVES)


def test_relay_pattern_and_tics_are_named_for_the_next_line():
    notes = " ".join(repetition_notes(RELAY))
    assert "진짜 신기해" in notes and "만만치 않" in notes
    assert "질문으로 끝내지 마" in notes
    # The relay and praise-only rules hold for every line, so they sit once in the cached system text.
    from bstom.prompts import STANDING_RULES
    assert "릴레이" in STANDING_RULES and "릴레이" not in notes


def test_standing_rules_are_in_the_cached_system_text_not_each_turn():
    from bstom.prompts import STANDING_RULES, speech_messages
    from bstom.models import Decision
    agent = make_agents(["mio"])[0]
    view = {"topic": "가장 뛰어난 음식", "recent": [{**m, "name": "x", "interrupted": False} for m in RELAY], "early": []}
    view["turn_shape"] = turn_shape(RELAY, [], [], 10, random.Random(0))
    messages = speech_messages(agent, view, Decision(desire=.9, relevance=.8, novelty=.5, thought="", interest=""))
    assert STANDING_RULES in messages[0]["content"]
    assert "릴레이" not in messages[-1]["content"] and "이름표" not in messages[-1]["content"]


def test_speech_prompt_uses_the_turn_shape():
    agent = make_agents(["mio"])[0]
    view = {"topic": "가장 뛰어난 음식", "recent": [{**m, "name": "x", "interrupted": False} for m in RELAY], "early": []}
    view["turn_shape"] = turn_shape(RELAY, [], [], 10, random.Random(0))
    messages = speech_messages(agent, view, Decision(desire=0.9, relevance=0.8, novelty=0.7, thought="", interest="음식"))
    last = messages[-1]["content"]
    assert view["turn_shape"]["move_hint"] in last and "40~90자" not in last
    assert "turn_shape" not in messages[1]["content"]
    # The fixed part stays identical across turns and friends so it can be cached.
    other = speech_messages(make_agents(["naru"])[0], {**view, "turn_shape": turn_shape(RELAY, [], [], 10, random.Random(5))},
                            Decision(desire=0.9, relevance=0.8, novelty=0.7, thought="", interest="음식"))
    assert other[0]["content"] == messages[0]["content"]


def test_focused_tables_get_the_turn_shape_but_user_questions_are_not_twisted():
    agent = make_agents(["sol"])[0]
    recent = [{**m, "id": f"m{i}", "name": "x", "interrupted": False} for i, m in enumerate(RELAY)]
    base = {"topic": "t", "conversation_style": "focused", "goal": "", "early": [], "dialogue": {}}
    shape = turn_shape(RELAY, [], [], 10, random.Random(0))
    friends = speech_messages(agent, {**base, "recent": recent, "turn_shape": shape}, Decision(desire=0.9, relevance=0.8, novelty=0.7, thought="", interest="음식"))[-1]["content"]
    assert shape["length"] in friends and shape["move_hint"] in friends
    user_last = recent + [{"id": "u", "speaker": "user", "name": "나", "text": "그럼 뭐가 제일 좋아?", "interrupted": False}]
    to_user = speech_messages(agent, {**base, "recent": user_last, "turn_shape": shape}, Decision(desire=0.9, relevance=0.8, novelty=0.7, thought="", interest="음식"))[-1]["content"]
    assert shape["length"] in to_user and shape["move_hint"] not in to_user
