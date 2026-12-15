"""Phase 4: lean speech context, short JEV ids, adaptive prefetch, unused-speech accounting, memory pass timing.
Local and stand-in providers only; no paid calls."""
import asyncio
import json
import re
import time

import pytest

from bstom.config import Settings
from bstom.engine import Session
from bstom.jev import JevSelector
from bstom.models import Decision, Message
from bstom.prompts import memory_hints, speech_messages

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
NAMES = {"naru": "민트", "sol": "보라", "mio": "핑크", "user": "나"}


def cfg(tmp_path, **kwargs):
    base = dict(_env_file=None, data_dir=str(tmp_path), jev_api_key="fake", reevaluate_seconds=.05, speech_cooldown=0,
                turn_pause_seconds=0, turn_reading_chars_per_second=0, brainstorm_pause_seconds=.05, max_autonomous_turns=0)
    return Settings(**{**base, **kwargs})


def table(tmp_path, lines, **kwargs):
    s = Session("동아리 홍보", None, cfg(tmp_path, **kwargs), conversation_style="focused")
    for who, text in lines:
        s.messages.append(Message(who, NAMES[who], text, finished=True))
    return s


LINES = [("user", "예산은 10만 원이야. 동아리 홍보 방법 찾아줘"), ("naru", "정문 앞에서 전단지를 나눠 주자."),
         ("sol", "전단지는 받자마자 버려서 아무도 안 볼걸."), ("user", "신입생은 낯을 많이 가려"),
         *[("mio" if i % 2 else "naru", f"체험 부스 아이디어 {i}번: 점심시간에 작게 열자") for i in range(8)]]


def prompt(s, agent=None, reply_to=None):
    agent = agent or s.agents[0]
    plan = Decision(desire=.9, relevance=.9, novelty=.5, thought="생각", interest="", reply_to=reply_to or s.messages[-1].id)
    return speech_messages(agent, s.view(), plan)


def test_lean_prompt_moves_traits_to_the_cached_prefix_and_keeps_what_is_not_shown_elsewhere(tmp_path):
    s = table(tmp_path, LINES)
    messages = prompt(s)
    system, context = messages[0]["content"], json.loads(messages[1]["content"])
    for agent in s.agents:  # every friend's traits, in the part that is the same for every line of the table
        assert agent.name in system and agent.outlook["text"] in system and agent.persona in system
    assert not {"personality", "outlook", "speaking_as", "recent_message_ids"} & set(context)
    assert context["response_target"] == {"id": context["response_target"]["id"]}  # its text is in the chat below
    # Lines that dropped out of the chat keep their text; the user's request and condition are still there.
    texts = json.dumps(context, ensure_ascii=False)
    assert "전단지는 받자마자" in texts and "예산은 10만 원" in texts
    assert all(m["text"] != "(아래 채팅에 있음)" for m in context.get("dialogue", {}).get("sources", []))
    full = table(tmp_path, LINES, speech_context="full")
    lean_dynamic = sum(len(m["content"]) for m in messages[1:])
    full_dynamic = sum(len(m["content"]) for m in prompt(full)[1:])
    assert lean_dynamic < full_dynamic * .85


def test_the_cached_prefix_is_identical_for_every_friend_and_turn_of_a_table(tmp_path):
    s = table(tmp_path, LINES)
    first = {prompt(s, agent)[0]["content"] for agent in s.agents}
    s.messages.append(Message("sol", "보라", "새로운 말 하나 더", finished=True))
    later = {prompt(s, agent)[0]["content"] for agent in s.agents}
    assert len(first) == 1 and first == later
    assert not UUID.search(first.pop())  # nothing per-line (ids, times) inside the cached part


def test_a_user_question_shown_nowhere_else_is_kept(tmp_path):
    s = table(tmp_path, [("user", "처음 질문은 이거야"), *[("naru", f"줄 {i}") for i in range(10)], ("user", "근데 비용은 얼마나 들어?"),
                         ("sol", "글쎄")])
    context = json.loads(prompt(s)[1]["content"])
    assert "처음 질문은 이거야" in json.dumps(context, ensure_ascii=False)


def test_jev_request_uses_short_ids_and_answers_map_back(tmp_path):
    s = table(tmp_path, LINES)
    selector = JevSelector(s.settings)
    payload = selector.payload_for(s)
    assert not UUID.search(json.dumps(payload))
    target = s.messages[2]
    short = selector.short_ref(s, target.id)
    assert short in payload["questions"]["naru_reply_to"]["criteria"]

    def answers(choice):
        out = {}
        for key, q in payload["questions"].items():
            if q["type"] == "score":
                out[key] = {"score": 3}
            elif q["type"] == "noul":
                out[key] = {"noul": 0}
            else:
                pick = ("naru" if key == "speaker" else "answer" if key == "contribution" else choice if key.endswith("_reply_to")
                        else "none" if key == "keep_in_view" else next(iter(q["criteria"])))
                out[key] = {"choice": pick, "confidence": .9}
        return {"answers": out}
    for choice in (short, target.id):  # the short id, or the full one quoted back
        plans, selected, _ = selector.parse(answers(choice), s, payload)
        assert selected == "naru" and plans["naru"].reply_to == target.id
    off = JevSelector(cfg(tmp_path, jev_short_ids=False)).payload_for(s)
    assert UUID.search(json.dumps(off))


def test_prefetch_waits_only_when_the_user_is_likely_to_cut_in(tmp_path):
    s = table(tmp_path, [("naru", "혼자 말하는 중")])
    assert s.prefetch_hold(10) == 0  # nobody has spoken: the line is asked for at once, as before
    s.messages.append(Message("user", "나", "방금 한 말", finished=True))
    assert s.prefetch_hold(10) == pytest.approx(6.0)  # no speed measured yet: asks 4 s ahead
    s.speech_ms = [1000, 1200, 1400]
    assert s.prefetch_hold(10) == pytest.approx(10 - (1.2 * 1.5 + .8))
    assert s.prefetch_hold(2) == 0
    s.messages[-1].timestamp = time.time() - 600
    assert s.prefetch_hold(10) == 0  # the user spoke long ago: a watcher, so prefetch as before
    s.user_typing_until = time.monotonic() + 5  # typing right now
    assert s.prefetch_hold(10) > 0
    off = table(tmp_path, [("user", "방금")], adaptive_prefetch=False)
    assert off.prefetch_hold(10) == 0


class Slow:
    """A speech provider that bills its call and is slow enough to be cut off by the user."""
    def __init__(self):
        self.started = 0

    async def decide_all(self, session):
        return {a.id: Decision(desire=.9 if a.id == "naru" else .1, relevance=.9, novelty=.5,
                               thought="말" if a.id == "naru" else "", interest="") for a in session.agents}

    async def stream(self, agent, view, decision, session):
        record = session.open_call("speech", "stub")
        record.usage = {"cost": 0.002}
        self.started += 1
        status = "ok"
        try:
            await asyncio.sleep(5)
            yield "늦은 말"
        except BaseException:
            status = "cancelled"
            raise
        finally:
            session.close_call(record, status)


@pytest.mark.asyncio
async def test_speech_cut_off_before_it_shows_is_counted_as_unused(tmp_path):
    provider = Slow()
    s = Session("테이블", provider, cfg(tmp_path, adaptive_prefetch=False), conversation_style="focused")
    s.messages.append(Message("sol", "보라", "먼저 한 말", finished=True))
    await s.start()
    try:
        async with asyncio.timeout(3):
            while not provider.started:
                await asyncio.sleep(.02)
        await s.user_message("잠깐 내 말 먼저")
        unused = s.usage["unused"]
        assert unused["calls"] == 1 and unused["cost"] == pytest.approx(.002)
        assert any(e["type"] == "speech_unused" for e in s.events)
    finally:
        await s.end("test")


@pytest.mark.asyncio
async def test_the_paid_memory_pass_waits_for_the_user_to_come_back(tmp_path):
    class Notes:
        calls = 0

        async def complete(self, messages, session, kind="result", max_tokens=None):
            Notes.calls += 1
            return json.dumps({"notes": []})
    s = Session("테이블", Notes(), cfg(tmp_path, memory_consolidation="model", memory_model_min_lines=4), conversation_style="focused")
    for who, text in LINES:
        s.messages.append(Message(who, NAMES[who], text, finished=True))
    s.status = "running"
    s.rest("saturated")
    assert s.consolidation_task is None and s.phase == "quiet" and Notes.calls == 0  # left quiet: nothing paid
    s.leave_quiet("user_message")
    assert s.consolidation_task is not None
    await asyncio.wait_for(s.consolidation_task, 2)
    assert Notes.calls == 1


def test_memory_does_not_repeat_conditions_the_turn_already_lists():
    memory = {"conditions": ["한 번에 10만원 이내"], "ideas": []}
    assert any("10만원" in line for line in memory_hints(memory))
    assert not any("10만원" in line for line in memory_hints(memory, ["한 번에 10만원 이내 (T1)"]))


def test_the_log_says_which_policies_a_table_ran_with(tmp_path):
    s = table(tmp_path, [])
    assert s.optimizations() == {"thinking_engine": True, "quiet": True, "memory": "local", "memory_model_when": "resume",
                                 "speech_context": "lean", "jev_short_ids": True, "adaptive_prefetch": True}
