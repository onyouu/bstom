"""v21: request memory, result assembly and explicit-condition checks.

Fixtures are real v20 lines; the expectations are about the requirement (condition holds,
numbers add up, an assumption is not shown as fact), never a fixed answer string.
"""
import asyncio
import json
import unicodedata
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bstom.config import Settings
from bstom.engine import Session
from bstom.llm import ProviderError
from bstom.models import Decision, Request
from bstom.outcome import (Ledger, check_allocation, check_text, extract_constraints, extract_deliverables,
                           fallback_outcome, finish_outcome, parse_result, task_view, unsupported)

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "v20_sessions.json").read_text(encoding="utf-8"))["sessions"]


def ledger(sid, upto=40):
    return Ledger(FIXTURE[sid][:upto])


# ---------------------------------------------------------------- BST-202: forbidden syllable, exact count

def test_forbidden_syllable_is_checked_by_syllable_not_by_resemblance():
    rule = ledger("BST-202").constraints
    forbidden = next(c for c in rule if c["kind"] == "forbidden_syllable")
    assert forbidden["value"] == "가"
    caught = check_text(forbidden, "닫히는 문 틈으로 삼킨 숨소리가 서늘하게 흩어졌다.")
    assert caught["outcome"] == "fail" and "숨소리가" in caught["evidence"]
    # '각' is a different syllable from '가'; '차갑다' has no '가' either, but '차가운' does.
    assert check_text(forbidden, "다음 열차 시각표만 노려보는 눈빛으로 닫았다.")["outcome"] == "pass"
    assert check_text(forbidden, "차갑다.")["outcome"] == "pass"
    assert check_text(forbidden, "차가운 유리창을 두드렸다.")["outcome"] == "fail"
    # Decomposed input is normalized before comparison.
    assert check_text(forbidden, unicodedata.normalize("NFD", "숨소리가 흩어졌다."))["outcome"] == "fail"
    # Talk about the rule is not the work: a quoted mention is skipped only in conversational mode.
    assert check_text(forbidden, "이러면 '가' 없이 셋째 문장 되지?", mentions=True)["outcome"] == "pass"
    assert check_text(forbidden, "이러면 '가' 없이 셋째 문장 되지?")["outcome"] == "fail"


def test_first_five_lines_already_met_both_conditions():
    rules = ledger("BST-202").constraints
    piece = "\n".join(line["text"] for line in FIXTURE["BST-202"][1:6])
    results = {c["kind"]: check_text(c, piece)["outcome"] for c in rules}
    assert results == {"forbidden_syllable": "pass", "sentence_count": "pass"}
    assert check_text(next(c for c in rules if c["kind"] == "sentence_count"), piece + "\n한 줄 더.")["outcome"] == "fail"


def test_per_turn_count_is_not_mistaken_for_the_piece_length():
    found = extract_constraints("서로 한 문장씩 이어 쓰되 전체는 다섯 문장으로 써 보자.")
    assert [c["value"] for c in found if c["kind"] == "sentence_count"] == [5]


# ---------------------------------------------------------------- BST-089: capacity and what is left

def test_allocation_totals_and_untransmitted_amount():
    capacity = next(c for c in ledger("BST-089").constraints if c["kind"] == "capacity")
    assert capacity["value"] == 10 and {i["key"]: i["size"] for i in capacity["items"]} == {"편지": 2, "사진": 7, "지도": 4}
    early = ledger("BST-089").lines[1]
    assert early["allocation"] == {"지도": 4, "편지": 2, "사진": 4}
    assert early["allocation_check"]["outcome"] == "pass" and early["allocation_check"]["remaining"]["사진"] == 3
    assert check_allocation(capacity, {"사진": 7, "지도": 4, "편지": 2})["outcome"] == "fail"  # 13칸
    # A different plan that fits the original quantities is also valid.
    other = check_allocation(capacity, {"편지": 2, "사진": 7, "지도": 1})
    assert other["outcome"] == "pass" and other["remaining"] == {"편지": 0, "사진": 0, "지도": 3}


def test_early_plan_and_its_objection_stay_visible_after_they_scroll_out():
    view = task_view(ledger("BST-089", upto=40))
    early = next(i for i in view["earlier_ideas"] if i["turn"] == "T2")
    assert "10/10칸" in early["check"] and "사진 3칸" in early["check"]
    assert any(c.startswith("T3 민트") for c in early["challenged_by"])
    for cut in (10, 20, 30):
        assert any(i["turn"] == "T2" for i in task_view(ledger("BST-089", upto=cut))["earlier_ideas"])


# ---------------------------------------------------------------- BST-022: assumption vs fact

def test_deadline_time_without_source_is_an_assumption():
    request = FIXTURE["BST-022"][0]["text"]
    flagged = unsupported("화면엔 '금요일 18시 마감 유력, 월요일은 확인 중'으로 띄우자.", [request])
    assert [f["value"] for f in flagged] == ["18시"]  # 금요일·월요일 come from the input
    assert any(u["value"] == "18시" and u["turn"] == "T28" for u in ledger("BST-022").unverified())


def test_result_that_states_the_time_as_fact_is_flagged_and_the_safe_advice_is_not():
    l = ledger("BST-022")
    bad = finish_outcome(l, json.dumps({"deliverable": "마감은 금요일 18시예요.", "status": "complete"}))
    assert any(c["constraint"] == "근거 없는 구체 수치" and "18시" in c["evidence"] and "T28" in c["evidence"]
               for c in bad["checks"])
    good = finish_outcome(l, json.dumps({"deliverable": "공고 원문에는 금요일, 검색 요약에는 월요일이라고 적혀 있어요. "
                                                        "정확한 마감 시각은 아직 확인 중이에요. 지금은 더 이른 금요일에 맞춰 준비하는 편이 안전해요.",
                                         "status": "partial", "to_verify": ["회차·공고번호·정정 공지 대조"]}))
    assert not [c for c in good["checks"] if c["outcome"] != "pass"]
    assert "확인이 필요해요" in good["text"]


# ---------------------------------------------------------------- BST-031 / BST-284: interplay and requested form

def test_three_friends_changing_one_idea_is_kept_as_a_chain():
    chains = ledger("BST-031").chains()
    chain = next(c for c in chains if c["turns"][:3] == [26, 27, 28])
    assert chain["speakers"][:3] == ["보라", "민트", "핑크"] and chain["relations"][:2] == ["revise", "extend"]


def test_requested_letter_and_two_sided_conditions_are_tracked_and_not_faked():
    l = ledger("BST-284")
    assert {"편지 전문", "선택지별 조건"} <= set(l.deliverables["items"])
    fallback = fallback_outcome(l, "message_budget")
    assert "아직 정리된 완성본은 없어요" in fallback["text"] and fallback["source"] == "ledger"


def test_explore_request_is_not_forced_into_a_decision():
    assert extract_deliverables("주말에 할 일을 자유롭게 상상해 보자.")["mode"] == "explore"
    assert extract_deliverables("새 종목을 한 자리만 고른다면 무엇을 고를지 정해 보자.")["mode"] == "decide"


def test_no_branching_on_topic_ids():
    source = (Path(__file__).parents[1] / "bstom" / "outcome.py").read_text(encoding="utf-8")
    assert "BST-" not in source


# ---------------------------------------------------------------- engine paths: limit, user stop, failure, cap

def config(tmp_path, **kwargs):
    return Settings(_env_file=None, data_dir=str(tmp_path), bstom_mode="mock", llm_api_key="",
                    **{"reevaluate_seconds": 0.12, "speech_cooldown": 0, "mock_chunk_delay": 0.001,
                       "turn_pause_seconds": 0, "turn_reading_chars_per_second": 0, "max_autonomous_turns": 0,
                       "brainstorm_pause_seconds": 0.05, **kwargs})


class Writer:
    """Speech is never requested in these tests; `complete` stands in for the result call."""

    def __init__(self, reply=None, fail=False):
        self.reply, self.fail, self.calls = reply, fail, []

    async def decide(self, agent, view, session):
        return Decision(desire=0.1, relevance=0.1, novelty=0.1, thought="", interest="")

    async def stream(self, agent, view, decision, session):
        if False:
            yield ""

    async def complete(self, messages, session, kind="result", max_tokens=None):
        self.calls.append(json.loads(messages[1]["content"]))
        if self.fail:
            raise ProviderError("network_error", 0)
        session.calls += 1
        return self.reply


def seeded(tmp_path, provider, sid="BST-089", **kwargs):
    session = Session("행성 간 우편함", provider, config(tmp_path, **kwargs), conversation_style="focused")
    from bstom.models import Message
    for line in FIXTURE[sid]:
        session.messages.append(Message(line["speaker"], line["name"], line["text"], finished=True))
    return session


ALLOCATION = json.dumps({"deliverable": "이번 연결: 지도 4칸, 편지 2칸, 사진 4칸.\n다음 연결: 남은 사진 3칸을 먼저.",
                         "status": "complete", "basis": [{"turns": [2, 3], "note": "T2 배분과 T3 반론"}]}, ensure_ascii=False)


@pytest.mark.asyncio
async def test_limit_end_keeps_ledger_then_assembles_once(tmp_path):
    provider = Writer(ALLOCATION)
    session = seeded(tmp_path, provider)
    session.status = "running"
    await session.end("message_budget")
    assert session.outcome["source"] in ("ledger", "model")  # something is kept immediately
    await asyncio.wait_for(session.outcome_task, 2)
    outcome = session.outcome
    assert outcome["source"] == "model" and outcome["upto_turn"] == 40
    capacity = next(c for c in outcome["checks"] if c["constraint"].startswith("한 번에 10칸"))
    assert capacity["outcome"] == "pass" and "사진 3칸" in capacity["evidence"]
    sent = provider.calls[0]
    assert "T2 보라" in sent["dialogue"] and sent["checks"]["allocations"][0]["turn"] == "T2"
    assert await session.assemble_result() is outcome and len(provider.calls) == 1  # cached until a new line
    saved = json.loads(session.history_path.read_text(encoding="utf-8"))
    assert saved["outcome"]["source"] == "model" and saved["end_reason"] == "message_budget"


@pytest.mark.asyncio
async def test_user_stop_with_a_local_summary_generates_nothing_more(tmp_path):
    provider = Writer(ALLOCATION)
    session = seeded(tmp_path, provider, end_summary="local")
    session.status = "running"
    before = len(session.messages)
    await session.end("user")
    await asyncio.sleep(0.05)
    assert provider.calls == [] and session.outcome_task is None and len(session.messages) == before
    assert session.outcome["source"] == "ledger" and "보라:" in session.outcome["text"]
    assert session.outcome["insights"]                       # the shape of the talk, read without a model


INSIGHTFUL = json.dumps({"deliverable": "이번 연결: 지도 4칸, 편지 2칸, 사진 4칸.", "status": "complete",
                         "insights": ["결국 시한이 있는 것부터 보내는 게 핵심이었다", "  ", "사진은 나눠 보내도 가치가 남는다"]},
                        ensure_ascii=False)


@pytest.mark.asyncio
async def test_user_stop_sums_up_with_insights_and_adds_no_dialogue(tmp_path):
    provider = Writer(INSIGHTFUL)
    session = seeded(tmp_path, provider)
    session.status = "running"
    before = len(session.messages)
    await session.end("user")
    await session.outcome_task
    assert len(provider.calls) == 1 and len(session.messages) == before
    assert session.outcome["insights"] == ["결국 시한이 있는 것부터 보내는 게 핵심이었다", "사진은 나눠 보내도 가치가 남는다"]
    assert "인사이트\n· " in session.outcome["text"]
    await session.end("user")                                # ending again: nothing more
    assert len(provider.calls) == 1


@pytest.mark.asyncio
async def test_ending_right_after_a_concluded_round_keeps_its_summary(tmp_path):
    provider = Writer(INSIGHTFUL)
    session = seeded(tmp_path, provider)
    session.status = "running"
    await session.assemble_result()                          # the concluded round's summary
    await session.end("user")
    assert len(provider.calls) == 1 and session.outcome["source"] == "model" and session.outcome_task is None


@pytest.mark.asyncio
async def test_failed_result_call_falls_back_without_hiding_it(tmp_path):
    session = seeded(tmp_path, Writer(fail=True))
    outcome = await session.assemble_result()
    assert outcome["source"] == "ledger" and "만들지 못해" in outcome["text"]


@pytest.mark.asyncio
async def test_capped_line_finishes_its_sentence_instead_of_ellipsis(tmp_path, monkeypatch):
    import bstom.engine as engine

    def short_shape(*args, **kwargs):
        return {"shape": "quip", "move": "build", "length": "", "cap": 45, "move_hint": "", "anchor": None, "avoid": []}

    class Long(Writer):
        async def stream(self, agent, view, decision, session):
            for piece in ["창고 가게가 아침마다 ", "채운 통 세 개를 역 앞으로 ", "보내는 구간만 첫 주에 ", "시험해 보자. 그리고 다음엔 ", "또 다른 이야기를"]:
                yield piece

    monkeypatch.setattr(engine, "turn_shape", short_shape)
    for finish, expected in ((True, "시험해 보자."), (False, "…")):
        session = Session("세제", Long(), config(tmp_path, speech_finish_sentence=finish))
        session.status = "running"
        agent = session.agents[0]
        message = engine.Message(agent.id, agent.name)
        await session.speak(Request(agent, Decision(desire=1, relevance=1, novelty=1, thought="x", interest="x"), 0, 0), message)
        assert message.text.endswith(expected) and len(message.text) <= 120


def test_result_route_is_not_shadowed_by_controls(tmp_path, monkeypatch):
    from bstom.app import app, settings
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    with TestClient(app) as client:
        session_id = client.post("/api/sessions", json={"topic": "용량은 10칸인데 편지 2칸, 사진 7칸이 있다", "mode": "mock"}).json()["id"]
        client.post(f"/api/sessions/{session_id}/message", json={"text": "용량은 10칸인데 편지 2칸, 사진 7칸이 있다. 원칙을 정해 보자."})
        result = client.post(f"/api/sessions/{session_id}/result")
        assert result.status_code == 200 and result.json()["source"] == "ledger"
        client.post(f"/api/sessions/{session_id}/end")
        assert client.get(f"/api/sessions/{session_id}").json()["outcome"]["end_reason"] == "user"


def test_link_or_reaction_does_not_replace_the_users_request():
    lines = [{"speaker": "user", "name": "나", "text": "나는 앱과 게임을 만들고있어. 어떻게 홍보하는게 좋을까?"},
             {"speaker": "sol", "name": "보라", "text": "짧은 플레이 영상부터 올려 봐."},
             {"speaker": "user", "name": "나", "text": "https://www.example.com"},
             {"speaker": "user", "name": "나", "text": "ㅇㅈ?"}]
    ledger = Ledger(lines)
    assert ledger.request.startswith("나는 앱과 게임을")
    # Saying what you are making is not asking for it to be made.
    assert ledger.deliverables["items"] == []
    assert Ledger(lines + [{"speaker": "user", "name": "나", "text": "사이트 분석해줄래?"}]).request == "사이트 분석해줄래?"
    assert extract_deliverables("게임을 만들고 싶어")["items"] == ["게임"]


def test_summary_text_has_no_markdown_emoji_or_turn_numbers():
    from bstom.outcome import parse_result, plain
    raw = json.dumps({"deliverable": "## 결론\n**사진관**이 제일 좋아요 — T3에서 나왔어요 ✨\n- 준비물: 3~5개\n> 메모",
                      "status": "complete", "insights": ["**결국** 기억이 핵심이었어요 (T2, T4)"],
                      "open": ["- `예산`은 아직 몰라요"], "next_steps": ["~~하나~~ 둘을 해 봐요"],
                      "basis": [{"turns": [3], "note": "T3 민트의 사진관 안"}]}, ensure_ascii=False)
    data = parse_result(raw)
    for text in [data["deliverable"], *data["insights"], *data["open"], *data["next_steps"], data["basis"][0]["note"]]:
        assert not any(mark in text for mark in ("#", "*", "`", "~~", "—", "✨", "T3", "T2", "> ")), text
    assert "3~5개" in data["deliverable"] and "· 준비물" in data["deliverable"]
    assert "3번째 말에서 나왔어요" in data["deliverable"] and data["insights"] == ["결국 기억이 핵심이었어요"]
    assert data["open"] == ["예산은 아직 몰라요"]
    assert plain("R&D 비용 50%! 좋아요") == "R&D 비용 50%! 좋아요"


LONG = {"deliverable": "첫 줄이에요.\n둘째 줄에서 \"천천히\"라고 했어요.\n셋째 줄이에요.", "checked_text": "", "status": "complete",
        "basis": [{"turns": [1], "note": "첫 말"}], "open": ["예산은 아직이에요"], "insights": ["하나예요", "둘이에요"],
        "next_steps": ["내일 해 봐요"], "to_verify": []}


@pytest.mark.parametrize("indent", [None, 1])
def test_a_result_cut_off_anywhere_never_shows_json_on_the_card(indent):
    raw = json.dumps(LONG, ensure_ascii=False, indent=indent)
    for cut in range(1, len(raw)):
        data = parse_result(raw[:cut])
        shown = [data["deliverable"], *data["insights"], *data["open"], *data["next_steps"]]
        assert not any(mark in text for text in shown for mark in ("{", "}", "deliverable", "checked_text", "insights", "줄이에요.n")), (cut, shown)
    data = parse_result(raw[:raw.index("둘이에요") + 2])
    assert data["deliverable"] == '첫 줄이에요.\n둘째 줄에서 "천천히"라고 했어요.\n셋째 줄이에요.'
    assert data["open"] == ["예산은 아직이에요"] and data["insights"] == ["하나예요"] and data["status"] == "partial"


def test_stray_quotes_raw_newlines_and_plain_text_are_still_readable():
    stray = '{"deliverable": "그는 "안녕"이라고 했어요.", "status": "complete", "insights": ["하나예요"]}'
    assert parse_result(stray)["deliverable"] == '그는 "안녕"이라고 했어요.' and parse_result(stray)["insights"] == ["하나예요"]
    assert parse_result('{"deliverable": "한 줄\n두 줄", "status": "complete"}')["status"] == "complete"
    assert parse_result("그냥 글로 답했어요.")["deliverable"] == "그냥 글로 답했어요."
    with pytest.raises(ValueError):
        finish_outcome(Ledger([]), '{"deliverable": "')
