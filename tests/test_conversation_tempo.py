import asyncio
import json
import time

import httpx
import pytest

from bstom.config import Settings
from bstom.engine import Session
from bstom.jev import JevSelector
from bstom.models import Decision, Message, Request
from bstom.pacing import paced_stream
from test_jev import response_for, transport


def cfg(tmp_path, **kwargs):
    return Settings(_env_file=None, data_dir=str(tmp_path), **kwargs)


async def until(predicate):
    async with asyncio.timeout(2):
        while not predicate():
            await asyncio.sleep(.005)


@pytest.mark.asyncio
async def test_first_chunk_does_not_wait_for_model_completion(tmp_path):
    release = asyncio.Event()

    async def source():
        yield "첫 문장"
        await release.wait()
        yield " 다음 문장"

    stream = paced_stream(source(), cfg(tmp_path), "naru")
    async with asyncio.timeout(.2):
        assert await anext(stream) == "첫 문장"
    release.set()
    assert await anext(stream) == " 다음 문장"
    await stream.aclose()


@pytest.mark.asyncio
async def test_jev_wait_cannot_silence_an_unanswered_user(tmp_path):
    selector = JevSelector(cfg(tmp_path, jev_api_key="test"))
    await transport(selector, lambda request: httpx.Response(200, json=response_for(json.loads(request.content), "wait")))
    session = Session("학교", selector, selector.settings)
    session.status = "paused"
    await session.user_message("이건 어떻게 생각해?")
    plans = await selector.decide_all(session)
    assert len([p for p in plans.values() if p.desire >= .5 and p.thought]) == 1
    assert any(e["type"] == "decision_fallback" and e["data"]["reason"] == "unanswered_user" for e in session.events)
    await selector.close()


@pytest.mark.asyncio
async def test_slow_jev_has_a_bounded_local_fallback(tmp_path):
    selector = JevSelector(cfg(tmp_path, jev_api_key="test", jev_timeout_seconds=.05))

    async def handler(request):
        await asyncio.sleep(5)
        raise AssertionError("the obsolete request must be cancelled")

    await transport(selector, handler)
    session = Session("학교", selector, selector.settings)
    started = time.monotonic()
    plans = await selector.decide_all(session)
    assert time.monotonic() - started < .3
    assert any(p.thought for p in plans.values())
    await selector.close()


class Dialogue:
    def __init__(self):
        self.calls = 0
        self.cancelled = asyncio.Event()

    async def decide_all(self, session):
        self.calls += 1
        if self.calls == 1:
            try:
                await asyncio.sleep(10)
            finally:
                self.cancelled.set()
        return {session.agents[0].id: Decision(desire=.8, relevance=.9, novelty=.8, thought="반응", interest="학교")}

    async def stream(self, *args):
        yield "좋은 생각이야."


@pytest.mark.asyncio
async def test_user_supersedes_slow_judgment_and_has_no_reading_delay(tmp_path):
    provider = Dialogue()
    session = Session("학교", provider, cfg(tmp_path, turn_pause_seconds=10, max_autonomous_turns=1, quiet=False))  # fixed cap
    await session.start()
    await until(lambda: provider.calls == 1)
    await session.user_message("내 말부터 들어 줘")
    await until(lambda: any(m.speaker != "user" and m.finished for m in session.messages))
    assert provider.cancelled.is_set()
    # The bounded wait already rejects the configured ten-second gap. Inspect
    # the chosen gap rather than measuring filesystem/OS load against 500 ms.
    timing = next(e for e in session.events if e["type"] == "speech_timing")
    assert timing["data"]["reading_gap_seconds"] == 0
    await until(lambda: session.awaiting_user)
    assert provider.calls == 2
    await asyncio.sleep(.15)
    assert provider.calls == 2
    await session.continue_conversation()
    assert not session.awaiting_user
    await session.end()


@pytest.mark.asyncio
async def test_default_gap_is_reading_time_but_user_can_interrupt_it(tmp_path):
    provider = Dialogue()
    session = Session("학교", provider, cfg(tmp_path))
    session.status = "running"
    session.last_finished_at = time.monotonic()
    session.last_finished_text = "x" * 224
    session.last_finished_speaker = "mio"
    session.begin_speech(Request(session.agents[0], Decision(desire=.8, relevance=.9, novelty=.8, thought="반응", interest="학교"), 0, 0))
    await until(lambda: any(e["type"] == "turn_gap" for e in session.events))
    gap = next(e["data"]["seconds"] for e in session.events if e["type"] == "turn_gap")
    assert 11.8 <= gap <= 12 and not session.messages
    await session.user_message("다른 의견이야")
    assert len(session.messages) == 1 and session.messages[0].speaker == "user"
    await session.end()


@pytest.mark.asyncio
async def test_jev_wait_after_ai_turn_continues_brainstorm_with_another_friend(tmp_path):
    selector = JevSelector(cfg(tmp_path, jev_api_key="test"))
    await transport(selector, lambda request: httpx.Response(200, json=response_for(json.loads(request.content), "wait")))
    session = Session("종이 축제", selector, selector.settings)
    session.messages.append(Message("sol", "보라", "종이로 거대한 그림자 인형을 만드는 거야.", finished=True))
    plans = await selector.decide_all(session)
    ready = [(agent_id, plan) for agent_id, plan in plans.items() if plan.desire >= .5 and plan.thought]
    assert len(ready) == 1 and ready[0][0] != "sol"
    assert ready[0][1].kind == "association"
    assert any(e["data"].get("reason") == "brainstorm_continuation" for e in session.events)
    await selector.close()


@pytest.mark.asyncio
async def test_default_brainstorm_runs_past_three_turns_without_user_and_pause_cancels_it(tmp_path):
    from bstom.jev import HybridLLM

    settings = cfg(tmp_path, jev_api_key="test", turn_pause_seconds=0, turn_reading_chars_per_second=0,
                   session_max_messages=0)
    selector = JevSelector(settings)
    await transport(selector, lambda request: httpx.Response(200, json=response_for(json.loads(request.content), "wait")))

    class Speech:
        gate = selector.gate
        async def stream(self, agent, view, plan, session):
            yield "새 생각 " + str(len(view["recent"]))

    provider = HybridLLM(Speech(), selector)
    session = Session("종이 축제", provider, settings)
    await session.start()
    try:
        await until(lambda: len([m for m in session.messages if m.finished]) >= 7)
        assert not session.awaiting_user and all(m.speaker != "user" for m in session.messages)
        assert len({m.speaker for m in session.messages}) >= 2
        assert not any(e["type"] == "conversation_idle" for e in session.events)
        await session.pause()
        count, calls = len(session.messages), session.calls
        await asyncio.sleep(.15)
        assert len(session.messages) == count and session.calls == calls
        assert not session.tasks and session.active_agent is None
    finally:
        await session.end()
        await selector.close()
