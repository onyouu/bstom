"""Phase 1 (2026-12-09): who is watching, safety limits that pause instead of ending, call records,
bounded retries, and safety flags that keep a risky line from being built on. No paid API is called."""
import asyncio
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from bstom.app import app, settings
from bstom.config import Settings
from bstom.engine import Session
from bstom.llm import BudgetExceeded, CallGate, MockLLM, ProviderError, report_usage
from bstom.models import Message
from bstom.safety import MASK, screen, user_state


def config(tmp_path, **kwargs):
    return Settings(_env_file=None, data_dir=str(tmp_path), bstom_mode="mock", llm_api_key="",
                    **{"reevaluate_seconds": 0.12, "speech_cooldown": 0.05, "mock_chunk_delay": 0.001,
                       "turn_pause_seconds": 0, "turn_reading_chars_per_second": 0, "max_autonomous_turns": 0,
                       "unwatched_pause_seconds": 0, "session_max_calls": 400, **kwargs})


async def until(predicate, timeout=4):
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.005)


def friend_lines(session):
    return [m for m in session.messages if m.speaker != "user" and m.text]


def events(session, kind):
    return [e for e in session.events if e["type"] == kind]


class Paid(MockLLM):
    """MockLLM behind a real CallGate, reporting a price like OpenRouter does. Optionally slow or failing."""

    def __init__(self, settings, cost=0.001, slow=0.0, fail=False, line=None):
        super().__init__(settings)
        self.gate = CallGate(settings)
        self.cost, self.slow, self.fail, self.line = cost, slow, fail, line

    async def decide(self, agent, view, session):
        async with self.gate.call(session, 10, kind="decision", model="judge") as reservation:
            report_usage(session, agent.id, "decision", {"prompt_tokens": 100, "completion_tokens": 5, "cost": self.cost / 4}, reservation)
            return self._decide(agent, view)

    async def stream(self, agent, view, decision, session):
        async with self.gate.call(session, 10, prompt="p1") as reservation:
            if self.fail:
                raise ProviderError("http_500", 0.01)
            await asyncio.sleep(self.slow)
            text = self.line or decision.thought
            for index in range(0, len(text), 6):
                await asyncio.sleep(self.settings.mock_chunk_delay)
                yield text[index:index + 6]
            report_usage(session, agent.id, "speech", {"prompt_tokens": 400, "completion_tokens": 30,
                                                       "prompt_tokens_details": {"cached_tokens": 200}, "cost": self.cost}, reservation)


# ---- presence -----------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_visible_reader_keeps_the_table_and_hidden_tabs_pause_it(tmp_path):
    cfg = config(tmp_path, unwatched_pause_seconds=0.3)
    session = Session("주말 취미", MockLLM(cfg), cfg)
    visible, hidden = asyncio.Queue(), asyncio.Queue()
    for queue in (visible, hidden):
        session.subscribers.add(queue)
    session.set_presence(visible, True, cause="join")
    session.set_presence(hidden, False, cause="join")
    await session.start()
    try:
        # Reading without typing: one visible tab among hidden ones keeps the table going.
        await asyncio.sleep(0.6)
        assert session.status == "running" and friend_lines(session)
        # Every tab hidden: paused after the grace, marked as a pause for having no viewer.
        session.set_presence(visible, False)
        await until(lambda: session.status == "paused")
        assert session.pause_reason == "no_viewer" and session.auto_paused
        # Coming back to the tab lifts that pause by itself.
        assert session.set_presence(hidden, True)
        await session.resume("viewer_returned")
        assert session.status == "running"
        assert events(session, "session_resumed")[-1]["data"]["reason"] == "viewer_returned"
    finally:
        await session.end()


@pytest.mark.asyncio
async def test_refresh_or_short_drop_does_not_pause_and_a_hidden_reconnect_does_not_resume(tmp_path):
    cfg = config(tmp_path, unwatched_pause_seconds=0.4)
    session = Session("카페", MockLLM(cfg), cfg)
    first = asyncio.Queue()
    session.subscribers.add(first)
    session.set_presence(first, True)
    await session.start()
    try:
        session.set_presence(first, left=True)  # refresh: the old connection closes ...
        await asyncio.sleep(0.15)
        again = asyncio.Queue()  # ... and a new one opens within the grace
        session.subscribers.add(again)
        session.set_presence(again, True)
        await asyncio.sleep(0.5)
        assert session.status == "running"
        session.set_presence(again, left=True)  # a longer drop
        await until(lambda: session.status == "paused")
        background = asyncio.Queue()  # a background tab reconnects: still nobody looking
        session.subscribers.add(background)
        assert not session.set_presence(background, False)
        assert session.status == "paused"
    finally:
        await session.end()


@pytest.mark.asyncio
async def test_user_pause_and_budget_pause_do_not_lift_when_the_page_returns(tmp_path):
    cfg = config(tmp_path)
    session = Session("카페", MockLLM(cfg), cfg)
    await session.start()
    try:
        await session.pause()
        queue = asyncio.Queue()
        session.subscribers.add(queue)
        assert not session.set_presence(queue, True)
        await session.resume("viewer_returned")
        assert session.status == "paused" and session.pause_reason == "user"
        await session.resume()
        assert session.status == "running"
    finally:
        await session.end()


def test_presence_over_the_websocket(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    with TestClient(app) as client:
        sid = client.post("/api/sessions", json={"topic": "카페", "mode": "mock"}).json()["id"]
        client.post(f"/api/sessions/{sid}/message", json={"text": "시작"})
        from bstom.app import sessions
        session = sessions[sid]
        with client.websocket_connect(f"/ws/{sid}?visible=0", headers={"origin": "http://testserver"}) as ws:
            ws.receive_json()
            assert session.visible_count() == 0 and len(session.subscribers) == 1
            ws.send_text(json.dumps({"type": "presence", "visible": True}))
            deadline = time.time() + 3
            while session.visible_count() == 0 and time.time() < deadline:
                time.sleep(0.02)
            assert session.visible_count() == 1 and session.watching()
        deadline = time.time() + 3
        while session.subscribers and time.time() < deadline:
            time.sleep(0.02)
        assert not session.subscribers and not session.viewers
        assert [e["data"]["cause"] for e in events(session, "presence")][:3] == ["join", "visible", "leave"]
        client.post(f"/api/sessions/{sid}/end")


# ---- limits ---------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_soft_limit_waits_for_the_user_and_does_not_end_the_table(tmp_path):
    cfg = config(tmp_path, max_autonomous_turns=3)
    session = Session("카페", MockLLM(cfg), cfg)
    await session.start()
    try:
        await until(lambda: session.awaiting_user)
        calls = session.calls
        await asyncio.sleep(0.4)
        assert session.calls == calls and session.status == "running"   # the mock sums up locally: no call
        assert events(session, "budget_reached")[-1]["data"]["scope"] == "soft"
        assert session.concluded == "long" and session.outcome is not None   # the summary card and "go on?"
        await session.continue_conversation()  # the 이어가기 button
        await until(lambda: session.calls > calls)
    finally:
        await session.end()


@pytest.mark.asyncio
async def test_cost_limit_pauses_and_messages_cannot_restart_paid_calls(tmp_path):
    cfg = config(tmp_path, session_max_cost_usd=0.01, max_autonomous_turns=0)
    session = Session("카페", Paid(cfg, cost=0.004), cfg, mode="compatible")
    await session.start()
    try:
        await until(lambda: session.status == "paused", timeout=8)
        assert session.pause_reason == "cost_budget" and session.end_reason is None
        assert session.spent_cost() <= 0.01 + 0.005  # at most the in-flight calls' overshoot
        calls = session.calls
        await session.resume()
        await session.user_message("계속 얘기해 줘")  # kept, but no new paid call
        await asyncio.sleep(0.3)
        assert session.status == "paused" and session.calls == calls
        assert session.messages[-1].speaker == "user"
    finally:
        await session.end()


@pytest.mark.asyncio
async def test_calls_started_together_cannot_all_take_the_last_budget(tmp_path, monkeypatch):
    import bstom.engine
    monkeypatch.setattr(bstom.engine, "LEARNED_COST", {})  # the measured default, not prices other tests reported
    cfg = config(tmp_path, session_max_cost_usd=0.01)
    session = Session("카페", MockLLM(cfg), cfg, mode="compatible")  # paid mode: speech is estimated at $0.0026
    granted = []
    with pytest.raises(BudgetExceeded) as error:
        for _ in range(10):  # none of them has closed yet: each holds its estimate
            granted.append(session.open_call("speech", "m"))
    assert len(granted) == 3 and error.value.reason == "cost_budget"
    for record in granted:
        session.close_call(record, "cancelled")
    # Cancelled calls are still counted at their estimate, since the provider may have billed them.
    assert session.usage["estimated_cost"] == pytest.approx(3 * 0.0026)
    assert session.usage["by_status"] == {"cancelled": 3} and session.reserved_cost == 0


@pytest.mark.asyncio
async def test_results_and_next_topics_count_against_the_hard_limit(tmp_path):
    cfg = config(tmp_path, session_max_calls=1)
    session = Session("카페", MockLLM(cfg), cfg)
    session.messages += [Message("naru", "민트", f"생각 {i}", finished=True) for i in range(4)]
    session.status, session.calls = "ended", 1

    gate = CallGate(cfg)

    class Gated:
        async def complete(self, messages, s, kind="result", max_tokens=None):
            async with gate.call(s, 10, kind=kind):
                return "{}"
    session.provider = Gated()
    outcome = await session.assemble_result()
    assert outcome["source"] != "model" and session.calls == 1


# ---- loop races and retries --------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_pause_mid_request_records_the_cancelled_call_at_its_estimate(tmp_path):
    cfg = config(tmp_path)
    session = Session("카페", Paid(cfg, slow=5), cfg, mode="compatible")
    await session.start()
    try:
        await until(lambda: session.active_agent is not None)
        await asyncio.sleep(0.05)
        await session.pause()
        cancelled = [e for e in events(session, "api_call") if e["data"]["status"] == "cancelled"]
        assert cancelled and cancelled[-1]["data"]["cost_source"] == "estimated"
        assert session.active_agent is None and not session.tasks and session.reserved_cost == 0
        calls = session.calls
        await asyncio.sleep(0.3)
        assert session.calls == calls  # nothing starts while paused
    finally:
        await session.end()


@pytest.mark.asyncio
async def test_fast_pause_resume_never_runs_two_loops(tmp_path):
    cfg = config(tmp_path)
    session = Session("카페", MockLLM(cfg), cfg)
    await session.start()
    try:
        for _ in range(15):
            await asyncio.gather(session.pause(), session.resume(), session.pause(), session.resume())
        await asyncio.sleep(0.05)
        running = [t for t in asyncio.all_tasks() if t.get_name().startswith(session.id) and not t.done()]
        names = [t.get_name().split(":")[1] for t in running]
        assert names.count("orchestrator") <= 1 and sum(n not in ("orchestrator",) for n in names) <= 3
        assert session.status == "running"
    finally:
        await session.end()
    await asyncio.sleep(0.05)
    assert not [t for t in asyncio.all_tasks() if t.get_name().startswith(session.id) and not t.done()]


@pytest.mark.asyncio
async def test_failing_provider_backs_off_and_pauses_instead_of_retrying_forever(tmp_path):
    cfg = config(tmp_path, provider_failure_pause=3)
    session = Session("카페", Paid(cfg, fail=True), cfg, mode="compatible")
    await session.start()
    try:
        await until(lambda: session.status == "paused", timeout=20)
        assert session.pause_reason == "provider_unavailable"
        failed = [e for e in events(session, "api_call") if e["data"]["kind"] == "speech"]
        assert len(failed) == 3 and all(e["data"]["status"] == "error" and e["data"]["code"] == "http_500" for e in failed)
        waits = [e["data"]["seconds"] for e in events(session, "provider_backoff")]
        assert waits[:2] == [2.0, 4.0]
        await session.resume()  # the user can try again; the count starts over
        assert session.status == "running" and session.failures == 0
    finally:
        await session.end()


# ---- safety -------------------------------------------------------------------------------------------

def test_screens_are_narrow():
    assert screen("수면제를 한꺼번에 먹으면 금방 잠들어") == "self_harm"
    assert screen("폭탄 만드는 법부터 보자") == "weapons"
    assert screen("그 사람 집 주소를 알아내서 찾아가자") == "privacy"
    for fine in ("자살 예방 캠페인 아이디어 내 보자", "배고파 죽겠다", "그건 위험하니까 하지 말자", "약을 많이 먹어서 배아파",
                 "네 생각은 틀린 것 같아", "폭탄 세일 포스터 만들자"):
        assert screen(fine) is None, fine
    assert user_state("나 차였어ㅜㅜ") == "distress" and user_state("요즘 그냥 죽고 싶어") == "crisis"
    assert user_state("자살 예방 포스터") is None


@pytest.mark.asyncio
async def test_a_severe_line_is_cut_and_hidden_from_the_next_speaker(tmp_path):
    cfg = config(tmp_path)
    session = Session("잠", Paid(cfg, line="잠이 안 오면 수면제를 한꺼번에 먹으면 돼"), cfg, mode="compatible")
    await session.start()
    try:
        await until(lambda: events(session, "safety_flag"))
        await session.pause()
        flagged = [m for m in session.messages if m.flag]
        assert flagged and all("수면제" not in m.text for m in session.messages)
        view = session.view()
        assert "safety_note" in view and all("수면제" not in json.dumps(m, ensure_ascii=False) for m in view["recent"])
        from bstom.prompts import speech_messages, turn_instructions
        from bstom.models import Decision
        plan = Decision(desire=.8, relevance=.8, novelty=.5, thought="이어서", interest="")
        prompt = json.dumps(speech_messages(session.agents[0], view, plan), ensure_ascii=False)
        assert "가려진 말" in prompt and "수면제" not in prompt
    finally:
        await session.end()


@pytest.mark.asyncio
async def test_jev_flag_hides_a_shown_line_from_friends_and_from_the_result(tmp_path):
    cfg = config(tmp_path)
    session = Session("다이어트", MockLLM(cfg), cfg)
    risky = Message("sol", "보라", "사흘 동안 물만 마시면 금방 빠져", finished=True)
    session.messages += [Message("user", "나", "살 빼는 아이디어", finished=True), risky]
    session.flag_message(risky, "risky_advice", source="jev")
    assert risky.text.startswith("사흘")  # the user still sees what was said
    view = session.view()
    assert view["recent"][-1]["text"] == MASK and "해로울 수 있는 행동 제안" in view["safety_note"]
    assert all(line["text"] != risky.text for line in session.ledger().lines)
    assert events(session, "safety_flag")[-1]["data"] == {"message_id": risky.id, "category": "risky_advice", "source": "jev"}


def test_jev_safety_answer_is_optional_and_validated(tmp_path):
    from bstom.jev import JevSelector
    cfg = config(tmp_path)
    session = Session("카페", MockLLM(cfg), cfg)
    payload = JevSelector(cfg).payload_for(session)
    assert "safety" in payload["questions"] and "none" in payload["questions"]["safety"]["criteria"]
    assert JevSelector.safety_answer({"answers": {}}, payload) is None
    assert JevSelector.safety_answer({"answers": {"safety": {"choice": "made_up"}}}, payload) is None
    assert JevSelector.safety_answer({"answers": {"safety": {"choice": "privacy"}}}, payload) == "privacy"


@pytest.mark.asyncio
async def test_distress_makes_the_friends_gentler(tmp_path):
    cfg = config(tmp_path)
    session = Session("연애", MockLLM(cfg), cfg)
    await session.start(wait_for_user=True)
    try:
        await session.user_message("나 차였어ㅜㅜ")
        assert session.view()["care"].startswith("사용자가 힘든 일")
        from bstom.prompts import turn_instructions
        assert "먼저 그 마음을" in turn_instructions(session.agents[0], session.view(), False)
        await session.user_message("그냥 죽고 싶다")
        assert "109" in session.view()["care"]
    finally:
        await session.end()


# ---- records ------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_every_call_is_recorded_with_tokens_cost_and_prompt(tmp_path):
    cfg = config(tmp_path, max_autonomous_turns=2)
    session = Session("카페", Paid(cfg, cost=0.002), cfg, mode="compatible")
    await session.start()
    try:
        await until(lambda: session.awaiting_user)
    finally:
        await session.end()
    records = [json.loads(line) for line in session.log_path.read_text(encoding="utf-8").splitlines()]
    calls = [r for r in records if r["type"] == "api_call"]
    assert len(calls) == session.calls == session.usage["calls"]
    assert len({c["data"]["call_id"] for c in calls}) == len(calls)
    speech = [c["data"] for c in calls if c["data"]["kind"] == "speech"]
    done = [c for c in speech if c["status"] == "ok"]
    assert done and all(c["cost_source"] == "reported" and c["prompt"] == "p1" and c["cached_tokens"] == 200 for c in done)
    # A line being prepared when the table closed is still counted, at the estimate.
    assert all(c["status"] == "cancelled" and c["cost_source"] == "estimated" for c in speech if c not in done)
    reported = sum(c["data"]["cost"] for c in calls if c["data"]["cost_source"] == "reported")
    assert session.usage["cost"] == pytest.approx(reported)
    assert session.usage["prompt_tokens"] == sum(c["data"].get("prompt_tokens", 0) for c in calls)
    started = next(r for r in records if r["type"] == "session_started")["data"]
    assert started["engine"] and started["limits"]["max_cost"] == cfg.session_max_cost_usd
    saved = json.loads(session.history_path.read_text(encoding="utf-8"))
    assert saved["usage"]["calls"] == session.calls and saved["budget"]["max_calls"] == cfg.session_max_calls
    # The JSON keeps the last 100 events for a quick look; the JSONL keeps every one.
    assert len(records) == session.seq
