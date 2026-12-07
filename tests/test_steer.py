"""Turn moves read from the table's shape: widen a circling table, fix an idea after an objection, check reality.

All read from published lines (no model call), and none depends on the topic's words.
"""
from bstom.outcome import Ledger, fallback_outcome
from bstom.variety import steer, turn_shape


def ledger(friend_lines, topic="학교 급식 잔반 줄이기", user="급식 잔반을 줄일 방법을 찾고 싶어"):
    names = ["민트", "보라", "핑크"]
    lines = [{"speaker": "user", "name": "나", "text": user}]
    lines += [{"speaker": ["mint", "purple", "pink"][i % 3], "name": names[i % 3], "text": t} for i, t in enumerate(friend_lines)]
    return Ledger(lines, topic=topic)


CIRCLING = [
    "배식대 앞에 배식량 팻말을 세워서 조금만 받을 수 있게 하자.",
    "배식량 팻말에 숟가락 그림을 넣으면 한눈에 보이겠다.",
    "숟가락 그림 팻말 말고 손짓으로 배식량을 알려 주면 더 빠르지 않아?",
    "손짓은 바쁠 때 놓치니까 배식량 팻말 옆에 작은 그릇 샘플을 두자.",
    "그릇 샘플 옆에 배식량 단계를 적은 팻말 하나로 묶자.",
    "배식량 단계 팻말을 식판 색깔이랑 맞추면 헷갈리지 않겠다.",
]


def test_a_table_circling_one_point_is_told_which_word_to_step_back_from():
    word = ledger(CIRCLING).narrow()
    assert word in ("팻말", "배식량")
    move, hint = steer({"narrow": word}, [])
    assert move == "widen" and "다른 원인" in hint and word in hint
    # Once widened, the next few turns are left alone.
    assert steer({"narrow": word}, ["widen", "build"]) is None


def test_a_user_line_in_the_window_or_a_varied_table_is_not_circling():
    assert ledger(CIRCLING[:3] + CIRCLING[4:]).narrow() is None  # too few lines
    lines = ledger(CIRCLING[:3]).lines + [{"speaker": "user", "name": "나", "text": "팻말 좋다"}]
    assert Ledger(lines + ledger(CIRCLING[3:]).lines[1:], topic="급식").narrow() is None
    varied = ["남는 이유부터 설문으로 묻자.", "메뉴 구성을 학생 투표로 정하면 어때?", "잔반 무게를 반별로 재서 보여 주자.",
              "배식 시간이 짧아서 급하게 받는 걸 수도 있어.", "알레르기 표시가 안 보여서 남기는 경우도 있대.", "후식을 먼저 주면 밥을 남길까?"]
    assert ledger(varied).narrow() is None


def test_an_unanswered_objection_turns_into_fixing_the_idea_under_real_conditions():
    led = ledger(["식판에 칸마다 눈금 테이프를 붙여서 적정량을 보여 주자.",
                  "근데 식판 테이프는 세척하다가 다 떨어질 텐데."])
    objection = led.open_objection()
    assert objection and objection["name"] == "보라" and "테이프" in objection["idea"]
    move, hint = steer({"objection": objection, "narrow": "팻말"}, [])
    assert move == "refine" and "반론을 풀 방법" in hint and "조건" in hint  # the objection comes before widening
    assert led.unresolved_objections() and "T3 보라" in led.unresolved_objections()[0]


def test_ideas_never_checked_against_conditions_get_one_reality_check_now_and_then():
    loose = [f"{w} 아이디어도 재밌겠다." for w in ["노래", "그림", "스티커", "게임", "편지", "포스터", "영상", "퀴즈", "춤", "만화"]]
    led = ledger(loose)
    assert led.untested()
    assert steer({"untested": True}, [])[0] == "refine"
    assert steer({"untested": True}, ["refine", "build"]) is None
    grounded = loose[:-1] + ["실제로 하려면 누가 준비할지부터 정해야 해."]
    assert not ledger(grounded).untested()


def test_answering_the_user_always_wins_over_steering():
    recent = [{"speaker": "user", "text": "잔반 무게는 어떻게 재?"}, {"speaker": "mint", "text": "저울로 재자"}]
    shape = turn_shape(recent, [], [], 10, drift="balanced", since_user=1, signals={"narrow": "팻말"})
    assert shape["move"] == "follow"
    shape = turn_shape(recent[1:], [], [], 10, drift="balanced", since_user=6, signals={"narrow": "팻말"})
    assert shape["move"] == "widen" and shape["anchor"] is None


def test_the_ledger_wrap_up_keeps_disputed_points_and_the_lines_others_built_on():
    led = ledger(["식판에 칸마다 눈금 테이프를 붙여서 적정량을 보여 주자.",
                  "근데 식판 테이프는 세척하다가 다 떨어질 텐데.",
                  "눈금 테이프 대신 식판 칸에 눈금을 새기면 어때?",
                  "식판 칸 눈금이면 세척해도 남겠다."])
    out = fallback_outcome(led, "user")
    assert out["source"] == "ledger" and isinstance(out["highlights"], list) and out["next_steps"] == []
    assert all(isinstance(o, str) for o in out["open"])
