import json

from bstom.app import NewSession
from bstom.characters import DEFAULT_IDS, ROSTER, make_agents
from bstom.prompts import context


def test_default_table_keeps_the_original_three_with_ui_names():
    assert [(a.id, a.name) for a in make_agents()] == [("naru", "민트"), ("sol", "보라"), ("mio", "핑크")]
    assert DEFAULT_IDS == ("naru", "sol", "mio")


def test_new_friends_are_selectable_and_have_distinct_personalities():
    chosen = make_agents(["lemon", "sky", "cocoa"])
    assert [a.name for a in chosen] == ["레몬", "하늘", "코코"]
    personas = [a.persona for a in make_agents(list(ROSTER))]
    assert all(personas) and len(set(personas)) == len(personas)
    assert NewSession(topic="t", agent_ids=["lemon", "naru"]).agent_ids == ["lemon", "naru"]


def test_personality_reaches_the_model_context():
    agent = make_agents(["sky"])[0]
    payload = json.loads(context(agent, {"topic": "t", "recent": [], "early": []}))
    assert payload["name"] == "하늘" and "만약에" in payload["personality"]
