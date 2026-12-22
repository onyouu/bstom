"""The invisible hand (bstom/compass.py): table-level coordination read locally, no model call."""
import asyncio
import random
from types import SimpleNamespace

import pytest

from bstom.compass import FRAME_LINES, GATHER_AFTER, GATHER_LINES, MIN_LINES, OPEN_IDEAS, WARM_MAX, WIDEN_MAX, Compass, Heat, freshness
from bstom.config import Settings
from bstom.engine import Session
from bstom.llm import MockLLM
from bstom.models import Decision, Message
from bstom.variety import turn_shape

NAMES = {"naru": "민트", "sol": "보라", "mio": "핑크"}
GOAL = "학교 축제 부스 아이디어"
FRIENDS = ("naru", "sol", "mio")


def lines_of(*pairs):
    return [{"turn": i, "speaker": who, "text": text, "id": f"m{i}"} for i, (who, text) in enumerate(pairs, 1)]


def node(i, speaker="naru", relation="branch", supporters=None, objectors=(), status="open", last=None, label=None):
    return {"id": f"n{i}", "origin": f"m{i}", "relation": relation, "speaker": speaker, "status": status,
            "supporters": list(supporters or [speaker]), "objectors": list(objectors), "label": label or f"안{i}",
            "last": last if last is not None else i}


def board(*nodes):
    return SimpleNamespace(nodes=list(nodes))


def read(compass, lines, nodes=(), drift="balanced", count=None, goal=GOAL):
    return compass.read(drift=drift, goal=goal, lines=lines, board=board(*nodes),
                        count=count if count is not None else len(lines), names=NAMES)


def on_goal_talk(n, start=0):
    """n friend lines that stay on the goal (each mentions 축제 or 부스)."""
    return [(FRIENDS[(start + i) % 3], f"축제 부스에서 {i}번째 방법을 해보면 어때") for i in range(n)]


# ------------------------------------------------------------------ mediate: the user and a friend's pushback


def test_a_friend_pushing_back_on_the_user_is_mediated_once():
    lines = lines_of(("user", "축제 부스로 방탈출 카페를 하고 싶어."),
                     ("sol", "근데 방탈출은 별로야, 한 팀에 20분이면 줄이 너무 길어져서 안 돼."))
    c = Compass()
    step = read(c, lines)
    assert step["kind"] == "mediate" and step["move"] == "mediate"
    assert "보라" in step["hint"] and "방탈출" in step["hint"] and "어느 편도 들지 말고" in step["hint"]
    c.use(step, 2)
    assert read(c, lines, count=6).get("kind") != "mediate"   # the same pushback is not pushed again


def test_a_counter_proposal_is_not_treated_as_pushback():
    lines = lines_of(("user", "축제 부스로 방탈출 카페를 하고 싶어."),
                     ("sol", "방탈출 좋다, 줄이 길어지니까 예약제로 하자."))
    assert read(Compass(), lines).get("kind") is None


def test_a_friend_objecting_to_an_idea_the_user_picked_is_mediated():
    lines = lines_of(("naru", "축제 부스에 사진관을 열자."), ("user", "그걸로 하자"), ("mio", "사진관은 장비가 비싸서 어려워."))
    picked = node(1, status="adopted", objectors=["mio"], label="축제 부스에 사진관")
    step = read(Compass(), lines, [picked])
    assert step["kind"] == "mediate" and "사용자가 고른 ‘축제 부스에 사진관’" in step["hint"] and "핑크" in step["hint"]


# ------------------------------------------------------------------ settle: friends split on one idea


def test_friends_split_on_one_idea_are_asked_for_what_the_split_turns_on():
    lines = lines_of(*on_goal_talk(4))
    split = node(2, speaker="naru", supporters=["naru", "sol"], objectors=["mio"], label="축제 부스 경매", last=4)
    step = read(Compass(), lines, [node(1), split, node(3)])
    assert step["kind"] == "settle"
    assert "민트, 보라는 밀고 핑크는 반대" in step["hint"] and GOAL[:10] in step["hint"]


def test_a_lone_objection_is_left_to_the_ledgers_own_refine_step():
    lines = lines_of(*on_goal_talk(4))
    one = node(2, supporters=["naru"], objectors=["mio"], last=4)   # nobody else backs it: not a split
    assert read(Compass(), lines, [node(1), one, node(3)]).get("kind") is None


# ------------------------------------------------------------------ bridge: back to the goal


def test_talk_that_left_the_goal_is_bridged_back_and_depth_sets_how_far_it_may_roam():
    off = [(FRIENDS[i % 3], f"우주 정거장 {i}호기에 고양이를 태우자") for i in range(5)]
    lines = lines_of(*off)
    ideas = [node(i) for i in range(1, 6)]
    assert read(Compass(), lines, ideas, drift="balanced")["kind"] == "bridge"
    assert read(Compass(), lines, ideas, drift="deep").get("kind") is None      # deep's anchor holds every line
    assert read(Compass(), lines, ideas, drift="wild").get("kind") is None    # wild may roam longer
    assert read(Compass(), lines_of(*on_goal_talk(5)), ideas).get("kind") is None


def test_a_line_answering_a_line_on_the_goal_is_on_it():
    talk = [("naru", "축제 부스에 미로를 만들자")] + [(FRIENDS[i % 3], f"터널 {i}번은 기어가게 낮게 덮자") for i in range(1, 7)]
    lines = lines_of(*talk)
    for line in lines[1:]:
        line["links_to"] = line["turn"] - 1     # each line answers the one before it
    ideas = [node(i) for i in range(1, 8)]
    assert read(Compass(), lines, ideas)["kind"] == "bridge"       # the last five are two or more hops from the goal
    lines[-1]["links_to"] = 1                                       # the latest line answers the line on the goal
    assert read(Compass(), lines, ideas).get("kind") is None


def test_the_users_latest_line_counts_as_part_of_the_goal():
    lines = lines_of(("user", "고양이 카페 쪽으로 생각해 봐"),
                     *[(FRIENDS[i % 3], f"고양이 {i}마리와 노는 시간을 정하자") for i in range(5)])
    assert read(Compass(), lines, [node(i) for i in range(2, 7)]).get("kind") is None


# ------------------------------------------------------------------ the arc: open, develop, gather, hand off


def test_depth_sets_when_a_table_is_past_opening_and_when_it_gathers():
    lines = lines_of(*on_goal_talk(GATHER_AFTER["deep"]))
    two = [node(1), node(2)]
    assert read(Compass(), lines, two, drift="deep")["stage"] == "gather"          # deep: few ideas, dig, gather
    assert read(Compass(), lines, two, drift="balanced")["stage"] == "open"        # balanced wants a third idea
    many = [node(i) for i in range(1, 6)]
    assert read(Compass(), lines, many, drift="balanced")["stage"] == "develop"    # not long enough yet
    assert read(Compass(), lines, many, drift="wild")["stage"] == "develop"
    assert OPEN_IDEAS["deep"] < OPEN_IDEAS["balanced"] < OPEN_IDEAS["wild"]


def test_a_table_gathers_then_concludes_the_round():
    lines = lines_of(*on_goal_talk(GATHER_AFTER["balanced"]))
    ideas = [node(i) for i in range(1, 5)]
    c = Compass()
    for _ in range(GATHER_LINES):
        step = read(c, lines, ideas)
        assert step["kind"] == "gather" and "목표에 가장 맞는 한두 개" in step["hint"]
        c.use(step, len(lines))
    step = read(c, lines, ideas)
    assert step["kind"] == "conclude" and "move" not in step     # no friend line is spent on concluding
    c.use(step, len(lines))
    assert read(c, lines, ideas) == {"stage": "handed", "label": "마무리: 정리해서 사용자에게 넘김", "thin": False}
    c.new_stretch()                                               # the user went on: a new round
    assert read(c, lines, ideas)["kind"] == "gather"


def test_without_handoff_the_table_only_gathers():
    lines = lines_of(*on_goal_talk(GATHER_AFTER["balanced"]))
    c = Compass()
    c.gathered = GATHER_LINES
    assert c.read(drift="balanced", goal=GOAL, lines=lines, board=board(*[node(i) for i in range(1, 5)]),
                  count=len(lines), names=NAMES, handoff=False).get("kind") is None


def test_a_continue_press_starts_counting_again():
    lines = lines_of(*on_goal_talk(GATHER_AFTER["balanced"]))
    c = Compass()
    c.new_stretch(lines[-1]["turn"])
    assert read(c, lines, [node(i) for i in range(1, 5)])["stage"] == "open"


# ------------------------------------------------------------------ how a step becomes the next line's move

RECENT = [{"speaker": "naru", "text": "축제 부스 해보자"}, {"speaker": "sol", "text": "좋아"}]
GATHER_STEP = {"kind": "gather", "move": "gather", "hint": "모아."}


def test_a_step_becomes_the_move_and_replaces_the_anchor():
    shape = turn_shape(RECENT, [], [], 20, random.Random(0), drift="deep", since_user=9, compass=GATHER_STEP)
    assert shape["move"] == "gather" and shape["move_hint"] == "모아." and shape["compass"] == "gather"
    assert shape["anchor"] is None and shape["shape"] != "quip"
    assert turn_shape(RECENT, [], [], 20, random.Random(0), drift="deep", since_user=9)["compass"] is None


def test_following_the_user_and_a_redirect_come_before_gathering_but_mediation_comes_first():
    with_user = [{"speaker": "user", "text": "축제 부스 해보자"}, {"speaker": "sol", "text": "근데 별로야"}]
    following = turn_shape(with_user, [], [], 20, random.Random(0), drift="balanced", since_user=1, compass=GATHER_STEP)
    assert following["move"] == "follow" and following["compass"] is None
    stuck = turn_shape(RECENT, [], [], 20, random.Random(0), drift="balanced", since_user=9, flow="repeating",
                       compass=GATHER_STEP)
    assert stuck["redirect"] and stuck["compass"] is None
    mediate = {"kind": "mediate", "move": "mediate", "hint": "이어 줘."}
    shape = turn_shape(with_user, [], [], 20, random.Random(0), drift="balanced", since_user=1, compass=mediate)
    assert shape["move"] == "mediate" and shape["compass"] == "mediate"


# ------------------------------------------------------------------ inside a table


def table(tmp_path, lines, **kwargs):
    base = dict(_env_file=None, data_dir=str(tmp_path), bstom_mode="mock", llm_api_key="")
    s = Session(GOAL, None, Settings(**{**base, **kwargs}), conversation_style="focused")
    for who, text in lines:
        s.messages.append(Message(who, NAMES.get(who, "나"), text, finished=True, id=f"x{len(s.messages)}"))
    return s


def test_no_friend_sure_of_adding_anything_means_a_last_call_then_the_round_ends(tmp_path):
    s = table(tmp_path, on_goal_talk(4))
    low = {"naru": Decision(desire=.2, relevance=.4, novelty=.2, thought="", interest="")}
    assert s.unsure(low) is None                       # a JEV error or the rules fallback is never read as running dry
    s.decision_source = "jev"
    assert s.unsure({}) is None                        # JEV gave no answer at all
    assert s.unsure(low) == "last_call" and s.compass.call_now
    assert s.unsure(low) == "confidence"
    spent = table(tmp_path, on_goal_talk(4))
    spent.decision_source, spent.compass.called = "jev", 0
    assert spent.unsure(low) == "confidence"           # this stretch's last call is already spent
    plain = table(tmp_path, on_goal_talk(4), compass=False)
    plain.decision_source = "jev"
    assert plain.unsure(low) == "hmm" and plain.unsure(low) == "confidence"   # without the coordinator: YES AND's hmm
    answer = table(tmp_path, on_goal_talk(4) + [("user", "다른 건?")])
    answer.decision_source = "jev"
    assert answer.unsure(low) is None                  # the user's line is answered first, always
    off = table(tmp_path, on_goal_talk(4), natural_end=False)
    off.decision_source = "jev"
    assert off.unsure(low) is None                     # the Phase 3 filler line


def test_concluding_stops_the_table_sums_it_up_and_a_continue_starts_a_new_round(tmp_path):
    s = table(tmp_path, [("user", "축제 부스 아이디어 줘")] + [(FRIENDS[i % 3], IDEAS[i]) for i in range(5)])
    s.status = "running"
    s.conclude("confidence")
    assert s.awaiting_user and s.quiet_reason == "concluded" and s.concluded == "confidence"
    types = [e["type"] for e in s.events]
    assert "conversation_concluded" in types and "outcome_ready" in types      # the mock has no model: ledger summary
    assert s.outcome and s.snapshot()["concluded"] == "confidence"
    assert s.round_end() is None                                                # once per round


def test_too_little_said_asks_the_user_for_more_instead_of_a_summary(tmp_path):
    s = table(tmp_path, [("user", "축제 부스 아이디어 줘"), ("naru", "사진관?")])
    s.status = "running"
    s.conclude("confidence")
    assert s.quiet_reason == "needs_more" and s.concluded is None and not any(e["type"] == "outcome_ready" for e in s.events)
    same = table(tmp_path, [("user", "축제 부스 아이디어 줘")] + on_goal_talk(6))   # six lines, one idea said over and over
    same.status = "running"
    same.conclude("cooled")
    assert same.quiet_reason == "needs_more"
    long = table(tmp_path, [("user", "축제 부스 아이디어 줘")] + on_goal_talk(6))
    long.status = "running"
    long.conclude("long")
    assert long.concluded == "long"                    # the line-count backstop always sums up


# ------------------------------------------------------------------ the table's temperature (Heat)


def scores(*pairs):
    return {f"f{i}": Decision(desire=d, relevance=.6, novelty=n, thought="생각", interest="") for i, (d, n) in enumerate(pairs)}


def test_temperature_follows_the_keenest_friend_and_cools_only_after_falling_from_its_peak():
    h = Heat()
    assert h.observe(scores((1, .75), (.25, 0))) == pytest.approx(.9)       # the keenest friend sets the round
    h.observe(scores((.75, .5)))
    assert not h.cooled()                                                   # too few rounds to say
    h.observe(scores((.75, .75)))
    assert not h.cooled()                                                   # still warm
    h.observe(scores((.5, .25)))
    h.observe(scores((.5, .25)))
    assert h.cooled() and h.value < h.peak                                  # fell from its peak
    cold = Heat()
    for _ in range(3):
        cold.observe(scores((.25, .25)))
    assert cold.cooled()                                                    # never warmed up
    quiet = Heat()
    quiet.observe({"f": Decision(desire=1, relevance=1, novelty=1, thought="", interest="")})
    assert quiet.value == 0                                                 # no thought, no heat


def cool(c, rounds=4):
    for _ in range(rounds):
        c.heat.observe(scores((.25, .25)))


def warm(c, rounds=3):
    for _ in range(rounds):
        c.heat.observe(scores((1, .75)))


def test_a_cooling_table_gets_a_last_call_then_gathers_and_concludes():
    ideas = [node(i, last=i) for i in range(1, 5)]
    c = Compass()
    early = lines_of(*on_goal_talk(MIN_LINES["balanced"] - 1))
    cool(c)
    assert read(c, early, ideas).get("kind") is None                         # cooled, but below the floor
    lines = lines_of(*on_goal_talk(MIN_LINES["balanced"]))
    step = read(c, lines, ideas)
    assert step["kind"] == "last_call" and "큰 각도" in step["hint"] and "안1" not in step["hint"]   # never a buried side detail
    c.use(step, len(lines))
    assert read(c, lines, ideas).get("kind") is None                         # the last call is judged first
    cool(c, 1)
    for _ in range(GATHER_LINES):
        step = read(c, lines, ideas)
        assert step["kind"] == "gather"
        c.use(step, len(lines))
    assert read(c, lines, ideas)["kind"] == "conclude"


def test_a_table_that_warms_up_after_the_last_call_goes_on_and_a_warm_table_runs_past_the_old_line_count():
    ideas = [node(i) for i in range(1, 5)]
    c = Compass()
    warm(c)
    long_talk = lines_of(*on_goal_talk(GATHER_AFTER["balanced"] + 2))
    assert GATHER_AFTER["balanced"] + 2 < WARM_MAX["balanced"]
    assert read(c, long_talk, ideas)["stage"] == "develop"                   # lively: no fixed end at 16 lines
    cool(c)
    step = read(c, long_talk, ideas)
    assert step["kind"] == "last_call"
    c.use(step, len(long_talk))
    warm(c, 4)
    assert read(c, long_talk, ideas)["stage"] == "develop"                   # rekindled: goes on
    cool(c, 5)
    assert read(c, long_talk, ideas)["kind"] == "gather"                     # one last call per stretch, then it gathers


def test_a_table_that_stays_warm_still_ends_past_the_ceiling():
    """Crowd pilot 2026-12-16: JEV scored tables that recombined the same ideas as warm for 30+ lines; they never ended."""
    ideas = [node(i, last=i) for i in range(1, 5)]
    for drift in ("deep", "balanced", "wild"):
        c = Compass()
        warm(c)
        below = lines_of(*on_goal_talk(WARM_MAX[drift] - 1))
        assert read(c, below, ideas, drift=drift).get("kind") != "last_call"   # warm and below the ceiling: goes on
        lines = lines_of(*on_goal_talk(WARM_MAX[drift]))
        step = read(c, lines, ideas, drift=drift)
        assert step["kind"] == "last_call"                                       # never cooled, but long enough
        c.use(step, len(lines))
        warm(c, 2)                                                               # still warm after the last call
        for _ in range(GATHER_LINES):
            step = read(c, lines, ideas, drift=drift)
            assert step["kind"] == "gather"
            c.use(step, len(lines))
        assert read(c, lines, ideas, drift=drift)["kind"] == "conclude"
        c.new_stretch(lines[-1]["turn"])                                         # the user goes on: a fresh stretch
        assert read(c, lines, ideas, drift=drift).get("kind") is None


def test_the_last_call_answers_an_open_question_first_and_a_thin_stretch_skips_gathering():
    talk = on_goal_talk(MIN_LINES["deep"])
    talk[2] = ("sol", "그런데 비 오면 부스는 어떻게 해?")
    lines = lines_of(*talk)
    c = Compass()
    cool(c)
    step = read(c, lines, [node(1), node(2)], drift="deep")
    assert step["kind"] == "last_call" and "비 오면 부스는 어떻게 해?" in step["hint"]
    c.use(step, len(lines))
    cool(c, 1)
    thin = read(c, lines, [node(1)], drift="deep")
    assert thin["thin"] and thin["kind"] == "conclude"                       # one idea: nothing to gather
    plain = Compass()
    cool(plain)
    plain.call_now = True
    assert "아무도 안 본 큰 각도" in read(plain, lines_of(*on_goal_talk(3)), [node(1, last=3)])["hint"]
    assert plain.export()["cooled"] is True


def test_the_temperature_runs_on_through_the_table_and_a_new_stretch_only_resets_the_last_call(tmp_path):
    c = Compass()
    cool(c)
    c.use({"kind": "last_call"}, 5)
    value, rounds = c.heat.value, c.heat.rounds
    c.new_stretch(7)
    assert (c.heat.value, c.heat.rounds) == (value, rounds) and c.can_call() and not c.call_now


NEW_THINGS = ["종이비행기 날리기 대회를 열자", "즉석 사진관에 옛날 교복을 빌려 놓자", "타로 카드로 고민 상담을 해 주자",
              "솜사탕 기계를 대여해서 색깔별로 팔자", "방탈출 퍼즐을 교실 두 칸에 꾸미자", "선생님 캐리커처 그려 주는 코너 어때",
              "추억의 오락기를 중고로 구해 보자", "향수 만들기 체험은 재료비가 싸", "물총 과녁으로 음료 쿠폰을 걸자",
              "졸업생 인터뷰 영상을 틀어 놓자", "거꾸로 걷는 미로를 복도에 만들자", "라디오처럼 신청곡 받아서 틀어 주자"]
SAME_THING = ["비가 그치면 고백하고 원래 몸으로 돌아와", "고백하는 순간 비가 그치고 몸이 돌아와야 해", "원래 몸으로 돌아오려면 비가 그칠 때 고백해야지",
              "비가 그치는 건 고백했기 때문이고 몸도 돌아와", "몸이 돌아오는 순간에 고백하면 비가 그치겠네", "그치는 비를 보며 고백하면 원래 몸으로 돌아오지"]


def friends_say(texts):
    return lines_of(*[(FRIENDS[i % 3], text) for i, text in enumerate(texts)])


def test_the_same_things_in_other_words_cool_the_table_however_keen_jev_says_the_friends_are():
    """Live table 2026-12-16: 39 lines around one ending; JEV said "progressing" every time and the heat held at .65."""
    fresh, stale = friends_say(NEW_THINGS), friends_say(SAME_THING * 2)
    assert freshness(fresh, GOAL) > .9 and freshness(stale, GOAL) < .1
    for lines, cooled in ((fresh, False), (stale, True)):
        h = Heat()
        for n in range(1, len(lines) + 1):
            h.observe(scores((.7, .65)), freshness(lines[:n], GOAL))
        assert h.cooled() is cooled and h.export()["heat"] == round(freshness(lines, GOAL), 2) and h.export()["keen"] > .6
    c = Compass()
    c.heat = h
    assert read(c, stale, [node(i) for i in range(1, 5)], goal="비 오는 날 고백")["kind"] == "last_call"      # past the floor: one new angle first


def test_new_things_warm_the_table_again_and_words_of_the_goal_and_the_user_do_not_count():
    stale = [(FRIENDS[i % 3], t) for i, t in enumerate(SAME_THING * 2)]
    again = lines_of(*stale, ("user", "다른 부스 없을까"), *[(FRIENDS[i % 3], t) for i, t in enumerate(NEW_THINGS[:4])])
    assert freshness(lines_of(*stale)) < .1 and freshness(again) > .9
    assert freshness(lines_of(("user", "종이비행기 대회"), ("sol", "종이비행기 대회"))) is None   # only repeats the user: nothing to judge
    assert freshness([]) is None


def test_freshness_reads_english_by_whole_words():
    new = ["Rent a cotton candy machine", "Build an escape room with puzzles", "Offer tarot readings after lunch",
           "Set up retro arcade games", "Sell handmade perfume samples", "Project alumni interview videos"]
    same = ["Confess when the rain stops", "The rain stops because they confess", "Stop the rain, then confess"] * 3
    assert freshness(friends_say(new)) > .9 and freshness(friends_say(same)) < .1


def test_the_peak_is_the_most_recent_one():
    h = Heat()
    for _ in range(3):
        h.observe(scores((1, .75)))                                         # a hot stretch: peak .9
    for _ in range(3):
        h.observe(scores((.25, .25)))                                       # cools
    assert h.peak == pytest.approx(.9)                                      # falling keeps the last peak
    h.observe(scores((.75, .5)))                                            # warms a little: .65 over a cold table
    assert h.peak == h.value < .9                                           # the rise is the new, most recent peak
    for _ in range(2):
        h.observe(scores((.5, .5)))                                         # .5: a calm talk keeps rising to its own peak
    assert h.value < .55 and h.peak - h.value < .12 and not h.cooled()      # not held to the old hot stretch


def test_jev_reads_where_the_table_is_and_the_switch_removes_it(tmp_path):
    s = table(tmp_path, [("user", "축제 부스로 방탈출 카페를 하고 싶어."),
                         ("sol", "근데 방탈출은 별로야, 줄이 너무 길어져서 안 돼.")])
    view = s.table_view(for_jev=True)
    assert view["direction"].endswith("사용자의 바람과 친구의 반론을 잇기")
    assert "direction" not in s.table_view()                # the speaker gets the step as its move, not this label
    assert s.snapshot()["compass"]["next"] == "mediate"
    off = table(tmp_path, [("user", "축제 부스로 방탈출 카페를 하고 싶어.")], compass=False)
    assert off.compass_reading() is None and "direction" not in off.table_view(for_jev=True)
    assert off.snapshot()["compass"] is None


# ------------------------------------------------------------------ a live table (stand-in provider, no paid calls)

IDEAS = ["축제 부스에 즉석 사진관을 열자", "부스 앞에 보물찾기 지도를 붙이면 축제 동선이 생겨", "축제 부스에서 학생 밴드 신청곡을 받자",
         "부스 옆에 과학 실험 쇼를 하면 아이들이 모여", "축제 부스 메뉴로 수제 레몬에이드를 팔자", "부스마다 도장 찍기 스탬프 투어",
         "축제 부스에서 선생님 성대모사 대회", "부스 천장에 별자리 조명을 달자", "축제 부스로 중고 책 교환 시장", "부스에서 캐리커처를 그려 주자",
         "축제 부스 앞 미니 운동회", "부스에 소원 나무를 세우자", "축제 부스로 방탈출 미션", "부스에서 손글씨 엽서를 쓰자",
         "축제 부스 입구에 퀴즈 관문", "부스에 졸업생 인터뷰 영상", "축제 부스에서 식물 분양", "부스에서 보드게임 대회",
         "축제 부스 마지막에 불꽃 사진 이벤트", "부스에서 반 친구 칭찬 릴레이", "축제 부스 라디오 생방송", "부스에서 팔찌 만들기"]


class Varied(MockLLM):
    """The mock's decisions, with distinct on-goal lines so the idea board grows like a real table's."""

    def __init__(self, settings):
        super().__init__(settings)
        self.moves = []

    async def stream(self, agent, view, decision, session):
        move = (view.get("turn_shape") or {}).get("move")
        self.moves.append(move)
        async with self.counted(session, "speech"):
            text = IDEAS[(len(self.moves) - 1) % len(IDEAS)] + ("?" if move == "ask" else ".")
        yield text


def live_settings(tmp_path):
    return Settings(_env_file=None, data_dir=str(tmp_path), bstom_mode="mock", llm_api_key="", reevaluate_seconds=.05,
                    speech_cooldown=0, turn_pause_seconds=0, turn_reading_chars_per_second=0, brainstorm_pause_seconds=.05)


async def until(check, seconds=20):
    async def wait():
        while not check():
            await asyncio.sleep(.03)
    await asyncio.wait_for(wait(), seconds)


@pytest.mark.asyncio
async def test_a_live_table_gathers_concludes_waits_and_goes_on_after_continue(tmp_path):
    provider = Varied(live_settings(tmp_path))
    s = Session(GOAL, provider, provider.settings, conversation_style="focused", drift="deep")
    await s.start()
    try:
        await until(lambda: s.awaiting_user)
        assert s.quiet_reason == "concluded" and s.concluded == "gathered"     # the mock has no JEV scores: line count
        assert provider.moves[-2:] == ["gather", "gather"]                 # the last two lines narrowed; no extra line
        assert len(s.messages) < s.settings.max_autonomous_turns          # well before the line-count backstop
        assert s.outcome is not None
        spoken = len(provider.moves)
        await asyncio.sleep(.5)
        assert len(provider.moves) == spoken                               # waiting: no new line, no call
        await s.continue_conversation()
        await until(lambda: len(provider.moves) > spoken)
        assert s.concluded is None and not s.compass.handed and s.compass.gathered == 0   # a new round
    finally:
        await s.end("test")


class Unsure(Varied):
    """JEV answers, but no friend is sure of adding anything."""

    async def decide_all(self, session):
        session.decision_source = "jev"
        sure = len([m for m in session.messages if m.speaker != "user"]) < 4
        return {a.id: Decision(desire=.8 if sure else .2, relevance=.6, novelty=.5, thought="보탤 생각" if sure else "",
                               interest="부스") for a in session.agents}


@pytest.mark.asyncio
async def test_a_live_table_whose_friends_run_out_of_confidence_gets_a_last_call_then_concludes(tmp_path):
    provider = Unsure(live_settings(tmp_path))
    s = Session(GOAL, provider, provider.settings, conversation_style="focused", drift="balanced")
    await s.start()
    try:
        await until(lambda: s.awaiting_user)
        types = [e["type"] for e in s.events]
        assert s.concluded == "confidence" and "last_call" in provider.moves
        assert types.count("conversation_breath") == 1                     # the last call was the only carried-on line
        assert "table_heat" in types
    finally:
        await s.end("test")


class Cooling(Varied):
    """JEV answers with keen friends for a while, then the table cools down."""

    async def decide_all(self, session):
        session.decision_source = "jev"
        said = sum(m.speaker != "user" for m in session.messages)
        keen = said < 14
        return {a.id: Decision(desire=.75 if keen else .5, relevance=.6, novelty=.75 if keen else .1, thought="보탤 생각",
                               interest="부스") for a in session.agents}


@pytest.mark.asyncio
async def test_a_live_table_that_cools_gets_a_last_call_gathers_and_concludes(tmp_path):
    provider = Cooling(live_settings(tmp_path))
    s = Session(GOAL, provider, provider.settings, conversation_style="focused", drift="balanced")
    await s.start()
    try:
        await until(lambda: s.awaiting_user)
        assert s.quiet_reason == "concluded" and s.concluded == "cooled"
        assert provider.moves[-2:] == ["gather", "gather"] and provider.moves.count("last_call") == 1
        assert provider.moves.index("last_call") < len(provider.moves) - 2   # friends already waiting may finish first
        assert sum(m.speaker != "user" for m in s.messages) > 14           # went on while the table was warm
        assert s.snapshot()["compass"]["cooled"] is True
    finally:
        await s.end("test")


class Circling(Varied):
    """Friends who say one thing over and over while JEV keeps scoring them as keen (live table 2026-12-16)."""

    async def decide_all(self, session):
        session.decision_source = "jev"
        return {a.id: Decision(desire=.7, relevance=.6, novelty=.65, thought="보탤 생각", interest="부스") for a in session.agents}

    async def stream(self, agent, view, decision, session):
        self.moves.append((view.get("turn_shape") or {}).get("move"))
        async with self.counted(session, "speech"):
            text = SAME_THING[len(self.moves) % len(SAME_THING)] + "."
        yield text


@pytest.mark.asyncio
async def test_a_live_table_that_circles_ends_before_the_ceiling_even_if_jev_stays_keen(tmp_path):
    provider = Circling(live_settings(tmp_path))
    s = Session("비 오는 날 고백 장면", provider, provider.settings, conversation_style="focused", drift="wild")
    await s.start()
    try:
        await until(lambda: s.awaiting_user)
        heat = [e["data"] for e in s.events if e["type"] == "table_heat"]
        assert heat[-1]["heat"] < .5 and heat[-1]["keen"] > .6
        assert sum(m.speaker != "user" for m in s.messages) < WARM_MAX["wild"]
    finally:
        await s.end("test")


# ------------------------------------------------------------------ widen: stacking details on one side branch

FOOD = "세상에서 가장 맛있는 음식이 뭘까"
OPENING = [("mio", "배고플 때 먹는 따뜻한 국물 첫 숟가락이 최고야"), ("naru", "땀 흘리고 마시는 차가운 얼음물 한 모금도 짜릿해"),
           ("sol", "결국 결핍됐을 때 들어가는 첫 입이 제일 맛있는 거네")]
SIDE = [("mio", "입안을 리셋해 주는 상큼한 레몬 셔벗이면 만족하겠네"), ("sol", "식사 끝에 얼려 둔 레몬 셔벗을 씹으면 새 맛이 열려"),
        ("naru", "살얼음 레몬 셔벗이 제일 맛있는 한 끼야"), ("mio", "똠얌꿍처럼 차가움을 한 그릇에 묶으면 어떨까"),
        ("sol", "뜨거운 똠얌 국물 마시고 차가운 면을 건져 먹으면 가장 맛있어")]   # still mentions the goal: no bridge


def test_stacking_details_on_one_side_branch_gets_widened_back_to_the_goal():
    lines = lines_of(*OPENING, *SIDE)
    c = Compass()
    step = read(c, lines, [node(i) for i in range(1, 5)], goal=FOOD)
    assert step["kind"] == "widen" and "레몬" in step["hint"] and "셔벗" in step["hint"]
    c.use(step, len(lines))
    assert read(c, lines, [node(i) for i in range(1, 5)], goal=FOOD).get("kind") != "widen"   # cooldown
    assert read(Compass(), lines, [node(i) for i in range(1, 5)], goal=FOOD, drift="deep").get("kind") != "widen"


def test_a_topics_own_axis_from_the_opening_is_not_a_side_branch():
    law = [("sol", "탄핵 소추를 두고 사법부 책임을 물어야 한다는 주장과 독립 침해라는 반론이 맞서"),
           ("mio", "법관의 재판 독립을 흔드는 선례가 될까 걱정이야"), ("naru", "찬성 쪽에선 위법 여부를 따져 책임을 묻자고 해")]
    more = [("sol", "독립을 지키면서 책임을 묻는 요건부터 따져 보자"), ("mio", "기준을 공개 검증하면 책임 추궁의 틀이 서"),
            ("naru", "독립 훼손 시비를 피하는 절차가 필요해"), ("sol", "책임과 독립을 같이 지키는 청문회 방식은 어때"),
            ("mio", "독립성 침해 없이 책임을 가리자")]
    step = read(Compass(), lines_of(*law, *more), [node(i) for i in range(1, 5)], goal="조희대 탄핵 소추에 대해 어떻게 생각해?")
    assert step.get("kind") != "widen"


def test_widening_is_limited_per_stretch_and_starts_over_with_the_user():
    lines = lines_of(*OPENING, *SIDE)
    c = Compass()
    c.widened = WIDEN_MAX
    assert read(c, lines, [node(i) for i in range(1, 5)], goal=FOOD).get("kind") != "widen"
    c.new_stretch()
    assert c.widened == 0
    short = lines_of(*OPENING[:FRAME_LINES - 1], *SIDE)
    assert read(Compass(), short, [node(i) for i in range(1, 5)], goal=FOOD).get("kind") != "widen"   # frame not set yet


# ------------------------------------------------------------------ spread: a relay that grows one opinion only

def relay(back_to=None):
    talk = [("mio", "축제 부스로 교실 방탈출 게임을 만들자"), ("naru", "축제 부스에서 즉석 사진관을 열면 어때"),
            ("sol", "축제 부스로 떡볶이 가게 하자"), ("mio", "축제 부스 떡볶이에 치즈를 올리면 좋겠어"),
            ("naru", "축제 부스 떡볶이를 컵에 담아 팔자"), ("sol", "축제 부스 떡볶이 맵기 단계를 고르게 하자"),
            ("mio", "축제 부스 떡볶이 세트로 할인해 주자")]
    lines = lines_of(*talk)
    for line in lines[3:]:
        line["links_to"] = line["turn"] - 1        # each line only takes the line right before it
    if back_to:
        lines[-1]["links_to"] = back_to
    return lines


def test_a_relay_on_one_opinion_spreads_detail_to_the_most_different_earlier_idea():
    c = Compass()
    step = read(c, relay(), [node(i) for i in range(1, 8)])
    assert step["kind"] == "spread" and "사진관" in step["hint"] and step["reply_to"] == "m2"
    c.use(step, 7)
    assert read(c, relay(), [node(i) for i in range(1, 8)]).get("kind") != "spread"      # cooldown
    c.used.clear()
    c.spread = 2
    assert read(c, relay(), [node(i) for i in range(1, 8)]).get("kind") != "spread"      # at most twice per stretch
    c.new_stretch()
    assert c.spread == 0


def test_going_back_to_another_idea_is_not_a_relay():
    assert read(Compass(), relay(back_to=1), [node(i) for i in range(1, 8)]).get("kind") != "spread"
