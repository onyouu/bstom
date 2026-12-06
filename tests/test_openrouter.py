import asyncio
import json

import httpx
import pytest

from bstom.config import Settings
from bstom.engine import Session
from bstom.llm import CallGate, OpenRouterLLM, ProviderError, make_provider
from bstom.models import Decision


def config(tmp_path):
    return Settings(_env_file=None, data_dir=str(tmp_path), llm_provider='openrouter',
                    llm_base_url='https://openrouter.ai/api/v1', llm_model='google/gemini-3.8-flash',
                    openrouter_api_key='fake-router', gemini_api_key='fake-google',
                    llm_api_key='fake-other', jev_api_key='fake-jev', decision_provider='jev',
                    turn_pause_seconds=0, turn_balance=False, jev_backend='typesafe')  # TypeSafe transport, not who opens


async def transport(provider, handler):
    await provider.client.aclose()
    provider.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_jev_and_openrouter_use_separate_keys_gates_and_calls(tmp_path):
    cfg = config(tmp_path)
    provider = make_provider(cfg, CallGate(cfg))
    assert isinstance(provider.speech, OpenRouterLLM)
    assert cfg.active_api_key == 'fake-router'
    seen = []

    def judgment(request):
        assert request.url.host == 'api.typesafe.ai'
        assert request.headers['authorization'] == 'Bearer fake-jev'
        body = json.loads(request.content)
        answers = {}
        for name, question in body['questions'].items():
            if question['type'] == 'score':
                answers[name] = dict(type='score', score=3.2, confidence=.9)
            elif question['type'] == 'noul':
                answers[name] = dict(type='noul', noul=0)
            else:
                choice = 'sol' if name == 'speaker' else 'association'
                answers[name] = dict(type='choice', choice=choice, confidence=.9,
                                     probabilities={key: float(key == choice) for key in question['criteria']})
        seen.append('judgment')
        return httpx.Response(200, json={'answers': answers})

    def speech(request):
        assert request.url == 'https://openrouter.ai/api/v1/chat/completions'
        assert request.headers['authorization'] == 'Bearer fake-router'
        assert 'x-goog-api-key' not in request.headers
        body = json.loads(request.content)
        assert body['model'] == 'google/gemini-3.8-flash'
        assert body['max_tokens'] == cfg.max_output_tokens
        assert 'max_completion_tokens' not in body and 'response_format' not in body
        assert body['reasoning'] == {'effort': 'minimal', 'exclude': True}
        assert body['stream'] and body['stream_options']['include_usage']
        seen.append('speech')
        items = [{'choices': [{'delta': {'reasoning': 'hidden'}}]},
                 {'choices': [{'delta': {'content': '그걸 직접 만들어 볼까?'}}]},
                 {'choices': [], 'usage': {'total_tokens': 81}}]
        return httpx.Response(200, text=''.join('data: '+json.dumps(item)+'\n\n' for item in items)+'data: [DONE]\n\n')

    await transport(provider.selector, judgment)
    await transport(provider.speech, speech)
    try:
        session = Session('작은 실험', provider, cfg)
        plans = await provider.decide_all(session)
        assert plans['sol'].desire >= .5
        text = ''.join([chunk async for chunk in provider.stream(session.agents[1], session.view(), plans['sol'], session)])
        assert text == '그걸 직접 만들어 볼까?'
        assert seen == ['judgment', 'speech']
        assert session.call_counts == {'decision': 1, 'speech': 1}
        assert provider.gate is not provider.selector.gate
        assert provider.gate.tokens[-1][1] == 81
    finally:
        await provider.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('status,code', [(402, 'credit_required'), (401, 'authentication_failed'), (403, 'authentication_failed')])
async def test_terminal_provider_error_pauses_without_automatic_retry(tmp_path, status, code):
    cfg = config(tmp_path)
    speech = OpenRouterLLM(cfg, CallGate(cfg))
    requests = []

    def failure(request):
        requests.append(request.url.path)
        return httpx.Response(status, text='private echoed prompt and credential')

    await transport(speech, failure)

    class Provider:
        gate = speech.gate

        async def decide_all(self, session):
            return {agent.id: Decision(desire=.9 if agent.id == 'naru' else .1,
                                       relevance=.8, novelty=.8, thought='답하기', interest='')
                    for agent in session.agents}

        async def stream(self, *args):
            async for chunk in speech.stream(*args):
                yield chunk

    session = Session('실험', Provider(), cfg, conversation_style='focused')
    try:
        await session.start(wait_for_user=True)
        await session.user_message('첫 생각')
        async with asyncio.timeout(3):
            while session.status != 'paused' or session.tasks:
                await asyncio.sleep(.01)
        await session.user_message('입력한 내용은 보관')
        await asyncio.sleep(.1)
        assert len(requests) == 1
        assert [message.text for message in session.messages] == ['첫 생각', '입력한 내용은 보관']
        assert session.active_message is None and not session.requests
        errors = [event for event in session.events if event['type'] == 'provider_error']
        assert errors[-1]['data']['code'] == code
        assert 'private' not in json.dumps(errors)
        with pytest.raises(ProviderError) as caught:
            speech.check(httpx.Response(status))
        assert caught.value.requires_user_action
    finally:
        await session.end()
        await speech.close()
