import json

import pytest
from pydantic import ValidationError

from bstom.app import NewSession
from bstom.characters import DEFAULT_IDS, ROSTER, make_agents
from bstom.prompts import context


def test_table_has_exactly_the_three_original_friends_with_ui_names():
    assert [(a.id, a.name) for a in make_agents()] == [("naru", "민트"), ("sol", "보라"), ("mio", "핑크")]
    assert DEFAULT_IDS == ("naru", "sol", "mio") and set(ROSTER) == set(DEFAULT_IDS)


def test_friends_have_distinct_personalities_and_removed_ids_are_rejected():
    personas = [a.persona for a in make_agents()]
    assert all(personas) and len(set(personas)) == len(personas)
    with pytest.raises(ValidationError):
        NewSession(topic="t", agent_ids=["lemon", "naru"])


def test_personality_reaches_the_model_context():
    agent = make_agents(["mio"])[0]
    payload = json.loads(context(agent, {"topic": "t", "recent": [], "early": []}))
    assert payload["name"] == "핑크" and "비유" in payload["personality"]
