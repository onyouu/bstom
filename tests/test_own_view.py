"""Friends react to the user but keep their own yardstick instead of agreeing with whoever spoke last."""
import json
import random

from bstom.characters import YARDSTICKS, draw_outlook, make_agents
from bstom.models import Decision
from bstom.prompts import context, profile_text, speech_messages, turn_instructions
from bstom.variety import FOLLOW_HINT, USER_REPLY_HINT, turn_shape


class FixedRng:
    """uniform() returns the given 0..1 positions in its range in turn; choice() takes the first entry."""
    def __init__(self, *spots):
        self.spots = list(spots)

    def uniform(self, low, high):
        return low + (high - low) * self.spots.pop(0)

    def choice(self, items):
        return items[0]


def lines(*rows):
    return [{"id": f"m{i}", "speaker": who, "name": name, "text": text, "interrupted": False}
            for i, (who, name, text) in enumerate(rows)]


def test_each_table_draws_its_own_yardstick_and_dials_per_friend():
    tables = [make_agents(rng=random.Random(seed)) for seed in range(40)]
    for agents in tables:
        for agent in agents:
            look = agent.outlook
            assert look["yardstick"] in YARDSTICKS[agent.id]
            assert .15 <= look["firmness"] <= .95 and 0 <= look["openness"] <= 1
            assert f"고집 {look['firmness']:.2f}/1" in look["text"] and f"엉뚱함 수용 {look['openness']:.2f}/1" in look["text"]
    # The same friend does not judge the same way at every table.
    for index in range(3):
        assert len({agents[index].outlook["yardstick"] for agents in tables}) == 3
        assert len({agents[index].outlook["firmness"] for agents in tables}) > 10
    # The speaking style stays the friend's own.
    assert len({agents[0].persona for agents in tables}) == 1


def test_dials_turn_into_words_the_model_can_follow():
    firm = draw_outlook("sol", FixedRng(.95, 0))["text"]
    soft = draw_outlook("sol", FixedRng(.15, 1))["text"]
    assert "안 굽힌다" in firm and "회의적" in firm
    assert "잘 설득되는" in soft and "재밌어하며" in soft


def test_outlook_reaches_speech_and_turn_choice():
    agent = make_agents(["sol"], rng=random.Random(3))[0]
    payload = json.loads(context(agent, {"topic": "t", "recent": [], "early": []}))
    assert payload["outlook"] == agent.outlook["text"]
    assert agent.public()["outlook"]["firmness"] == agent.outlook["firmness"]
    assert "outlook" in profile_text("focused") and "outlook" in profile_text("focused_decision")


def test_the_friend_answering_the_user_judges_the_idea_instead_of_rubber_stamping_it():
    recent = lines(("naru", "민트", "묵은지에 싸 먹자"), ("user", "나", "나는 다른 게 맞는 것 같아"))
    shape = turn_shape(recent, [], [], 10, random.Random(0), drift="balanced", since_user=0)
    text = turn_instructions(make_agents(["mio"])[0], {"recent": recent, "turn_shape": shape, "since_user": 0}, True)
    assert USER_REPLY_HINT in text and "무조건 맞춰 주지 마" in text


def test_the_friends_after_the_first_answer_do_not_just_pile_on():
    assert "맞장구치지 말고" in FOLLOW_HINT and "솔직하게" in FOLLOW_HINT
    recent = lines(("user", "나", "나는 다른 게 맞는 것 같아"), ("sol", "보라", "좋아, 그걸로 가자"))
    view = {"topic": "t", "conversation_style": "focused", "goal": "", "early": [], "dialogue": {}, "recent": recent,
            "since_user": 1, "turn_shape": turn_shape(recent, [], [], 10, random.Random(0), drift="balanced", since_user=1)}
    last = speech_messages(make_agents(["naru"])[0], view, Decision(desire=.9, relevance=.8, novelty=.7, thought="", interest=""))[-1]["content"]
    assert FOLLOW_HINT in last and USER_REPLY_HINT not in last


def test_shared_rules_say_reacting_first_is_not_agreeing():
    focused = profile_text("focused")
    assert "찬성한다는 뜻이 아니다" in focused and "따라 동의하지 않는다" in focused
    assert "쉽게 버리지 말고" in focused
    assert "무조건 맞춰 주지 않는다" in profile_text("free")
    assert "무조건 찬성이 아니다" in profile_text("focused_decision")


def test_no_fixed_common_sense_rule_only_the_drawn_dial_decides():
    # How far a strange idea gets is each table's openness dial, not a rule every friend shares.
    for text in (profile_text("focused"), profile_text("free"), FOLLOW_HINT, USER_REPLY_HINT):
        assert "상식" not in text
    assert "편든다" in profile_text("focused") and "엉뚱함 수용을 따른다" in profile_text("focused")
