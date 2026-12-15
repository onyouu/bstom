from bstom.config import Settings
from bstom.engine import Session
from bstom.models import Decision, Message


def test_bridge_does_not_hand_one_friend_every_other_turn(tmp_path):
    """sol always looks like the best fit; the bridge must still spread the turns."""
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), jev_api_key='fake')
    s = Session('테이블', None, cfg, conversation_style='focused')
    fit = {'sol': .95, 'naru': .55, 'mio': .5}
    plans = {k: Decision(desire=.2, relevance=v, novelty=v, thought='', interest='') for k, v in fit.items()}
    turns = []
    for i in range(12):
        who = s.bridge_speaker(plans)
        turns.append(who.id)
        s.messages.append(Message(who.id, who.name, f'말 {i}', id=f'm{i}'))
        who.last_spoke = i
    assert all(a != b for a, b in zip(turns, turns[1:]))
    assert max(turns.count(k) for k in fit) <= 5
    assert min(turns.count(k) for k in fit) >= 3


def test_jev_pick_is_handed_on_when_one_friend_takes_every_other_turn(tmp_path):
    """Replays the real table where JEV picked sol whenever sol had not just spoken."""
    from bstom.jev import JevSelector
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), jev_api_key='fake')
    s = Session('테이블', None, cfg, conversation_style='focused')
    turns = []
    for i in range(12):
        latest = s.messages[-1].speaker if s.messages else None
        jev_pick = 'sol' if latest != 'sol' else ('naru' if i % 4 == 1 else 'mio')
        plans = {a.id: Decision(desire=.65 if a.id == jev_pick else .3, relevance=.6, novelty=.6,
                                thought='말하기' if a.id == jev_pick else '', interest='', reply_to=None)
                 for a in s.agents}
        who = JevSelector.share_floor(plans, jev_pick, s)
        assert plans[who].thought and plans[who].desire >= .5
        assert all(not p.thought for k, p in plans.items() if k != who)
        turns.append(who)
        agent = next(a for a in s.agents if a.id == who)
        s.messages.append(Message(who, agent.name, f'말 {i}', id=f'm{i}'))
    assert all(a != b for a, b in zip(turns, turns[1:]))
    assert turns.count('sol') <= 5
    # Phase 2: the third friend comes in within five lines (was three), so two friends can trade a few lines.
    assert min(turns.count(k) for k in ('naru', 'mio')) >= 2
    assert all(k in turns[i:i + 5] for k in ('naru', 'sol', 'mio') for i in range(len(turns) - 4))


def test_two_friends_cannot_just_take_turns(tmp_path):
    """Replays the table where JEV alternated sol and mio and naru rarely got a word in."""
    from bstom.jev import JevSelector
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), jev_api_key='fake')
    s = Session('테이블', None, cfg, conversation_style='focused')
    turns = []
    for i in range(12):
        latest = s.messages[-1].speaker if s.messages else None
        jev_pick = 'mio' if latest == 'sol' else 'sol'
        plans = {a.id: Decision(desire=.65 if a.id == jev_pick else .3, relevance=.6, novelty=.6,
                                thought='말하기' if a.id == jev_pick else '', interest='')
                 for a in s.agents}
        who = JevSelector.share_floor(plans, jev_pick, s)
        turns.append(who)
        agent = next(a for a in s.agents if a.id == who)
        s.messages.append(Message(who, agent.name, f'말 {i}', id=f'm{i}'))
    # Phase 2: two friends may trade a few lines while the third listens (a real exchange, not a rota), but the
    # third is never left out for more than four lines in a row.
    assert turns.count('naru') >= 2
    assert all('naru' in turns[i:i + 5] for i in range(len(turns) - 4))
