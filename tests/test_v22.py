"""v22: opening/turn balance (A), stall hint (B), missing-body hint (C), tighter chains (D), finish-sentence switch (E).

Each switch is off by default until its paired measurement confirms it; tests turn them on explicitly.
"""
import json
from collections import Counter
from pathlib import Path

from bstom.characters import make_agents
from bstom.config import Settings
from bstom.engine import Session
from bstom.jev import JevSelector
from bstom.models import Decision, Message
from bstom.outcome import Ledger, task_view
from bstom.prompts import turn_instructions

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "v20_sessions.json").read_text(encoding="utf-8"))["sessions"]


def table(tmp_path, **kwargs):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), jev_api_key="fake", **kwargs)
    return Session("테이블", None, cfg, conversation_style="focused")


def plans_for(session, pick):
    return {a.id: Decision(desire=.65 if a.id == pick else .3, relevance=.6, novelty=.6,
                           thought="말하기" if a.id == pick else "", interest="") for a in session.agents}


# ---------------------------------------------------------------- A: opening and back-to-back lines

def test_equal_tables_share_the_opening_line(tmp_path):
    """JEV picked 보라 to open 294/330 v20 tables; with equal conditions the opening is spread out."""
    openers = Counter()
    for i in range(60):
        s = table(tmp_path / str(i), turn_balance=True)
        s.messages.append(Message("user", "나", "주말에 할 만한 작은 실험 아이디어 내 줘", id="u"))
        plans = plans_for(s, "sol")
        who = JevSelector.share_floor(plans, "sol", s)
        assert plans[who].thought and all(not p.thought for k, p in plans.items() if k != who)
        openers[who] += 1
    assert set(openers) == {"naru", "sol", "mio"}
    assert max(openers.values()) <= 30


def test_a_friend_the_user_names_opens(tmp_path):
    s = table(tmp_path, turn_balance=True)
    s.messages.append(Message("user", "나", "핑크야 너는 어떻게 생각해?", id="u"))
    assert JevSelector.share_floor(plans_for(s, "sol"), "sol", s) == "mio"


def test_the_friend_who_just_spoke_does_not_go_again(tmp_path):
    """v20: 121 of 130 back-to-back pairs were JEV re-picking the latest speaker (58 at T2→T3)."""
    s = table(tmp_path, turn_balance=True)
    s.messages += [Message("user", "나", "주제", id="u"), Message("sol", "보라", "첫 말", id="m1")]
    assert JevSelector.share_floor(plans_for(s, "sol"), "sol", s) != "sol"


def test_a_friend_may_answer_the_user_right_after_speaking(tmp_path):
    s = table(tmp_path, turn_balance=True)
    s.messages += [Message("user", "나", "주제", id="u"), Message("naru", "민트", "첫 말", id="m1"),
                   Message("sol", "보라", "둘째 말", id="m2"), Message("user", "나", "보라야 그게 무슨 뜻이야?", id="u2")]
    assert JevSelector.share_floor(plans_for(s, "sol"), "sol", s) == "sol"


def test_without_the_switch_the_v21_behaviour_stays(tmp_path):
    s = table(tmp_path, turn_balance=False)
    s.messages += [Message("user", "나", "주제", id="u"), Message("sol", "보라", "첫 말", id="m1")]
    assert JevSelector.share_floor(plans_for(s, "sol"), "sol", s) == "sol"


# ---------------------------------------------------------------- B: stall

def test_stall_is_seen_only_once_the_table_circles():
    # The 10-slot allocation table went round the same seven splits; it trips by T35, not at T30.
    lines = FIXTURE["BST-089"]
    assert not Ledger(lines[:30]).stalled()
    assert Ledger(lines[:35]).stalled()


def test_stall_hint_is_added_only_when_stalled_and_switched_on():
    agent = make_agents(["naru"])[0]
    stuck = Ledger(FIXTURE["BST-089"][:35])
    fresh = Ledger(FIXTURE["BST-089"][:30])
    hint = "어떤 조건에서 갈리는지"
    on = turn_instructions(agent, {"task": task_view(stuck, stall=True)}, True)
    assert hint in on
    assert hint not in turn_instructions(agent, {"task": task_view(stuck)}, True)
    assert hint not in turn_instructions(agent, {"task": task_view(fresh, stall=True)}, True)


def test_free_exploration_gets_neither_b_nor_c():
    lines = [{"speaker": "user", "name": "나", "text": "편하게 아무거나 자유롭게 떠올려 보자"}]
    lines += [{"speaker": "naru" if i % 2 else "mio", "name": "민트", "text": "아무거나 자유롭게 떠올려 보자 그래"}
              for i in range(30)]
    ledger = Ledger(lines)
    assert ledger.deliverables["mode"] == "explore"
    view = task_view(ledger, cap=40, stall=True, body=True)
    assert "stalled" not in view and "missing_body" not in view


# ---------------------------------------------------------------- C: missing body

def letter_table(friend_lines):
    lines = [{"speaker": "user", "name": "나", "text": "이사 가는 친구에게 줄 편지를 같이 써 보자."}]
    return Ledger(lines + [{"speaker": ("naru", "sol", "mio")[i % 3], "name": "친구", "text": t}
                           for i, t in enumerate(friend_lines)])


def test_body_hint_when_a_letter_was_asked_and_no_line_of_it_exists_past_half():
    talk = ["편지지는 하늘색이 좋겠다", "도장도 찍자", "펜은 만년필로"] * 7
    assert letter_table(talk[:15]).missing_body(40) is None  # not past half yet
    assert letter_table(talk).missing_body(40) == "편지"
    agent = make_agents(["mio"])[0]
    text = turn_instructions(agent, {"task": task_view(letter_table(talk), cap=40, body=True)}, True)
    assert "요청한 편지의 실제 문장을 한 줄 써 봐" in text


def test_no_body_hint_once_a_line_of_the_letter_is_drafted():
    talk = ["편지지는 하늘색이 좋겠다", "첫 줄은 '새 동네에서도 네 웃음소리가 들릴 것 같아'로 하자", "펜은 만년필로"] * 7
    assert letter_table(talk).missing_body(40) is None


def test_quoting_the_user_is_not_a_draft():
    talk = ["'이사 가는 친구에게 줄 편지를 같이 써'라고 했지", "도장도 찍자", "펜은 만년필로"] * 7
    assert letter_table(talk).missing_body(40) == "편지"


# ---------------------------------------------------------------- D: chains that changed the idea

def test_strict_chains_keep_the_three_friend_revision_and_drop_word_echoes():
    loose = Ledger(FIXTURE["BST-031"]).chains()
    strict = Ledger(FIXTURE["BST-031"], strict_chains=True).chains()
    assert any(c["turns"][:3] == [26, 27, 28] for c in strict)
    assert len(strict) < len(loose)
    for chain in strict:
        assert len(set(chain["speakers"][1:])) >= 2


def test_agreement_that_reuses_words_is_not_a_change():
    lines = [{"speaker": "user", "name": "나", "text": "동네 축제 부스 아이디어를 정하자"},
             {"speaker": "naru", "name": "민트", "text": "부스에서 손수건 염색 체험을 하자"},
             {"speaker": "sol", "name": "보라", "text": "손수건 염색 체험 좋다 진짜 재밌겠다"},
             {"speaker": "mio", "name": "핑크", "text": "손수건 염색 체험이면 다들 좋아하겠다"}]
    assert Ledger(lines).chains()
    assert not Ledger(lines, strict_chains=True).chains()


# ---------------------------------------------------------------- E: finishing a capped sentence is a switch

def test_finish_sentence_switch_is_read_by_the_speech_cap(tmp_path):
    assert Settings(_env_file=None, data_dir=str(tmp_path)).speech_finish_sentence is True
    assert Settings(_env_file=None, data_dir=str(tmp_path), speech_finish_sentence=False).speech_finish_sentence is False


def test_rule_fallback_shares_the_opening_too(tmp_path):
    """Without JEV every friend has the same last_spoke and the roster order (민트) opened every table."""
    openers, selector = Counter(), None
    for i in range(60):
        s = table(tmp_path / str(i), turn_balance=True)
        s.messages.append(Message("user", "나", "주제", id="u"))
        selector = selector or JevSelector(s.settings)  # one for all: opening its web client takes over a second on some PCs
        plans = selector.fallback(s)
        openers[next(k for k, p in plans.items() if p.thought)] += 1
    assert set(openers) == {"naru", "sol", "mio"} and max(openers.values()) <= 30


# ---------------------------------------------------------------- JEV questions answered through OpenRouter

def test_openrouter_backend_answers_the_same_typed_questions(tmp_path):
    import asyncio
    import httpx
    s = table(tmp_path, jev_backend="openrouter", openrouter_api_key="fake", decision_provider="jev", turn_balance=False)
    s.messages.append(Message("user", "나", "주제", id="u"))
    j = JevSelector(s.settings)
    seen = {}

    def reply(request):
        body = json.loads(request.content)
        seen["url"], seen["model"] = str(request.url), body["model"]
        questions = json.loads(body["messages"][1]["content"])["questions"]
        answers = {}
        for key, q in questions.items():
            if q["type"] == "choice":
                answers[key] = {"choice": "mio" if key == "speaker" else next(iter(q["criteria"])), "confidence": .8}
            elif q["type"] == "score":
                answers[key] = {"score": 3}
            else:
                answers[key] = {"noul": 0}
        content = json.dumps({"answers": answers})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                         "usage": {"prompt_tokens": 10, "completion_tokens": 5}})

    async def run():
        j.client = httpx.AsyncClient(transport=httpx.MockTransport(reply))
        try:
            return await j.decide_all(s)
        finally:
            await j.client.aclose()

    plans = asyncio.run(run())
    assert seen["url"].startswith("https://openrouter.ai/") and seen["model"] == "google/gemini-3.8-flash"
    assert plans["mio"].thought and not plans["sol"].thought


# ---------------------------------------------------------------- goal card

def test_goal_parse_keeps_the_goal_when_the_user_only_reacts_to_an_idea():
    from bstom.goal import parse_goal
    assert parse_goal('{"goal": "새 목표", "changed": false}', "원래 목표") == ("원래 목표", False)
    assert parse_goal('{"goal": "비용 5만 원 안에서 축제 부스 정하기", "changed": true}', "축제 부스 정하기")[0].startswith("비용")
    assert parse_goal('{"goal": "축제 부스 정하기"}', "") == ("축제 부스 정하기", True)


def test_goal_draft_is_the_users_opening_trimmed():
    from bstom.goal import draft_goal
    text = "동네 축제 부스를 하나 정하자. 예산은 5만 원이야. 아이들이 많이 와. 비 오면 실내로 옮겨야 해. 그리고 정리도 쉬워야 해."
    draft = draft_goal(text)
    assert draft.startswith("동네 축제 부스를 하나 정하자.") and len(draft) <= 120


def test_goal_lines_are_added_only_with_the_switch():
    agent = make_agents(["naru"])[0]
    view = {"goal": "축제 부스 하나 정하기", "goal_card": True, "since_user": 3,
            "recent": [{"speaker": "sol", "text": "풍선 부스"}]}
    assert "테이블 목표: 축제 부스 하나 정하기" in turn_instructions(agent, view, True)
    assert "테이블 목표" not in turn_instructions(agent, {**view, "goal_card": False}, True)


def test_after_one_friend_answers_the_user_the_others_build_on_the_user_line():
    agent = make_agents(["mio"])[0]
    base = {"goal": "축제 부스 하나 정하기", "goal_card": True}
    answering = turn_instructions(agent, {**base, "since_user": 0, "recent": [{"speaker": "user", "text": "풍선 좋다"}]}, True)
    assert "방향 신호" in answering
    after = turn_instructions(agent, {**base, "since_user": 1, "recent": [{"speaker": "sol", "text": "풍선을 키우자"}]}, True)
    assert "사용자 말에 대한 네 생각" in after and "방향 신호" not in after and "따라가지 말고" not in after
    # Building on the user's line is not the same as agreeing with it.
    assert "네 기준으로 판단" in answering and "무조건 동의하지 마" in after


def test_user_line_sets_a_draft_goal_and_one_goal_call_revises_it(tmp_path):
    import asyncio

    class Provider:
        calls = 0

        async def complete(self, messages, session, kind="result", max_tokens=None):
            Provider.calls += 1
            assert kind == "goal"
            return '{"goal": "아이들이 즐길 축제 부스 하나 정하기", "changed": true}'

    async def run():
        s = Session("축제", Provider(), Settings(_env_file=None, data_dir=str(tmp_path), goal_card=True))
        s.status = "paused"
        await s.user_message("동네 축제 부스를 하나 정하자. 아이들이 많이 와.")
        assert s.goal_source == "draft" and s.goal.startswith("동네 축제")
        await s.goal_task
        return s

    s = asyncio.run(run())
    assert s.goal == "아이들이 즐길 축제 부스 하나 정하기" and s.goal_source == "model" and Provider.calls == 1
    assert s.view()["goal_card"] is True


def test_jev_through_openrouter_decisions_endpoint(tmp_path):
    import asyncio
    import httpx
    s = table(tmp_path, jev_backend="openrouter_jev", openrouter_api_key="fake-router",
              decision_provider="jev", turn_balance=False)
    s.messages.append(Message("user", "나", "주제", id="u"))
    j = JevSelector(s.settings)
    seen = {}

    def reply(request):
        body = json.loads(request.content)
        seen.update(url=str(request.url), model=body["model"], auth=request.headers["authorization"])
        answers = {}
        for key, q in body["questions"].items():
            if q["type"] == "choice":
                answers[key] = {"choice": "naru" if key == "speaker" else next(iter(q["criteria"])), "confidence": .9}
            elif q["type"] == "score":
                answers[key] = {"score": 2.5}
            else:
                answers[key] = {"noul": 0}
        return httpx.Response(200, json={"model": "typesafe/jev-1.14", "answers": answers,
                                         "usage": {"input_tokens": 10, "output_tokens": 2, "cost": 0.0002}})

    async def run():
        j.client = httpx.AsyncClient(transport=httpx.MockTransport(reply))
        try:
            return await j.decide_all(s)
        finally:
            await j.client.aclose()

    plans = asyncio.run(run())
    assert seen == {"url": "https://openrouter.ai/api/alpha/decisions", "model": "typesafe/jev-1.14",
                    "auth": "Bearer fake-router"}
    assert plans["naru"].thought


# ---------------------------------------------------------------- flow: fewer idea swaps, branch without prop churn

def test_two_swaps_in_a_row_ask_the_next_line_to_build_instead():
    from bstom.variety import repetition_notes
    swapped = [{"speaker": "naru", "text": "스티커 대신 도장을 찍자."}, {"speaker": "sol", "text": "도장 말고 형광펜으로 표시하자."}]
    assert any("갈아치우기만" in n for n in repetition_notes(swapped))
    built = [{"speaker": "naru", "text": "스티커 대신 도장을 찍자."}, {"speaker": "sol", "text": "도장 옆에 날짜도 같이 적으면 변화가 보여."}]
    assert not any("갈아치우기만" in n for n in repetition_notes(built))


def test_branch_no_longer_asks_for_a_new_object():
    from bstom.variety import MOVES
    assert "같은 물건" not in MOVES["branch"] and "버리지 말고" in MOVES["branch"]


def test_tables_stop_at_1000_messages_by_default_and_body_hint_still_fires():
    from bstom.config import Settings
    defaults = Settings(_env_file=None)
    assert defaults.session_max_messages == 1000 and defaults.session_max_seconds == 0
    # The call/cost limits are safety limits that pause a table; they never end it (2026-12-09).
    assert defaults.session_max_calls > 0 and defaults.session_max_cost_usd > 0
    # Fix C keeps its old timing (half of the former 40-line cap) without a cap.
    assert 2 * defaults.body_hint_after_lines == 40


def test_transcript_trim_keeps_lines_others_built_on():
    from bstom.outcome import Ledger, transcript
    lines = [{"speaker": "user", "name": "사용자", "text": "주제 요청 " + "가" * 40}]
    for i in range(1, 80):
        lines.append({"speaker": "naru", "name": "민트", "text": f"줄 {i} " + "나" * 60})
    ledger = Ledger(lines, topic="주제")
    keep = ledger.lines[30]
    keep["linked_by"] = [99]
    text = transcript(ledger, max_chars=2000)
    assert len(text) <= 2000
    assert f"T{keep['turn']} " in text
