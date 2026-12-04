import asyncio
import json
import time

import httpx
import pytest

from bstom.config import Settings
from bstom.engine import Session
from bstom.jev import JevSelector
from bstom.llm import CallGate, GeminiLLM, ProviderError
from bstom.models import Decision, Request


@pytest.mark.asyncio
async def test_daily_quota_retry_info_persists_and_does_not_block_jev(tmp_path):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), gemini_api_key='fake', jev_api_key='fake-decision')
    gate = CallGate(cfg)
    provider = GeminiLLM(cfg, gate)
    selector = JevSelector(cfg)
    error = {'error':{'message':'private echoed key', 'details':[
        {'@type':'type.googleapis.com/google.rpc.QuotaFailure','violations':[
            {'quotaId':'GenerateRequestsPerDayPerProjectPerModel-FreeTier'}]},
        {'@type':'type.googleapis.com/google.rpc.RetryInfo','retryDelay':'7200s'}]}}
    try:
        with pytest.raises(ProviderError, match='daily_quota_exhausted') as caught:
            provider.check(httpx.Response(429, json=error))
        assert caught.value.retry_after == 7200
        restarted = CallGate(cfg)
        assert restarted.wait_status()['reason'] == 'daily_quota_exhausted'
        assert restarted.wait_status()['seconds'] > 7198
        assert selector.gate.wait_status() is None
        record = gate.daily_quota_path.read_text(encoding='utf-8')
        assert 'fake' not in record and 'private' not in record
        s = Session('한도', provider, cfg)
        async with asyncio.timeout(.5):
            with pytest.raises(ProviderError, match='daily_quota_exhausted'):
                async with restarted.call(s):
                    raise AssertionError('must not make a request')
        assert s.calls == 0
        # A different credential does not inherit this credential's cached block.
        assert CallGate(cfg.model_copy(update={'gemini_api_key':'another-fake'})).wait_status() is None
    finally:
        await provider.close()
        await selector.close()


@pytest.mark.asyncio
async def test_minute_quota_uses_provider_retry_info_without_daily_pause(tmp_path):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path))
    gate = CallGate(cfg)
    provider = GeminiLLM(cfg, gate)
    try:
        with pytest.raises(ProviderError, match='rate_limited'):
            provider.check(httpx.Response(429, json={'error':{'details':[
                {'@type':'type.googleapis.com/google.rpc.QuotaFailure','violations':[{'quotaId':'PerMinute'}]},
                {'@type':'type.googleapis.com/google.rpc.RetryInfo','retryDelay':'90s'}]}}))
        assert gate.wait_status()['reason'] == 'provider_retry'
        assert gate.wait_status()['seconds'] >= 89
        assert not gate.daily_quota_path.exists()
    finally:
        await provider.close()


@pytest.mark.asyncio
async def test_daily_failure_pauses_without_retrying_and_preserves_user_input(tmp_path):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), turn_pause_seconds=0)
    class Provider:
        def __init__(self):
            self.gate = CallGate(cfg)
            self.decisions = self.speeches = 0
        async def decide_all(self, s):
            self.decisions += 1
            return {a.id:Decision(desire=.9 if a.id == 'naru' else .1, relevance=.8, novelty=.8,
                                 thought='답하기', interest='') for a in s.agents}
        async def stream(self, *args):
            self.speeches += 1
            self.gate.remember_daily_quota(7200)
            raise ProviderError('daily_quota_exhausted',7200)
            yield ''
    p = Provider()
    s = Session('한도',p,cfg,conversation_style='focused')
    await s.start(wait_for_user=True)
    try:
        await s.user_message('첫 생각')
        async with asyncio.timeout(3):
            while s.status != 'paused' or s.tasks:
                await asyncio.sleep(.01)
        assert p.decisions == p.speeches == 1
        assert [m.text for m in s.messages] == ['첫 생각']
        assert s.active_message is None and not s.requests
        await s.resume()
        await s.user_message('쉬는 동안 새 생각')
        await asyncio.sleep(.15)
        assert s.status == 'paused' and p.decisions == p.speeches == 1
        assert s.messages[-1].text == '쉬는 동안 새 생각'
        assert any(e['type'] == 'session_paused' and e['data'].get('reason') == 'daily_quota_exhausted' for e in s.events)
        p.gate.blocked_until = time.monotonic() - 1
        # Simulate a day of quota pause without waiting or counting it as active time.
        s.started -= 86400
        s.paused_at -= 86400
        await s.resume()
        assert s.status == 'running'
        assert time.monotonic() - s.started < 3 and s.paused_at is None
    finally:
        await s.end()
