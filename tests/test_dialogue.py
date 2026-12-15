import json

import httpx
import pytest

from bstom.config import Settings
from bstom.dialogue import dialogue_context
from bstom.engine import Session
from bstom.jev import JevSelector
from bstom.llm import CallGate, make_provider
from bstom.models import Decision, Message, Request
from bstom.prompts import speech_aliases, speech_messages


def table(tmp_path, style='focused'):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), jev_api_key='fake', speech_context='full')  # Phase 3 prompt shape; lean: test_phase4
    return Session('테이블', None, cfg, conversation_style=style)


def answers(payload, speaker='naru', target='new_branch', carry='none'):
    result = {}
    for key, q in payload['questions'].items():
        if q['type'] == 'score':
            result[key] = {'score':3}
        elif q['type'] == 'noul':
            result[key] = {'noul':0}
        else:
            choice = (speaker if key == 'speaker' else carry if key == 'keep_in_view'
                      else 'answer' if key == 'contribution'
                      else target if key.endswith('_reply_to') else 'reaction')
            result[key] = {'choice':choice, 'confidence':.9}
    return {'answers':result}


def test_old_own_turn_user_condition_and_reply_antecedent_survive(tmp_path):
    s = table(tmp_path)
    original = Message('naru', '초록', '내 이전 주장', finished=True)
    user = Message('user', '나', '중간에 추가한 조건', finished=True)
    s.messages = [Message('user', '나', '처음 의도', finished=True), original, user]
    s.messages.extend(Message('sol', '보라', f'다른 말 {i}', finished=True) for i in range(30))
    objection = Message('mio', '살구', '그 주장에 반론', reply_to=original.id, finished=True)
    s.messages.append(objection)
    view = s.view()
    source = {m['id']:m for m in view['dialogue']['sources']}
    assert original.id in source and user.id in source
    plan = Decision(desire=.9, relevance=.9, novelty=.8, thought='응답', interest='', reply_to=objection.id)
    context = json.loads(speech_messages(s.agents[0], view, plan)[1]['content'])
    assert context['response_target']['text'] == objection.text
    assert speech_aliases(view)[original.id] in context['your_previous_message_ids']
    assert source[objection.id]['reply_to'] == original.id
    assert len(source) <= 29


def test_context_is_bounded_with_long_chains_and_only_visible_text(tmp_path):
    s = table(tmp_path)
    for i in range(500):
        s.messages.append(Message(s.agents[i % 3].id, '친구', '긴 말' * 400,
                                  reply_to=s.messages[-1].id if s.messages else None, finished=True))
    s.messages.append(Message('mio', '살구', '', finished=False))
    context = dialogue_context(s.messages, s.agents, [m.id for m in s.messages[1:5]])
    assert len(context['sources']) <= 29
    assert all(0 < len(m['text']) <= 360 for m in context['sources'])
    assert s.messages[-1].id not in {m['id'] for m in context['sources']}


@pytest.mark.asyncio
async def test_typed_anchor_validates_entire_batch_before_retaining(tmp_path):
    s = table(tmp_path)
    m = Message('user', '나', '실제 조건', finished=True)
    s.messages.append(m)
    selector = JevSelector(s.settings)
    try:
        p = selector.payload_for(s)
        assert len(p['questions']) == 25  # 21 + safety (Phase 1) + flow, move, user_intent (Phase 2)
        result = answers(p, target=m.id, carry=m.id)
        invalid_move = answers(p, target=m.id, carry=m.id)
        invalid_move['answers']['contribution']['choice'] = 'invented_plan'
        with pytest.raises(ValueError, match='invalid_contribution'):
            selector.parse(invalid_move, s, p)
        assert not s.retained_message_ids
        result['answers']['mio_reply_to']['choice'] = 'invented-id'
        with pytest.raises(ValueError, match='invalid_reference'):
            selector.parse(result, s, p)
        assert s.retained_message_ids == []
        plans, selected, _ = selector.parse(answers(p, target=m.id, carry=m.id), s, p)
        assert selected == 'naru' and plans[selected].reply_to == m.id
        assert s.retained_message_ids == [m.id]
        # A stale decision may not change carried context after a user intervention.
        s.retained_message_ids.clear()
        s.epoch += 1
        selector.parse(answers(p, target=m.id, carry=m.id), s, p)
        assert not s.retained_message_ids
    finally:
        await selector.close()


@pytest.mark.asyncio
async def test_one_batch_call_carries_references_and_free_mode_is_isolated(tmp_path):
    s = table(tmp_path)
    selector = JevSelector(s.settings)
    m = Message('user', '나', '새 조건', finished=True)
    s.messages.append(m)
    await selector.client.aclose()
    seen = []
    def handler(request):
        p = json.loads(request.content)
        seen.append(p)
        return httpx.Response(200, json=answers(p, target=m.id, carry=m.id))
    selector.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        plans = await selector.decide_all(s)
        assert len(seen) == 1 and s.call_counts == {'decision':1, 'speech':0}
        assert plans['naru'].reply_to == m.id
        free = table(tmp_path, 'free')
        p = selector.payload_for(free)
        assert len(p['questions']) == 20 and 'dialogue' not in p['state']
        assert all(not key.endswith('_reply_to') for key in p['questions'])
        assert 'dialogue' not in free.view()
    finally:
        await selector.close()


@pytest.mark.asyncio
async def test_reference_persists_but_unpublished_reply_never_enters_context(tmp_path):
    s = table(tmp_path)
    m = Message('user', '나', '보이는 말', finished=True)
    s.messages.append(m)
    s.status = 'running'
    class Speech:
        async def stream(self, *args):
            yield '응답 내용'
    s.provider = Speech()
    plan = Decision(desire=.9, relevance=.9, novelty=.5, thought='응답', interest='', reply_to=m.id)
    s.begin_speech(Request(s.agents[0], plan, s.revision, s.epoch))
    assert len(s.view()['dialogue']['sources']) == 1
    await s.speech_task
    assert s.messages[-1].reply_to == m.id
    saved = json.loads(s.history_path.read_text(encoding='utf-8'))
    assert saved['messages'][-1]['reply_to'] == m.id
    await s.end()


@pytest.mark.asyncio
async def test_live_pipeline_passes_anchor_to_speech_and_persists_visible_reply(tmp_path):
    import asyncio
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), decision_provider='jev',
                   jev_api_key='fake-selector', gemini_api_key='fake-speech', session_max_calls=2,
                   turn_pause_seconds=0, brainstorm_pause_seconds=.05, speech_context='full')
    provider = make_provider(cfg, CallGate(cfg))
    s = Session('새 테이블', provider, cfg, 'compatible', conversation_style='focused')
    seen = []
    def decision(request):
        p = json.loads(request.content)
        target = p['state']['dialogue']['sources'][-1]['id']
        assert p['state']['turn_context']['latest_user_id'] == target
        seen.append('decision')
        return httpx.Response(200, json=answers(p, target=target, carry=target))
    def speech(request):
        p = json.loads(request.content)
        context = json.loads(p['contents'][0]['parts'][0]['text'])
        assert context['response_target']['id'] == speech_aliases(s.view())[s.messages[0].id]
        assert context['response_target']['text'] == '첫 사용자 조건'
        assert context['turn_context']['latest_message_id'] == speech_aliases(s.view())[s.messages[0].id]
        seen.append('speech')
        return httpx.Response(200, text='data: {"candidates":[{"content":{"parts":[{"text":"조건에 이어서 말한다."}]},"finishReason":"STOP"}]}\n\n')
    await provider.selector.client.aclose()
    await provider.speech.client.aclose()
    provider.selector.client = httpx.AsyncClient(transport=httpx.MockTransport(decision))
    provider.speech.client = httpx.AsyncClient(transport=httpx.MockTransport(speech))
    try:
        await s.start(wait_for_user=True)
        assert not seen
        await s.user_message('첫 사용자 조건')
        async with asyncio.timeout(4):
            # The call limit pauses the table (it no longer ends it).
            while not (s.status == 'paused' and s.pause_reason == 'call_budget'):
                await asyncio.sleep(.01)
        assert seen == ['decision','speech']
        assert s.messages[1].finished and not s.messages[1].interrupted
        assert s.messages[1].reply_to == s.messages[0].id
        record = json.loads(s.history_path.read_text(encoding='utf-8'))
        assert record['messages'][1]['reply_to'] == s.messages[0].id
        assert record['call_counts'] == {'decision':1,'speech':1}
    finally:
        await s.end()
        await provider.close()
