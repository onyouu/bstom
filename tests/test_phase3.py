"""Phase 3: QUIET and memory consolidation. Mock and stand-in providers only; no paid calls."""
import asyncio
import json

import pytest

from bstom.config import Settings
from bstom.consolidate import brief, consolidate, new_memory
from bstom.engine import Session
from bstom.models import Decision, Message
from bstom.outcome import Ledger
from bstom.thinking import IdeaBoard

NAMES = {"naru": "민트", "sol": "보라", "mio": "핑크", "user": "나"}


def cfg(tmp_path, **kwargs):
    base = dict(_env_file=None, data_dir=str(tmp_path), bstom_mode="mock", llm_api_key="", reevaluate_seconds=.05,
                speech_cooldown=0, turn_pause_seconds=0, turn_reading_chars_per_second=0, brainstorm_pause_seconds=.05,
                max_autonomous_turns=0)
    return Settings(**{**base, **kwargs})


def add(session, lines):
    for i, (who, text) in enumerate(lines):
        session.messages.append(Message(who, NAMES[who], text, finished=True, id=f"x{len(session.messages)}"))


STUCK = [("user", "판매 전략 알려줘"), ("naru", "숏폼 영상으로 보여주자."), ("sol", "영상에 박람회를 담자."),
         ("mio", "영상 끝에 링크를 달자."), ("naru", "영상을 또 찍자."), ("sol", "영상 하나 더."), ("mio", "영상이 답이야.")]


def stuck(tmp_path, drift="balanced", tries=2, **kwargs):
    s = Session("테이블", None, cfg(tmp_path, **kwargs), conversation_style="focused", drift=drift)
    add(s, STUCK)
    s.jev_flow, s.decision_source = "repeating", "jev"
    n = len(s.messages)
    s.redirects = [n - 6, n - 4, n - 2][-tries:] if tries else []
    return s


# ------------------------------------------------------------------ when a table goes quiet


def test_a_stuck_table_goes_quiet_only_after_its_modes_tries(tmp_path):
    assert stuck(tmp_path).saturated() == "saturated"
    assert stuck(tmp_path, tries=1).saturated() is None          # one try is not enough for balanced
    assert stuck(tmp_path, drift="wild").saturated() is None     # wild gets a third try
    assert stuck(tmp_path, drift="wild", tries=3).saturated() == "saturated"
    moving = stuck(tmp_path)
    moving.jev_flow = "progressing"
    assert moving.saturated() is None                            # a long but moving table goes on


def test_a_jev_error_is_never_read_as_the_table_running_dry(tmp_path):
    s = stuck(tmp_path)
    s.decision_source = "rules"
    assert s.saturated() is None and s.rest_reason() is None


def test_an_unanswered_user_line_is_never_left_for_quiet(tmp_path):
    s = stuck(tmp_path)
    add(s, [("user", "다른 건?")])
    assert s.saturated() is None and s.rest_reason() is None


def test_the_line_count_is_a_backstop_not_the_end_of_a_moving_table(tmp_path):
    s = stuck(tmp_path, max_autonomous_turns=10)
    s.status = "running"
    s.jev_flow, s.autonomous_turns = "progressing", 10
    assert not s.idle_for_user() and s.phase == "active"          # moving: goes on past the limit
    s.autonomous_turns = 20
    assert s.idle_for_user() and s.phase == "quiet" and s.quiet_reason == "concluded" and s.concluded == "long"
    plain = stuck(tmp_path, max_autonomous_turns=10, natural_end=False)
    plain.status, plain.jev_flow, plain.autonomous_turns = "running", "progressing", 20
    assert plain.idle_for_user() and plain.quiet_reason == "long_run"   # without the natural ending: a plain quiet
    off = stuck(tmp_path, max_autonomous_turns=10, quiet=False)
    off.jev_flow, off.autonomous_turns = "progressing", 10
    assert off.idle_for_user()                                    # Phase 2 rule: the fixed limit


def test_quiet_is_not_paused_and_keeps_everything(tmp_path):
    s = stuck(tmp_path)
    s.status = "running"
    s.rest("saturated")
    assert s.status == "running" and s.pause_reason is None and s.awaiting_user
    assert s.phase == "quiet" and s.quiet_reason == "saturated"
    phases = [e["data"]["phase"] for e in s.events if e["type"] == "table_phase"]
    assert phases == ["consolidating", "quiet"]
    snap = s.snapshot()
    assert snap["phase"] == "quiet" and snap["memory"]["version"] == 1 and len(snap["messages"]) == len(STUCK)


class Counting:
    def __init__(self):
        self.decisions = self.speeches = 0

    async def decide_all(self, session):
        self.decisions += 1
        return {a.id: Decision(desire=.8 if a.id == "naru" else .3, relevance=.6, novelty=.5,
                               thought="말하기" if a.id == "naru" else "", interest="") for a in session.agents}

    async def stream(self, agent, view, decision, session):
        self.speeches += 1
        yield "말"


@pytest.mark.asyncio
async def test_a_quiet_table_makes_no_calls_however_long_it_stays_quiet(tmp_path):
    provider = Counting()
    s = Session("테이블", provider, cfg(tmp_path), conversation_style="focused")
    add(s, STUCK)
    n = len(s.messages)
    s.jev_flow, s.decision_source, s.redirects = "repeating", "jev", [n - 6, n - 3]
    await s.start()
    try:
        async def quiet():
            while s.phase != "quiet":
                await asyncio.sleep(.02)
        await asyncio.wait_for(quiet(), 3)
        calls = (provider.decisions, provider.speeches)
        await asyncio.sleep(1.5)
        assert (provider.decisions, provider.speeches) == calls and calls[1] == 0
        assert s.status == "running"
        # a user line brings it back in the same table, with its memory
        await s.user_message("영상 말고 다른 건?")
        async def spoke():
            while not any(m.speaker != "user" for m in s.messages[n + 1:]):
                await asyncio.sleep(.02)
        await asyncio.wait_for(spoke(), 3)
        left = [e for e in s.events if e["type"] == "quiet_left"]
        assert left and left[0]["data"]["cause"] == "user_message"
    finally:
        await s.end("test")


@pytest.mark.asyncio
async def test_continue_brings_a_quiet_table_back_with_fresh_tries(tmp_path):
    s = stuck(tmp_path)
    s.status = "running"
    s.rest("saturated")
    await s.continue_conversation()
    assert s.phase == "active" and not s.awaiting_user and s.redirects == []
    assert s.view().get("memory")  # the next lines read what the table kept


# ------------------------------------------------------------------ memory


LONG = [("user", "예산은 10만 원이야. 동아리 홍보 방법 찾아줘"),
        ("naru", "학교 정문 앞에서 아침마다 동아리 소개 전단지를 나눠 주자."),
        ("sol", "근데 전단지는 받자마자 버려서 아무도 안 볼걸. 위험해."),
        ("mio", "만약 신입생이 낯설어서 안 오는 거라면 체험 부스가 원인을 푸는 거 아닐까?"),
        ("naru", "점심시간 체험 부스에서 동아리 소개 전단지 대신 스티커를 주자."),
        ("user", "체험 부스 그걸로 하자"),
        ("user", "예산은 20만 원으로 늘었어")]


def memory_of(lines, memory=None, agents=None):
    rows = [{"id": f"m{i}", "speaker": s, "name": NAMES[s], "text": t} for i, (s, t) in enumerate(lines)]
    ledger = Ledger(rows, topic="동아리 홍보")
    board = IdeaBoard("동아리 홍보").sync(ledger.lines)
    from bstom.characters import make_agents
    return consolidate(memory or new_memory(), ledger, board, agents or make_agents())


def test_memory_keeps_conditions_with_their_source_and_marks_a_replaced_one(tmp_path):
    first, _ = memory_of(LONG[:5])
    assert [c["label"] for c in first["conditions"]] == ["한 번에 10만원 이내"] and first["conditions"][0]["source"] == "T1"
    second, report = memory_of(LONG, first)
    status = {c["label"]: c["status"] for c in second["conditions"]}
    assert status == {"한 번에 10만원 이내": "replaced", "한 번에 20만원 이내": "active"}
    assert report["from_turn"] == 6 and report["new_lines"] == 2  # only the lines since the last run
    assert brief(second)["conditions"] == ["한 번에 20만원 이내"]


def test_memory_keeps_disagreement_and_never_turns_a_guess_into_a_fact(tmp_path):
    memory, _ = memory_of(LONG)
    ideas = list(memory["ideas"].values())
    assert any(e["objectors"] for e in ideas)                    # the objection to flyers is kept
    hyp = [e for e in ideas if e["speaker"] == "mio"]
    assert hyp and all(e["claim"] == "hypothesis" for e in hyp)  # "만약 …아닐까?" stays a hypothesis
    assert memory["user"]["adopted"]                             # what the user chose is kept
    assert all(e.get("source") for e in ideas)                   # every idea points at its line


def test_memory_is_incremental_and_does_not_pile_up(tmp_path):
    memory, _ = memory_of(LONG)
    again, report = memory_of(LONG, memory)
    assert report == {"skipped": "no_change", "through": len(LONG)} and again is memory
    longer = LONG + [("sol", "체험 부스는 점심시간 20분만 열자.")]
    more, _ = memory_of(longer, memory)
    assert len(more["conditions"]) == len(memory["conditions"])
    assert len(more["user"]["adopted"]) == len(memory["user"]["adopted"])
    assert more["version"] == memory["version"] + 1


def test_adopted_ideas_survive_any_number_of_new_ideas():
    lines = LONG[:6] + [("naru" if i % 2 else "sol", f"새로운 홍보 아이디어 {i}번: 운동장 {i}구역에서 공연을 열자") for i in range(40)]
    memory = None
    for end in range(8, len(lines) + 1, 5):
        memory, _ = memory_of(lines[:end], memory)
    assert memory["user"]["adopted"] and any(e["status"] == "adopted" for e in memory["ideas"].values())
    assert len(memory["ideas"]) <= 20 + sum(e["status"] != "open" or bool(e["objectors"]) for e in memory["ideas"].values())


def test_consolidation_never_changes_who_a_friend_is(tmp_path):
    s = Session("동아리 홍보", None, cfg(tmp_path), conversation_style="focused")
    add(s, LONG)
    outlooks = [dict(a.outlook) for a in s.agents]
    s.status = "running"
    s.rest("saturated")
    assert [a.outlook for a in s.agents] == outlooks
    assert any(a.memory for a in s.agents)  # each friend's own notes, in the field JEV and the speaker read
    assert "outlook" not in json.dumps(s.memory_state["agents"])


def test_a_user_asking_to_revisit_is_not_told_it_is_worn_out():
    memory = new_memory()
    memory.update(version=1, explored=["숏폼 영상으로 보여주자"])
    assert brief(memory)["worn_out"] == ["숏폼 영상으로 보여주자"]
    assert "worn_out" not in brief(memory, "숏폼 영상 다시 보자")


def test_flagged_lines_never_reach_memory(tmp_path):
    s = Session("테이블", None, cfg(tmp_path), conversation_style="focused")
    add(s, LONG[:5])
    s.messages[2].flag = "harm"
    s.status = "running"
    s.rest("saturated")
    assert "전단지는 받자마자" not in json.dumps(s.memory_state, ensure_ascii=False)


# ------------------------------------------------------------------ optional model pass


class Remembers:
    def __init__(self, reply=None, delay=0, fail=False):
        self.reply, self.delay, self.fail, self.calls = reply, delay, fail, 0

    async def complete(self, messages, session, kind="result", max_tokens=None):
        self.calls += 1
        await asyncio.sleep(self.delay)
        if self.fail:
            raise RuntimeError("down")
        return json.dumps(self.reply)


def model_table(tmp_path, provider):
    s = Session("동아리 홍보", provider, cfg(tmp_path, memory_consolidation="model", memory_model_min_lines=4, memory_model_when="quiet"),
                conversation_style="focused")
    add(s, LONG)
    s.status = "running"
    return s


@pytest.mark.asyncio
async def test_model_notes_need_real_sources_and_run_once_per_span(tmp_path):
    reply = {"notes": [{"text": "전단지보다 체험이 낫다는 쪽과 반대가 갈림", "type": "disagreement", "sources": ["x2", "x4"]},
                       {"text": "근거 없는 결론", "type": "finding", "sources": ["nope"]}],
             "agents": {"sol": [{"text": "전단지에 회의적", "sources": ["x2"]}], "stranger": [{"text": "x", "sources": ["x2"]}]}}
    provider = Remembers(reply)
    s = model_table(tmp_path, provider)
    s.rest("saturated")
    assert s.phase == "consolidating"
    await asyncio.wait_for(s.consolidation_task, 2) if s.consolidation_task else None
    assert s.phase == "quiet" and provider.calls == 1
    notes = s.memory_state["notes"]
    assert [n["text"] for n in notes] == ["전단지보다 체험이 낫다는 쪽과 반대가 갈림"]
    assert s.memory_state["agents"]["sol"]["model_notes"] == ["전단지에 회의적"] and "stranger" not in s.memory_state["agents"]
    s.awaiting_user = False
    s.rest("saturated")  # quiet again with no new lines: no second paid pass
    assert provider.calls == 1 and s.phase == "quiet"


@pytest.mark.asyncio
async def test_a_user_line_during_the_model_pass_wins(tmp_path):
    provider = Remembers({"notes": [{"text": "늦은 결과", "type": "finding", "sources": ["x1"]}]}, delay=.5)
    s = model_table(tmp_path, provider)
    s.rest("saturated")
    task = s.consolidation_task
    await asyncio.sleep(.05)
    s.leave_quiet("user_message")
    with pytest.raises(asyncio.CancelledError):
        await task
    assert s.phase == "active" and not s.memory_state["notes"]
    assert [e["data"]["status"] for e in s.events if e["type"] == "memory_model"] == ["cancelled"]


@pytest.mark.asyncio
async def test_a_failed_model_pass_keeps_the_local_memory_and_does_not_retry(tmp_path):
    provider = Remembers(fail=True)
    s = model_table(tmp_path, provider)
    s.rest("saturated")
    local = json.dumps({k: v for k, v in s.memory_state.items() if k != "model_through"}, sort_keys=True)
    await asyncio.wait_for(s.consolidation_task, 2)
    assert s.phase == "quiet" and s.memory_state["version"] == 1
    assert json.dumps({k: v for k, v in s.memory_state.items() if k != "model_through"}, sort_keys=True) == local
    s.awaiting_user = False
    s.rest("saturated")
    assert provider.calls == 1


def test_no_model_pass_when_the_budget_is_spent(tmp_path):
    s = model_table(tmp_path, Remembers({}))
    s.hard_limit = "cost_budget"
    s.rest("saturated")
    assert s.consolidation_task is None and s.phase == "quiet"


@pytest.mark.asyncio
async def test_pausing_during_the_model_pass_drops_it(tmp_path):
    provider = Remembers({"notes": []}, delay=.5)
    s = model_table(tmp_path, provider)
    s.rest("saturated")
    task = s.consolidation_task
    await s.pause()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert s.status == "paused" and s.memory_state["version"] == 1
