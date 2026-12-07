import asyncio
import json

import httpx
import pytest

from bstom.config import Settings
from bstom.engine import Session
from bstom.jev import HybridLLM, JevSelector
from bstom.llm import CallGate, make_provider
from bstom.models import Decision


def settings(tmp_path, **kwargs):
    kwargs.setdefault("jev_backend", "typesafe")  # these tests check the TypeSafe transport itself
    return Settings(_env_file=None, data_dir=str(tmp_path), decision_provider="jev",
                    jev_api_key="jev-test-secret", gemini_api_key="speech-test-secret", **kwargs)


def response_for(payload, selected="sol", confidence=.9):
    answers = {}
    for name, question in payload["questions"].items():
        if question["type"] == "score":
            answers[name] = {"type": "score", "score": 3.2, "confidence": .9}
        elif question["type"] == "noul":
            answers[name] = {"type": "noul", "noul": 0}
        else:
            choice = selected if name == "speaker" else "association"
            answers[name] = {"type": "choice", "choice": choice, "confidence": confidence,
                             "probabilities": {k: float(k == choice) for k in question["criteria"]}}
    return {"model": "jev-test", "answers": answers, "usage": {"input_tokens": 500, "output_tokens": 60}}


async def transport(provider, handler):
    await provider.client.aclose()
    provider.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_batch_one_jev_call_and_one_speech_call_with_separate_keys(tmp_path):
    cfg = settings(tmp_path, turn_balance=False)  # checks one call each and separate keys, not who opens
    provider = make_provider(cfg, CallGate(cfg))
    assert isinstance(provider, HybridLLM)
    seen = []

    def jev_handler(request):
        assert request.url == "https://api.typesafe.ai/v1/systemone"
        assert request.headers["authorization"] == "Bearer jev-test-secret"
        assert "x-goog-api-key" not in request.headers
        body = json.loads(request.content)
        assert len(body["state"]["participants"]) == 3
        assert all("고집" in p["outlook"] for p in body["state"]["participants"])
        assert set(body["questions"]["speaker"]["criteria"]) == {"naru", "sol", "mio", "wait"}
        seen.append("decision")
        return httpx.Response(200, json=response_for(body))

    def speech_handler(request):
        assert request.headers["x-goog-api-key"] == "speech-test-secret"
        assert "authorization" not in request.headers
        assert request.url.path.endswith(":streamGenerateContent")
        assert "responseJsonSchema" not in json.loads(request.content)["generationConfig"]
        seen.append("speech")
        return httpx.Response(200, text='data: {"candidates":[{"content":{"parts":[{"text":"작은 실험을 해볼까?"}]},"finishReason":"STOP"}]}\n\n')

    await transport(provider.selector, jev_handler)
    await transport(provider.speech, speech_handler)
    session = Session("도서관", provider, cfg)
    plans = await provider.decide_all(session)
    assert [key for key, plan in plans.items() if plan.desire >= .5] == ["sol"]
    text = "".join([chunk async for chunk in provider.stream(session.agents[1], session.view(), plans["sol"], session)])
    assert text == "작은 실험을 해볼까?" and seen == ["decision", "speech"]
    assert session.call_counts == {"decision": 1, "speech": 1}
    assert provider.gate is not provider.selector.gate
    assert provider.selector.gate.tokens[-1][1] == 500
    await provider.close()


@pytest.mark.asyncio
async def test_unselected_agents_low_confidence_and_invalid_outputs_do_not_speak(tmp_path):
    cfg = settings(tmp_path)
    selector = JevSelector(cfg)
    session = Session("주제", selector, cfg, agent_ids=["naru"])
    payload = selector.payload_for(session)
    for selected, confidence in [("wait", .9), ("naru", .1)]:
        plans, _, _ = selector.parse(response_for(payload, selected, confidence), session, payload)
        assert not plans["naru"].thought and plans["naru"].desire < .5
    for bad in ["sol", "invented-id"]:
        with pytest.raises(ValueError):
            selector.parse(response_for(payload, bad), session, payload)
    for bad in [float("nan"), float("inf"), True, -1, 5, "3"]:
        result = response_for(payload, "naru")
        result["answers"]["naru_desire"]["score"] = bad
        with pytest.raises(ValueError):
            selector.parse(result, session, payload)
    await selector.close()


@pytest.mark.asyncio
async def test_jev_rate_limit_does_not_block_speech_and_auth_error_stops_repeated_calls(tmp_path):
    cfg = settings(tmp_path)
    provider = make_provider(cfg, CallGate(cfg))
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={"retry-after": "600"}, text="private echoed key")
    await transport(provider.selector, handler)
    session = Session("주제", provider, cfg)
    plans = await provider.decide_all(session)
    assert any(p.thought for p in plans.values())
    assert provider.gate.blocked_until == 0 and provider.selector.gate.wait_status()["seconds"] > 599
    await provider.decide_all(session)
    assert len(calls) == 1
    assert "private echoed key" not in session.log_path.read_text(encoding="utf-8")
    provider.selector.gate.blocked_until = 0
    await transport(provider.selector, lambda request: httpx.Response(401, text="private echoed key"))
    await provider.decide_all(session)
    assert provider.selector.disabled
    count = session.calls
    await provider.decide_all(session)
    assert session.calls == count
    await provider.close()


@pytest.mark.asyncio
async def test_central_loop_bridges_silence_without_repolling_and_ignores_stale_user_decision(tmp_path):
    cfg = settings(tmp_path, reevaluate_seconds=.05)
    class Quiet:
        def __init__(self):
            self.calls = 0
            self.entered = asyncio.Event()
            self.release = asyncio.Event()
        async def decide_all(self, session):
            self.calls += 1
            self.entered.set()
            if self.calls == 1:
                await self.release.wait()
                return {"naru": Decision(desire=.9, relevance=.9, novelty=.9, thought="old", interest="old")}
            return {}
        async def stream(self, agent, view, plan, session):
            assert view["recent"][-1]["speaker"] == "user"
            assert plan.thought != "old"
            yield "새 생각"
    quiet = Quiet()
    session = Session("주제", quiet, cfg)
    await session.start()
    try:
        await asyncio.wait_for(quiet.entered.wait(), 1)
        await session.user_message("새로운 사용자 생각")
        quiet.release.set()
        async with asyncio.timeout(1):
            while quiet.calls < 2:
                await asyncio.sleep(.01)
        await asyncio.sleep(.2)
        assert quiet.calls == 2
        assert not session.requests and session.active_agent
        assert not session.awaiting_user
        assert len(session.messages) == 1 and session.messages[0].speaker == "user"
        await session.pause()
        await session.resume()
        await asyncio.sleep(.1)
        assert quiet.calls == 3
    finally:
        await session.end()


@pytest.mark.asyncio
async def test_jev_readiness_and_ollama_fast_mode_are_separate(tmp_path):
    cfg = settings(tmp_path, llm_provider="ollama", llm_base_url="http://127.0.0.1:11434")
    provider = make_provider(cfg, CallGate(cfg))
    assert provider.speech.settings.ollama_fast_mode is False and cfg.ollama_fast_mode is True
    assert cfg.live_available
    assert not cfg.model_copy(update={"jev_api_key": ""}).live_available
    await provider.close()
