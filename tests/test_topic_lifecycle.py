import asyncio
import importlib

import httpx
import pytest

from bstom.config import Settings
from bstom.engine import Session
from bstom.models import Decision


class Talking:
    def __init__(self):
        self.calls = 0

    async def decide_all(self, session):
        self.calls += 1
        return {session.agents[0].id: Decision(desire=.8, relevance=.9, novelty=.8, thought='새 생각', interest='학교')}

    async def stream(self, *args):
        yield '종이로 작은 극장을 만들자.'


@pytest.mark.asyncio
async def test_first_message_starts_once_and_controls_cannot_bypass_wait(tmp_path):
    provider = Talking()
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), turn_pause_seconds=.1, turn_reading_chars_per_second=0)
    session = Session('학교', provider, cfg)
    await session.start(wait_for_user=True)
    try:
        await session.pause()
        await session.resume()
        await session.continue_conversation()
        await asyncio.sleep(.1)
        assert session.snapshot()['waiting_for_start']
        assert not session.tasks and not session.messages and provider.calls == 0
        await asyncio.gather(session.user_message('종이로 뭘 할까?'), session.user_message('축제에 쓰자'))
        async with asyncio.timeout(2):
            while len([m for m in session.messages if m.finished and m.speaker != 'user']) < 3:
                await asyncio.sleep(.01)
        assert not session.waiting_for_start
        assert len(session.tasks) == 2
        assert len([m for m in session.messages if m.speaker == 'user']) == 2
        assert not session.awaiting_user
    finally:
        await session.end()


@pytest.mark.asyncio
async def test_new_topic_cancels_old_generation_and_rejects_invalid_replacement(tmp_path, monkeypatch):
    module = importlib.import_module('bstom.app')
    monkeypatch.setattr(module, 'sessions', {})
    monkeypatch.setattr(module, 'session_creation_lock', asyncio.Lock())
    monkeypatch.setattr(module.settings, 'data_dir', str(tmp_path))
    entered, cancelled = asyncio.Event(), asyncio.Event()

    class Slow(Talking):
        async def decide_all(self, session):
            entered.set()
            try:
                await asyncio.sleep(10)
            finally:
                cancelled.set()

    monkeypatch.setattr(module, 'mock', Slow())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=module.app), base_url='http://testserver') as client:
        old = (await client.post('/api/sessions', json={'topic':'이전 주제'})).json()
        await client.post(f"/api/sessions/{old['id']}/message", json={'text':'내 첫 생각'})
        await asyncio.wait_for(entered.wait(), 1)
        bad = await client.post('/api/sessions', json={'topic':' ', 'replace_active':True})
        assert bad.status_code == 422 and module.sessions[old['id']].status == 'running'
        new = (await client.post('/api/sessions', json={'topic':'새 주제', 'replace_active':True})).json()
        assert cancelled.is_set()
        assert module.sessions[old['id']].status == 'ended'
        assert not module.sessions[old['id']].tasks
        assert new['waiting_for_start'] and new['messages'] == [] and new['calls'] == 0
        assert (tmp_path / f"{old['id']}.json").exists()
        assert (await client.post(f"/api/sessions/{old['id']}/message", json={'text':'늦은 이전 발언'})).status_code == 409
        await module.sessions[new['id']].end()


@pytest.mark.asyncio
async def test_concurrent_new_tables_leave_only_one_active(tmp_path, monkeypatch):
    module = importlib.import_module('bstom.app')
    monkeypatch.setattr(module, 'sessions', {})
    monkeypatch.setattr(module, 'session_creation_lock', asyncio.Lock())
    monkeypatch.setattr(module.settings, 'data_dir', str(tmp_path))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=module.app), base_url='http://testserver') as client:
        replies = await asyncio.gather(*(client.post('/api/sessions', json={'topic':f'주제 {i}', 'replace_active':True}) for i in range(5)))
        assert all(r.status_code == 201 for r in replies)
        active = [s for s in module.sessions.values() if s.status != 'ended']
        assert len(active) == 1 and active[0].waiting_for_start
        assert all(s.calls == 0 for s in module.sessions.values())
        await active[0].end()
