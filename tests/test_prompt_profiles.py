import asyncio
import importlib
import json

import httpx
import pytest

from bstom.config import Settings
from bstom.engine import Session
from bstom.jev import JevSelector, KINDS
from bstom.models import Decision, Message
from bstom import prompts


def make_session(tmp_path, style, goal=''):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path))
    return Session('처음 주제', None, cfg, conversation_style=style, goal=goal)


def test_goal_survives_long_conversation_and_reaches_both_model_contexts(tmp_path):
    session = make_session(tmp_path, 'focused', '비교할 기준 찾기')
    session.messages.append(Message('user', '나', '첫 의도', finished=True))
    session.messages.extend(Message('mio', '살구', f'옆길 {i}', finished=True) for i in range(20))
    view = session.view()
    assert len(view['recent']) == 7
    data = json.loads(prompts.speech_messages(session.agents[2], view, Decision(
        desire=.8, relevance=.8, novelty=.8, thought='의견', interest='관심'))[1]['content'])
    assert data['topic'] == session.topic and data['goal'] == session.goal
    first = prompts.speech_aliases(view)[session.messages[0].id]
    assert data['early'][0] == first
    # The first intent is still there, said once: in task.request, which its source points to.
    assert data['task']['request'] == '첫 의도'
    assert next(m for m in data['dialogue']['sources'] if m['id'] == first)['text'] == '(task.request와 같음)'
    assert session.snapshot()['conversation_style'] == 'focused'
    assert session.snapshot()['goal'] == session.goal


@pytest.mark.asyncio
async def test_jev_gets_goal_and_uses_only_selected_profile_guidance(tmp_path):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), jev_api_key='test')
    selector = JevSelector(cfg)
    try:
        focus = Session('주제', selector, cfg, conversation_style='focused', goal='작은 실험 하나')
        free = Session('주제', selector, cfg, conversation_style='free')
        focused_payload, free_payload = selector.payload_for(focus), selector.payload_for(free)
        assert focused_payload['state']['goal'] == '작은 실험 하나'
        assert focused_payload['state']['conversation_guidance'] == prompts.profile_text('focused_decision')
        assert 'conversation_guidance' not in free_payload['state']
        assert 'state.conversation_guidance' not in free_payload['questions']['speaker']['instructions']
    finally:
        await selector.close()


@pytest.mark.asyncio
async def test_focused_contribution_guidance_reaches_selection_speech_and_fallback(tmp_path):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), jev_api_key='test')
    selector = JevSelector(cfg)
    try:
        for style in ('focused', 'free'):
            session = Session('주제', selector, cfg, conversation_style=style)
            payload = selector.payload_for(session)
            descriptions = prompts.participation_kinds(style, KINDS)
            assert payload['questions']['sol_kind']['criteria'] == descriptions
            answers = {'speaker': {'choice':'sol', 'confidence':.9}}
            if style == 'focused':
                answers['keep_in_view'] = {'choice':'none'}
                answers['contribution'] = {'choice':'answer'}
            for agent in session.agents:
                answers.update({f'{agent.id}_{key}': {'score':3} for key in ('desire','relevance','novelty')})
                answers[f'{agent.id}_kind'] = {'choice':'reaction'}
                answers[f'{agent.id}_interrupt'] = {'noul':0}
                if style == 'focused':
                    answers[f'{agent.id}_reply_to'] = {'choice':'new_branch'}
            plans, _, _ = selector.parse({'answers':answers}, session, payload)
            expected = prompts.contribution_moves()['answer'] if style == 'focused' else descriptions['reaction']
            assert plans['sol'].thought == expected
            speech_context = json.loads(prompts.speech_messages(session.agents[1], session.view(), plans['sol'])[1]['content'])
            assert speech_context['your_unspoken_thought'] == expected
            assert next(p.thought for p in selector.fallback(session).values() if p.thought) == descriptions['reaction']
        assert prompts.participation_kinds('free', KINDS) is KINDS
        assert prompts.participation_kinds('focused', KINDS) != KINDS
    finally:
        await selector.close()


def test_editable_contribution_guidance_is_validated_and_isolated_from_free(tmp_path, monkeypatch):
    monkeypatch.setattr(prompts, 'PROFILE_DIR', tmp_path)
    path = tmp_path / 'focused_kinds.json'
    descriptions = {key:f'new instruction {key}' for key in KINDS}
    path.write_text(json.dumps(descriptions), encoding='utf-8')
    assert prompts.participation_kinds('focused', KINDS) == descriptions
    descriptions['reaction'] = 'updated instruction'
    path.write_text(json.dumps(descriptions), encoding='utf-8')
    assert prompts.participation_kinds('focused', KINDS)['reaction'] == 'updated instruction'
    for invalid in ({'reaction':'only one'}, {**descriptions, 'reaction':''}):
        path.write_text(json.dumps(invalid), encoding='utf-8')
        with pytest.raises(ValueError, match='invalid_participation_kinds'):
            prompts.participation_kinds('focused', KINDS)
        assert prompts.participation_kinds('free', KINDS) is KINDS


def test_prompt_edits_apply_without_restart_and_do_not_change_free_mode(tmp_path, monkeypatch):
    for name in ('free', 'focused', 'focused_decision'):
        (tmp_path / f'{name}.md').write_text(f'{name} instructions', encoding='utf-8')
    monkeypatch.setattr(prompts, 'PROFILE_DIR', tmp_path)
    assert prompts.conversation_style({'conversation_style':'free'}) == 'free instructions'
    (tmp_path / 'focused.md').write_text('updated instructions', encoding='utf-8')
    assert prompts.conversation_style({'conversation_style':'focused'}) == 'updated instructions'
    assert prompts.conversation_style({'conversation_style':'free'}) == 'free instructions'
    with pytest.raises(ValueError):
        prompts.profile_text('../secrets')


@pytest.mark.asyncio
async def test_new_table_defaults_to_focused_and_can_explicitly_preserve_free(tmp_path, monkeypatch):
    module = importlib.import_module('bstom.app')
    monkeypatch.setattr(module, 'sessions', {})
    monkeypatch.setattr(module, 'session_creation_lock', asyncio.Lock())
    monkeypatch.setattr(module.settings, 'data_dir', str(tmp_path))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=module.app), base_url='http://testserver') as client:
        focused = (await client.post('/api/sessions', json={'topic':'주제', 'goal':'  목적  '})).json()
        free = (await client.post('/api/sessions', json={'topic':'주제', 'conversation_style':'free'})).json()
        try:
            assert focused['conversation_style'] == 'focused' and focused['goal'] == '목적'
            assert free['conversation_style'] == 'free'
            assert focused['calls'] == free['calls'] == 0
            assert (await client.post('/api/sessions', json={'topic':'주제','conversation_style':'anything'})).status_code == 422
            assert (await client.get('/api/sessions/' + free['id'])).json()['conversation_style'] == 'free'
        finally:
            await asyncio.gather(*(s.end() for s in module.sessions.values()))


def test_friends_are_told_they_cannot_open_a_link_the_user_sent(tmp_path):
    session = make_session(tmp_path, 'focused')
    session.messages.append(Message('user', '나', '내 사이트 홍보 방법 알려줘', finished=True))
    decision = Decision(desire=.8, relevance=.8, novelty=.8, thought='의견', interest='관심')
    last = lambda: prompts.speech_messages(session.agents[0], session.view(), decision)[-1]['content']
    assert '링크' not in last()
    session.messages.append(Message('user', '나', 'https://www.example.com', finished=True))
    assert '열어 볼 수 없어' in last()
    assert '링크·파일·사진을 열어 볼 수 없다' in prompts.conversation_style({'conversation_style': 'focused'})


def test_english_table_names_friends_in_english_and_asks_for_english_output(tmp_path):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path))
    english = Session('topic', None, cfg, conversation_style='focused', language='en')
    korean = Session('주제', None, cfg, conversation_style='focused')
    assert [a.name for a in english.agents] == ['Mint', 'Violet', 'Pink']
    assert [a.name for a in korean.agents] == ['민트', '보라', '핑크']
    assert english.snapshot()['language'] == 'en' and 'language' not in korean.view()
    decision = Decision(desire=.8, relevance=.8, novelty=.8, thought='idea', interest='')
    assert prompts.ENGLISH_RULE in prompts.speech_messages(english.agents[0], english.view(), decision)[0]['content']
    assert prompts.ENGLISH_RULE not in prompts.speech_messages(korean.agents[0], korean.view(), decision)[0]['content']
    messages = [{'role': 'system', 'content': 'write'}, {'role': 'user', 'content': '{}'}]
    assert prompts.in_language(messages, 'ko') is messages
    assert prompts.in_language(messages, 'en')[0]['content'].endswith(prompts.WRITE_ENGLISH)
    with pytest.raises(ValueError):
        Session('topic', None, cfg, language='fr')


@pytest.mark.asyncio
async def test_new_table_accepts_english(tmp_path, monkeypatch):
    module = importlib.import_module('bstom.app')
    monkeypatch.setattr(module, 'sessions', {})
    monkeypatch.setattr(module, 'session_creation_lock', asyncio.Lock())
    monkeypatch.setattr(module.settings, 'data_dir', str(tmp_path))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=module.app), base_url='http://testserver') as client:
        made = (await client.post('/api/sessions', json={'topic': 'topic', 'language': 'en'})).json()
        try:
            assert made['language'] == 'en'
            assert (await client.post('/api/sessions', json={'topic': 'x', 'language': 'fr'})).status_code == 422
        finally:
            await asyncio.gather(*(s.end() for s in module.sessions.values()))
