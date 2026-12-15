"""Phase 2: the thinking engine. Idea board, flow, modes, wait policy, user frame, stance. Mock providers only."""
import asyncio
import json
import random

import httpx
import pytest

from bstom.characters import make_agents
from bstom.config import Settings
from bstom.engine import Session
from bstom.jev import JevSelector
from bstom.models import Decision, Message
from bstom.outcome import Ledger
from bstom.prompts import speech_messages
from bstom.thinking import IdeaBoard
from bstom.variety import DRIFT, turn_shape

NAMES = {"naru": "민트", "sol": "보라", "mio": "핑크", "user": "나"}


def board_of(lines, topic="주제"):
    rows = [{"id": f"m{i}", "speaker": s, "name": NAMES[s], "text": t} for i, (s, t) in enumerate(lines)]
    return IdeaBoard(topic).sync(Ledger(rows, topic=topic).lines)


def rels(board):
    return [l["rel"] for l in board.lines]


# ------------------------------------------------------------------ idea board


def test_board_tells_repeating_from_developing_and_revising():
    b = board_of([
        ("user", "전자명함을 어떻게 팔면 좋을까?"),
        ("naru", "영업직 커뮤니티에 무료 체험 열흘을 먼저 돌려서 후기부터 모으자."),
        ("sol", "영업직 커뮤니티에 무료 체험 열흘 돌려서 후기 모으는 거 좋다."),           # same idea, nothing added
        ("mio", "영업직 커뮤니티 무료 체험은 열흘 대신 사흘로 줄이고 후기 쓴 사람만 연장해 주자."),  # changes it
        ("sol", "근데 무료 체험만 주면 공짜만 쓰고 떠나는 사람이 많을걸. 후기가 안 남아."),
        ("naru", "듣고 보니 그 말 맞네. 무료 체험 후기는 첫날 바로 쓰게 하고 안 쓰면 체험을 끝내자."),
    ])
    r = rels(b)
    assert r[0] == "user" and r[1] == "branch"
    assert r[2] == "repeat"
    assert r[3] == "develop"
    assert r[4] == "object"
    assert r[5] == "revise"
    stance = b.stance("naru")
    assert stance["changed_mind_on"]


def test_board_sees_a_combination_of_two_friends_ideas():
    b = board_of([
        ("user", "동네 빵집 손님을 늘리고 싶어"),
        ("naru", "아침 출근길에 지하철역 앞에서 갓 구운 식빵 시식을 하자."),
        ("sol", "단골 도장 카드를 열 칸 채우면 케이크 한 조각을 주자."),
        ("mio", "비 오는 날엔 빵 냄새가 골목까지 퍼지게 문을 열어 두자."),
        ("naru", "지하철역 시식 받은 사람한테 도장 카드 첫 칸을 찍어 주면 둘을 합쳐서 다시 오게 만들 수 있어."),
    ])
    assert rels(b)[-1] == "combine"
    node = b.nodes[-1]
    assert len(node["parents"]) == 2
    assert b.stats()["combines"] == 1


def test_english_lines_are_compared_by_whole_words():
    b = board_of([
        ("user", "help me tag my music"),
        ("naru", "Mood or BPM first? Both make tags messy."),
        ("sol", "Just drag in three tracks and test an open-source audio analyzer first."),
        ("mio", "I'd love tags that feel like a rainy Tuesday instead of dry numbers."),
    ])
    # 2-letter pieces of English words overlap between any two sentences; whole words keep these apart.
    assert len(b.nodes) == 3 and "repeat" not in rels(b)


def test_detail_immersion_is_a_flow_unless_the_user_asked_about_the_detail():
    detail = [
        ("user", "프로필 사이트 가입자를 늘리고 싶어"),
        ("naru", "가입 버튼 색을 민트로 바꾸자."),
        ("sol", "버튼 테두리는 더 굵게 하고 글씨 크기도 키우자."),
        ("mio", "로딩 스피너에 포인트 색을 넣으면 귀엽겠다."),
        ("naru", "밑줄 애니메이션은 0.3초로 짧게 두자."),
    ]
    assert board_of(detail).flow() == "detail"
    asked = [("user", "가입 버튼 색과 글씨 크기를 정해줘")] + detail[1:]
    assert board_of(asked).flow() != "detail"


def test_board_rebuilds_when_an_earlier_line_changes():
    rows = [{"id": "a", "speaker": "user", "name": "나", "text": "질문"},
            {"id": "b", "speaker": "naru", "name": "민트", "text": "첫 생각을 길게 말해 본다"}]
    b = IdeaBoard("주제").sync(Ledger(rows).lines)
    rows[1]["text"] = "고친 생각은 아침마다 역 앞에서 나눠 주는 방식이야"
    b.sync(Ledger(rows).lines)
    assert len(b.lines) == 2 and b.nodes[-1]["label"].startswith("고친 생각")


# ------------------------------------------------------------------ user frame


@pytest.mark.parametrize("text, kind, away", [
    ("너네 셋다 마케팅 전략이 영상만 찍는거야?", "redirect", ["영상"]),
    ("영상 말고 다른 판매 전략을 찾아봐", "redirect", ["영상"]),
    ("나는 영상이 제일 좋은 것 같아", "opinion", None),
    ("전자명함 어떻게 팔지?", "question", None),
    ("우리 가게는 강남에 있어", "info", None),
])
def test_user_lines_are_read_as_direction_or_opinion(text, kind, away):
    b = board_of([("user", text)])
    assert b.frame["last_kind"] == kind
    assert (b.frame["redirect"] or {}).get("away_from") == away


def test_jev_intent_wins_over_the_word_rules_once_per_user_line():
    b = board_of([
        ("user", "전자명함 마케팅 전략 알려줘"),
        ("naru", "명함 교환하는 장면을 숏폼 영상으로 찍어 올리자."),
        ("sol", "숏폼 영상에 박람회 현장을 담아 올리자."),
        ("mio", "숏폼 영상 끝에 무료 체험 링크를 달자."),
        ("user", "셋 다 비슷한 얘기만 하네"),
    ])
    assert b.frame["last_kind"] != "redirect"
    b.apply_intent("redirect")
    assert b.frame["last_kind"] == "redirect" and b.frame["redirect"]["away_from"]
    b.apply_intent("opinion")  # a second reading of the same line changes nothing
    assert b.frame["last_kind"] == "redirect"


# ------------------------------------------------------------------ JEV: same call, optional answers


def table(tmp_path, drift="balanced", **kwargs):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), jev_api_key="fake", **kwargs)
    return Session("테이블", None, cfg, conversation_style="focused", drift=drift)


def answers(payload, speaker="naru", **extra):
    result = {}
    for key, q in payload["questions"].items():
        if q["type"] == "score":
            result[key] = {"score": 3}
        elif q["type"] == "noul":
            result[key] = {"noul": 0}
        else:
            choice = (speaker if key == "speaker" else "none" if key == "keep_in_view" else "answer" if key == "contribution"
                      else "new_branch" if key.endswith("_reply_to") else "none" if key in ("safety", "user_intent")
                      else "progressing" if key == "flow" else "auto" if key == "move" else "reaction")
            result[key] = {"choice": extra.get(key, choice), "confidence": .9}
    return {"answers": result}


def test_move_choices_follow_the_mode(tmp_path):
    deep = JevSelector(table(tmp_path, "deep").settings).payload_for(table(tmp_path, "deep"))
    wild = JevSelector(table(tmp_path, "wild").settings).payload_for(table(tmp_path, "wild"))
    assert {"why", "hypothesis"} <= set(deep["questions"]["move"]["criteria"]) and "leap" not in deep["questions"]["move"]["criteria"]
    assert "leap" in wild["questions"]["move"]["criteria"] and "why" not in wild["questions"]["move"]["criteria"]
    assert DRIFT["deep"]["about"] in deep["questions"]["move"]["instructions"]


def test_new_answers_refine_but_never_break_a_decision(tmp_path):
    s = table(tmp_path)
    s.messages.append(Message("user", "나", "질문", finished=True))
    selector = JevSelector(s.settings)
    payload = selector.payload_for(s)
    plans, selected, _ = selector.parse(answers(payload, move="combine"), s, payload)
    assert plans["naru"].move == "combine" and plans["sol"].move is None
    broken = answers(payload)
    del broken["answers"]["move"], broken["answers"]["flow"]
    broken["answers"]["user_intent"] = {"choice": "made_up"}
    plans, selected, _ = selector.parse(broken, s, payload)  # still a valid decision
    assert selected == "naru" and plans["naru"].move is None
    assert selector.optional(broken, payload, "user_intent") is None


async def run_decision(s, result_for):
    selector = JevSelector(s.settings)
    seen = []

    def handler(request):
        payload = json.loads(request.content)
        seen.append(payload)
        return httpx.Response(200, json=result_for(payload))

    await selector.client.aclose()
    selector.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        return await selector.decide_all(s), seen
    finally:
        await selector.close()


def stuck_table(tmp_path):
    s = table(tmp_path)
    s.messages.append(Message("user", "나", "판매 전략 알려줘", finished=True, id="u"))
    for i, (who, text) in enumerate([("naru", "숏폼 영상으로 보여주자."), ("sol", "영상에 박람회를 담자."),
                                     ("mio", "영상 끝에 링크를 달자."), ("naru", "영상을 또 찍자?")]):
        s.messages.append(Message(who, NAMES[who], text, finished=True, id=f"f{i}"))
    return s


@pytest.mark.asyncio
async def test_wait_is_honored_when_the_table_is_stuck_after_a_redirect(tmp_path):
    s = stuck_table(tmp_path)
    s.redirects = [len(s.messages) - 3]  # a redirect three lines ago did not move the table
    plans, seen = await run_decision(s, lambda p: answers(p, speaker="wait", flow="repeating"))
    assert len(seen) == 1
    assert s.awaiting_user and all(p.desire < .5 and not p.thought for p in plans.values())
    kinds = [e["type"] for e in s.events]
    assert "conversation_rest" in kinds and "brainstorm_continuation" not in json.dumps(list(s.events))


@pytest.mark.asyncio
async def test_wait_is_still_overridden_while_the_table_is_moving(tmp_path):
    s = stuck_table(tmp_path)
    plans, _ = await run_decision(s, lambda p: answers(p, speaker="wait", flow="progressing"))
    assert not s.awaiting_user and any(p.desire >= .5 for p in plans.values())


@pytest.mark.asyncio
async def test_an_unanswered_user_line_is_always_answered(tmp_path):
    s = stuck_table(tmp_path)
    s.redirects = [len(s.messages) - 3]
    s.messages.append(Message("user", "나", "다른 건?", finished=True, id="u2"))
    plans, _ = await run_decision(s, lambda p: answers(p, speaker="wait", flow="repeating", user_intent="redirect"))
    assert not s.awaiting_user and any(p.desire >= .5 for p in plans.values())
    assert s.thinking().frame["last_kind"] == "redirect"


@pytest.mark.asyncio
async def test_needs_user_rests_only_after_a_friend_has_asked(tmp_path):
    s = stuck_table(tmp_path)  # last friend line ends with '?'
    await run_decision(s, lambda p: answers(p, speaker="wait", flow="needs_user"))
    assert s.awaiting_user
    s2 = stuck_table(tmp_path)
    s2.messages[-1].text = "영상을 또 찍자."
    await run_decision(s2, lambda p: answers(p, speaker="wait", flow="needs_user"))
    assert not s2.awaiting_user  # nobody asked the user yet: someone asks first


class Counting:
    """Rules-only decisions: nobody wants to speak, so the old loop always bridged a speaker in."""

    def __init__(self):
        self.calls = 0

    async def decide_all(self, session):
        self.calls += 1
        return {a.id: Decision(desire=.3, relevance=.5, novelty=.5, thought="", interest="") for a in session.agents}

    async def stream(self, agent, view, decision, session):
        yield "말"


@pytest.mark.asyncio
async def test_a_resting_table_makes_no_more_calls(tmp_path):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), bstom_mode="mock", llm_api_key="", reevaluate_seconds=.05,
                   max_autonomous_turns=0)
    provider = Counting()
    s = Session("테이블", provider, cfg, conversation_style="focused")
    s.messages = stuck_table(tmp_path).messages
    s.jev_flow, s.redirects = "repeating", [len(s.messages) - 3]
    await s.start()
    try:
        await asyncio.sleep(.6)
        assert s.awaiting_user and provider.calls == 1
        assert sum(m.speaker != "user" for m in s.messages) == 4  # no bridged line
    finally:
        await s.end("test")


# ------------------------------------------------------------------ floor sharing


def test_a_friend_may_go_on_once_to_answer_but_not_take_over(tmp_path):
    s = table(tmp_path, turn_balance=True)
    s.messages += [Message("user", "나", "질문", finished=True), Message("sol", "보라", "첫 답", finished=True),
                   Message("naru", "민트", "그건 왜?", finished=True), Message("sol", "보라", "이유는 이거야", finished=True)]
    plan = lambda aid, **kw: Decision(desire=.65, relevance=.6, novelty=.6, thought="말하기", interest="", **kw)
    quiet = lambda: Decision(desire=.3, relevance=.6, novelty=.6, thought="", interest="")
    plans = {"sol": plan("sol", contribution="answer"), "naru": quiet(), "mio": quiet()}
    assert JevSelector.share_floor(plans, "sol", s) == "sol"
    plans = {"sol": plan("sol", contribution="develop"), "naru": quiet(), "mio": quiet()}
    assert JevSelector.share_floor(plans, "sol", s) != "sol"  # plain building is not a reason to go again
    s.messages.append(Message("sol", "보라", "그리고 또", finished=True))
    plans = {"sol": plan("sol", contribution="answer"), "naru": quiet(), "mio": quiet()}
    assert JevSelector.share_floor(plans, "sol", s) != "sol"  # never a third line in a row


# ------------------------------------------------------------------ what the speaker is told


def test_speaker_is_told_the_mode_the_users_redirect_and_their_own_challenge(tmp_path):
    s = table(tmp_path, "deep")
    s.messages += [Message("user", "나", "전자명함 판매 전략", finished=True, id="u"),
                   Message("naru", "민트", "숏폼 영상으로 명함 교환 속도를 보여주자.", finished=True, id="a"),
                   Message("sol", "보라", "근데 숏폼 영상은 다들 해서 안 보일걸. 위험해.", finished=True, id="b"),
                   Message("user", "나", "영상 말고 다른 판매 전략을 찾아봐", finished=True, id="u2")]
    view = s.view()
    view["stance"] = s.thinking().stance("naru")
    agent = next(a for a in s.agents if a.id == "naru")
    prompt = speech_messages(agent, view, Decision(desire=.9, relevance=.8, novelty=.5, thought="", interest=""))
    text = "\n".join(m["content"] for m in prompt if isinstance(m.get("content"), str))
    assert "생각 모드 — 심층" in text
    assert "‘영상’" in text and "다른 방향" in text
    assert "반론이 왔어" in text
    assert '"thinking"' not in text and '"stance"' not in text  # said once, as instructions


def test_saved_table_keeps_the_thinking_state(tmp_path):
    s = stuck_table(tmp_path)
    s.save()
    record = json.loads(s.history_path.read_text(encoding="utf-8"))
    thinking = record["thinking"]
    assert thinking["nodes"] and thinking["stats"]["friend_lines"] == 4
    assert set(thinking) >= {"frame", "flow", "explored", "open"}


def test_moves_by_mode_differ_in_what_they_offer():
    shapes = {d: {turn_shape([{"speaker": "naru", "text": "x"}], [], [], 10, random.Random(i), drift=d, since_user=5)["move"]
                  for i in range(80)} for d in DRIFT}
    assert "leap" in shapes["wild"] and "leap" not in shapes["balanced"] | shapes["deep"]
    assert "combine" in shapes["balanced"] and "combine" not in shapes["deep"]
    assert {"why", "hypothesis"} <= shapes["deep"] and "why" not in shapes["wild"] | shapes["balanced"]


# ------------------------------------------------------------------ thinking_engine=False restores v22


def test_switch_off_restores_the_v22_decision_call(tmp_path):
    s = table(tmp_path, thinking_engine=False)
    s.messages.append(Message("user", "나", "질문", finished=True))
    p = JevSelector(s.settings).payload_for(s)
    assert len(p["questions"]) == 22 and "table" not in p["state"]
    assert p["questions"]["speaker"]["criteria"]["wait"] == "다른 참여자가 실제로 말하는 중이어서 듣는다."
    assert "thinking" not in s.view() and s.rest_reason() is None


def test_switch_off_keeps_the_v22_turn_shapes():
    from bstom.variety import legacy_turn_shape, legacy_pick_move
    recent = [{"speaker": "naru", "text": "한 줄"}, {"speaker": "sol", "text": "두 줄"}, {"speaker": "mio", "text": "세 줄"}]
    shapes = lambda drift, since: [legacy_turn_shape(recent, [], [], 10, random.Random(i), drift=drift, since_user=since)
                                   for i in range(60)]
    assert {s["move"] for s in shapes("deep", 1)} <= {"build", "try", "pick", "branch"}
    assert all(s["anchor"] for s in shapes("deep", 1))
    assert not any(s["anchor"] for s in shapes("balanced", 2)) and all(s["anchor"] for s in shapes("balanced", 3))
    rng, drawn = random.Random(3), []
    for _ in range(40):
        drawn.append(legacy_pick_move(drawn, 10, rng, drift="balanced"))
    assert all("branch" in drawn[i:i + 5] for i in range(0, 36))


def test_switch_off_keeps_the_v22_floor_rules(tmp_path):
    s = table(tmp_path, thinking_engine=False, turn_balance=True)
    s.messages += [Message("user", "나", "질문", finished=True), Message("sol", "보라", "답", finished=True)]
    plans = {"sol": Decision(desire=.65, relevance=.6, novelty=.6, thought="말하기", interest="", contribution="answer"),
             "naru": Decision(desire=.3, relevance=.6, novelty=.6, thought="", interest=""),
             "mio": Decision(desire=.3, relevance=.6, novelty=.6, thought="", interest="")}
    assert JevSelector.share_floor(plans, "sol", s) != "sol"  # v22: never the same friend twice in a row
