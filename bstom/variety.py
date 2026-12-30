"""Per-turn variety for free chat: uneven lengths, rotating moves, no repeated tics.

Real friends talk in short, uneven turns. Each turn gets a length shape and a move,
chosen so the same pattern does not repeat back to back. The hard character cap
backs up the prompt, and `tidy_cut` trims an over-long turn at a sentence end.
"""
import random
import re

from .quotes import quoted

# name: (instruction, hard character cap, weight)
SHAPES = {
    "quip": ("짧은 한마디에 새 방법·이유·허점 중 하나. 25자 안쪽.", 45, 25),
    "short": ("한 문장만. 20~50자.", 75, 45),
    "two": ("짧은 두 문장. 50~90자.", 115, 30),
}

MOVES = {
    "build": "방금 나온 생각에 구체적인 장면이나 방법을 하나 얹어 키워.",
    "twist": "앞에 나온 생각 하나를 반대로 뒤집거나 조건 하나를 바꿔 봐.",
    "leap": "엉뚱하지만 이어지는 다른 분야나 상황으로 확 점프해.",
    "try": "'이거 해 보자'처럼 지금 바로 해볼 수 있는 작은 방법으로 바꿔.",
    "tease": "친구 말에 장난스럽게 태클 걸거나 웃긴 허점을 짚고, 살릴 방법도 살짝.",
    "reframe": "질문 자체를 다르게 봐. 누구에게, 언제, 왜 좋은지를 뒤집어.",
    "pick": "지금까지 나온 것 중 제일 재밌는 걸 하나 다시 꺼내 비틀어.",
    # Judges kept reading the old wording ("don't reuse the same object/place/means") as prop churn:
    # stamps, stickers, sticky notes replacing each other without the idea moving (v22 review of 205 reasons).
    "branch": ("지금 안을 버리지 말고, 아직 안 다룬 측면(사람·협업·시간대·가격·경험 등) 하나를 주제나 사용자 질문에 맞게 보태. "
               "도구·소품 이름만 바꾸는 건 새 방법이 아니야."),
    # Phase 2: moves the three thinking modes need that the table had no word for.
    "combine": "서로 다른 친구가 낸 생각 둘을 합쳐 둘 다 없던 새 안 하나로 만들어. 나란히 붙이지 말고, 합치면 뭐가 새로 생기는지 말해.",
    "why": "왜 그런지 한 단계 더 파고들어. 겉으로 보이는 문제 아래의 진짜 원인이나 숨은 전제 하나를 짚어.",
    "hypothesis": "확인할 수 있는 가설 하나를 세워('만약 ~라면 ~일 거야, ~로 확인할 수 있어'). 다른 설명이 있으면 둘을 견줘.",
    "challenge": "앞 생각의 중요한 약점이나 반례 하나를 이유와 함께 짚어. 결과를 바꾸지 못하는 사소한 흠 말고.",
    "revise": "네 앞 생각에 온 반론을 받아, 맞는 부분은 인정하고 고친 안을 말해. 납득이 안 되면 새 근거로 지키거나 판단을 보류해.",
    "react": "짧고 자연스럽게 반응해. 이유 한 조각이면 충분해.",
    "ask": "사용자만 아는 정보가 있어야 더 나아갈 수 있어. 꼭 필요한 것 하나만 사용자에게 짧게 물어봐.",
}
# What JEV reads when it picks a move: a label, not the speaker's full instruction (keeps the call small).
MOVE_LABELS = {"build": "앞 생각에 구체적 방법 얹기", "twist": "조건 하나 바꾸거나 뒤집기", "leap": "먼 분야·상황으로 점프",
               "try": "바로 해볼 작은 확인", "tease": "장난스러운 태클과 살릴 방법", "reframe": "질문 자체를 다르게 보기",
               "pick": "앞서 나온 좋은 생각 다시 꺼내기", "branch": "안 다룬 측면 새로 열기", "combine": "다른 친구 생각 둘을 합치기",
               "why": "왜 그런지·진짜 원인 파기", "hypothesis": "확인할 가설·반례 세우기", "challenge": "중요한 약점·반례 짚기",
               "revise": "반론 받아 자기 생각 고치기", "react": "짧은 반응", "ask": "사용자만 아는 정보 하나 묻기"}
# Moves a turn takes only when the moment calls for it (JEV or a flow redirect picks them), never at random.
SITUATIONAL = {"revise", "ask", "react"}

# The two friend lines right after the one who answered the user stay on what the user said: the user is the
# reason the table exists, so a user's line gets more than one quick reply before the friends drift on.
# Staying on the user's line is not the same as agreeing with it: each friend judges it by their own yardstick.
FOLLOW_USER = 2
FOLLOW_HINT = ("사용자의 마지막 말에 이미 한 친구가 답했어. 사용자 말에 대한 네 진짜 생각을 하나 보태. "
               "네 기준으로 판단해서 괜찮으면 왜 괜찮은지 구체적으로, 별로면 이유를 들어 솔직하게. "
               "앞 친구 답을 따라 맞장구치지 말고, 사용자 말과 상관없는 쪽으로 새지도 마.")
USER_REPLY_HINT = ("사용자 말에 먼저 반응해. 질문이면 답부터. 의견이나 제안이면 네 기준으로 판단해서, "
                   "정말 괜찮으면 왜 좋은지 구체적으로 받고, 네 생각과 다르면 이유를 들어 솔직하고 다정하게 말해. "
                   "사용자 말이라고 무조건 맞춰 주지 마.")

# The three thinking modes. moves: what a turn may do (JEV picks one each turn; the local fallback draws one);
# fit: (relevance, novelty) weights for picking a speaker; about: what the mode is for, said to JEV and the speaker.
# No mode runs a fixed sequence: a mode changes which moves are on offer and how a stuck table is moved on.
DRIFT = {
    "deep": {"moves": ("why", "hypothesis", "challenge", "build", "reframe", "revise", "pick", "try", "react"),
             "fit": (1.5, .5),
             "about": "심층: 핵심 문제의 원인과 인과를 파고들고, 숨은 가정을 점검하고, 확인할 수 있는 가설과 반례를 다룬다. "
                      "버튼 색·글자 크기 같은 작은 세부를 고치는 건 깊이가 아니다(사용자가 그 세부를 직접 물은 경우는 예외)."},
    "balanced": {"moves": ("build", "combine", "challenge", "twist", "reframe", "pick", "branch", "try", "revise", "tease", "react"),
                 "fit": (1, 1),
                 "about": "결합: 여러 가지를 열고, 서로 다른 친구의 생각을 합치고, 중요한 반론으로 다듬는다. "
                          "사용자 조건과 아이디어를 잇고 잊힌 좋은 생각을 다시 꺼낸다."},
    "wild": {"moves": ("leap", "reframe", "branch", "twist", "combine", "build", "tease", "pick", "hypothesis", "react"),
             "fit": (.7, 1.3),
             "about": "발산: 먼 분야를 잇고, 전제를 뒤집고, 새 가지를 연다. 주제에서 잠시 멀어져도 되지만 말마다 새 가능성이 하나는 있어야 한다. "
                      "직전 말의 단어만 이어 붙이며 멀어지는 연상은 발산이 아니다."},
}
ANCHOR = {
    "deep": ("사용자의 핵심 질문에 붙어서 말해. 왜 그런지, 무엇이 원인인지, 어떤 가정이 깔렸는지를 파고들어. "
             "작은 규칙·장면·문구만 늘리는 건 깊어지는 게 아니야."),
    "balanced": "이야기가 꽤 퍼졌어. 사용자가 물은 것이나 주제로 한 걸음 돌아와서, 지금까지 나온 생각과 이어 줘.",
    "wild": "연상만 이어지며 멀어지고 있어. 주제와 잇는 고리를 하나 보여주거나, 지금 나온 것 중 새 가능성이 있는 하나를 붙잡아.",
}
# A table that is not moving forward is moved on by its mode: wild opens new ground, balanced combines,
# deep digs for the cause. (flow, mode) -> (move, hint). Flows come from JEV's reading or the idea board.
REDIRECT = {
    "repeating": {"wild": ("leap", "같은 생각이 말만 바꿔 돌고 있어. 그 생각은 놔두고, 아직 아무도 안 간 다른 쪽(다른 분야·대상·상황) 하나로 가."),
                  "balanced": ("combine", "같은 생각이 되풀이되고 있어. 지금까지 나온 서로 다른 생각 둘을 합쳐 새 안을 만들거나, 아직 안 다룬 측면 하나를 열어."),
                  "deep": ("why", "같은 주장이 되풀이되고 있어. 그게 왜 맞는지·틀리는지 근본 원인이나 숨은 가정 하나를 파고들어. 같은 결론을 다시 말하지 마.")},
    "circling": {"wild": ("leap", "예전에 한 이야기로 새 근거 없이 돌아오고 있어. 그 이야기 말고 아직 안 간 쪽으로 가."),
                 "balanced": ("combine", "예전에 한 이야기로 새 근거 없이 돌아오고 있어. 다시 꺼낼 거면 다른 생각과 합쳐서 무엇이 달라지는지 보여줘."),
                 "deep": ("hypothesis", "예전에 한 이야기로 새 근거 없이 돌아오고 있어. 다시 볼 거면 확인할 수 있는 가설이나 반례로 무엇이 달라지는지 보여줘.")},
    "detail": {"wild": ("leap", "작은 세부(색·문구·도구) 손질에 빠져 있어. 세부는 놔두고 목적을 크게 바꿀 다른 가능성 하나로 가."),
               "balanced": ("branch", "작은 세부(색·문구·도구) 손질에 빠져 있어. 사용자의 원래 목적으로 한 단계 올라가서, 그 목적에 더 크게 영향을 주는 쪽을 말해."),
               "deep": ("why", "작은 세부(색·문구·도구) 손질에 빠져 있어. 사용자의 원래 목적에서 진짜 문제가 무엇인지, 왜 그런지로 돌아가.")},
    "drifting": {"wild": ("branch", ANCHOR["wild"]),
                 "balanced": ("pick", "연상만 이어지며 멀어지고 있어. 주제로 돌아와서 앞에서 나온 좋은 생각과 이어 줘."),
                 "deep": ("why", "이야기가 핵심 질문에서 멀어졌어. 핵심 질문으로 돌아와 원인을 파고들어.")},
    "needs_user": {mode: ("ask", MOVES["ask"]) for mode in ("wild", "balanced", "deep")},
}
STALE = {"repeating", "circling", "detail", "drifting"}

# v22 modes, kept verbatim for thinking_engine=False (old-vs-new comparison and rollback).
LEGACY_DRIFT = {
    "deep": {"moves": ("build", "try", "pick", "branch"), "anchor_after": 0},
    "balanced": {"moves": ("build", "twist", "try", "tease", "reframe", "pick", "branch"), "anchor_after": 3},
    "wild": {"moves": ("build", "twist", "leap", "try", "tease", "reframe", "pick", "branch"), "anchor_after": None},
}
LEGACY_ANCHOR = {
    "deep": ("주제와 사용자가 물은 것에 바로 붙어서 말해. 새 방향으로 틀지 말고, 지금 생각이 왜 좋은지나 "
             "실제로 어떻게 하는지를 더 구체적으로. 작은 규칙이나 장면 묘사만 계속 늘리지는 마."),
    "balanced": "이야기가 꽤 퍼졌어. 사용자가 물은 것이나 주제로 한 걸음 돌아와서, 지금까지 나온 생각과 이어 줘.",
}

def drift_fit(drift, relevance, novelty):
    wr, wn = DRIFT.get(drift, DRIFT["balanced"])["fit"]
    return wr * relevance + wn * novelty


# Habits the model falls into; always steer away from them.
TICS = ("진짜 신기해", "만만치 않", "빼놓을 수 없", "세지 않아")

REPLACE = re.compile(r"(대신|말고|차라리|보단|보다는|아예 .{0,8}(하자|바꾸)|\b(?:instead|rather than)\b)", re.I)
_END = re.compile(r"[.!?…~](?=\s|$)|[.!?…~]$")


def pick_shape(recent_shapes, rng=random):
    names = list(SHAPES)
    if recent_shapes and recent_shapes[-1] == "two":
        names.remove("two")  # never two long-ish turns in a row
    return rng.choices(names, weights=[SHAPES[n][2] for n in names])[0]


def pick_move(recent_moves, message_count, rng=random, drift="wild"):
    """The local fallback when JEV gave no move: any move of the mode not used in the last three turns.

    No move is forced on a schedule (the old 'branch every few lines' rule is gone): a table that stops moving
    is moved on by its flow (REDIRECT), and a table that is moving is left alone."""
    allowed = [m for m in DRIFT.get(drift, DRIFT["balanced"])["moves"] if m not in SITUATIONAL]
    blocked = set(recent_moves[-3:])
    if message_count < 6:
        blocked |= {"pick", "tease", "combine"}  # nothing to pick from, tease or combine yet
    choices = [m for m in allowed if m not in blocked] or [m for m in allowed if m not in ("pick", "tease")] or list(allowed)
    return rng.choice(choices)


def _edge_words(texts):
    starts, ends = [], []
    for text in texts:
        words = text.split()
        if words:
            starts.append(words[0])
            ends.append(words[-1].rstrip(".!?…~"))
    return starts, ends


def repetition_notes(recent):
    """Concrete things the next line should avoid, read from the recent agent lines."""
    lines = [m["text"] for m in recent if m.get("speaker") != "user" and m.get("text")][-5:]
    notes = []
    starts, ends = _edge_words(lines)
    if starts:
        notes.append("최근 시작 표현 피하기: " + ", ".join(dict.fromkeys(starts)))
    if ends:
        notes.append("최근 끝맺음 피하기: " + ", ".join(dict.fromkeys(ends)))
    if sum(line.rstrip().endswith("?") for line in lines[-3:]) >= 2:
        notes.append("이번엔 질문으로 끝내지 마.")
    used = [t for t in TICS if any(t in line for line in lines)]
    if used:  # the full list is a standing rule (prompts.STANDING_RULES); a tic actually used is named again
        notes.append("쓰지 말 입버릇: " + ", ".join(used))
    if sum(bool(REPLACE.search(line)) for line in lines[-2:]) == 2:
        # 22.6% of v20 lines swap the previous idea out ('대신/말고/차라리'); 79/300 tables did it 3 lines running.
        notes.append("최근 말들이 앞 안을 갈아치우기만 했어. 이번엔 '대신·말고·차라리'로 바꾸지 말고, 앞 안에서 살릴 부분을 짚어 이어서 다듬어.")
    # The praise-only and '○○면 △△도' relay rules hold for every line, so they live in prompts.STANDING_RULES
    # (the cached system text) instead of being repeated here each turn.
    return notes


def steer(signals, recent_moves):
    """A move the table's shape calls for, read from the ledger (no model call), or None.

    An objection nobody has answered comes first: the idea gets fixed under real conditions instead of being
    dropped. Then a table circling one point widens its view. Then, now and then, a promising idea is checked
    against the conditions it would have to work under."""
    signals = signals or {}
    if signals.get("objection") and recent_moves[-1:] != ["refine"]:
        o = signals["objection"]
        return "refine", (f"{o['name']}가 {quoted(o['idea'])}에 {quoted(o['objection'])}라고 짚었어. 그 안을 버리거나 다른 안으로 갈아타지 말고, "
                          "이 반론을 풀 방법을 붙여 안을 고쳐. 실제로 하려면 확인해야 할 조건(누가·언제·어디서·순서·비용·안전 등) 하나도 짚어.")
    if signals.get("narrow") and "widen" not in recent_moves[-5:]:
        return "widen", (f"최근 몇 마디가 {quoted(signals['narrow'])} 언저리에서 방법만 바꿔 가며 맴돌았어. 지금 안을 깎아내리지 말고 한 걸음 물러서서, "
                         "아직 안 본 쪽 하나를 주제에 맞게 꺼내: 이 일이 생기는 다른 원인, 다른 대상·시간·장소, 결과를 어떻게 재고 확인할지 같은 것. "
                         "'다른 원인도 볼까?'처럼 자연스럽게 시야를 넓혀.")
    if signals.get("untested") and "refine" not in recent_moves[-6:]:
        return "refine", ("지금까지 나온 안 중 가장 해볼 만한 하나를 골라, 실제로 적용하려면 확인해야 할 조건(사람·순서·시간·비용·안전 등) 하나를 짚고 "
                          "그에 맞게 안을 다듬어. 새 후보를 하나 더 대는 건 이번엔 하지 마.")
    return None


def legacy_pick_move(recent_moves, message_count, rng=random, drift="wild"):
    allowed = LEGACY_DRIFT.get(drift, LEGACY_DRIFT["balanced"])["moves"]
    blocked = set(recent_moves[-3:])
    if message_count < 4:
        blocked |= {"pick", "tease"}
    elif drift != "wild" and "branch" in allowed and not {"branch", "follow"} & set(recent_moves[-4:]):
        return "branch"
    choices = [m for m in allowed if m not in blocked] or [m for m in allowed if m not in ("pick", "tease")] or list(allowed)
    return rng.choice(choices)


def legacy_turn_shape(recent, recent_shapes, recent_moves, message_count, rng=random, drift="wild", since_user=0, signals=None):
    """The v22 turn shape, unchanged (thinking_engine=False)."""
    shape = pick_shape(recent_shapes, rng)
    following = any(m.get("speaker") == "user" for m in recent) and 1 <= since_user <= FOLLOW_USER
    steered = None if following else steer(signals, recent_moves)
    move = "follow" if following else steered[0] if steered else legacy_pick_move(recent_moves, message_count, rng, drift)
    hint = FOLLOW_HINT if following else steered[1] if steered else MOVES[move]
    anchor_after = LEGACY_DRIFT.get(drift, LEGACY_DRIFT["balanced"])["anchor_after"]
    anchor = LEGACY_ANCHOR.get(drift) if not following and move != "widen" and anchor_after is not None and since_user >= anchor_after else None
    return {"shape": shape, "move": move, "length": SHAPES[shape][0], "cap": SHAPES[shape][1],
            "move_hint": hint, "anchor": anchor, "avoid": repetition_notes(recent)}


def turn_shape(recent, recent_shapes, recent_moves, message_count, rng=random, drift="wild", since_user=0, signals=None,
               move=None, flow="progressing", table=None, redirected_lately=False, compass=None):
    """This turn's length, move and direction.

    move: JEV's pick for this turn (None or "auto" = draw one locally). flow: how the table is moving
    (progressing / repeating / circling / detail / drifting / needs_user). table: idea-board slices (a pair worth
    combining, ideas already worn out). A stuck flow is answered by the mode's redirect, once; a redirect that did
    not work is not repeated every turn (redirected_lately), the table is then allowed to rest instead.
    compass: the invisible hand's step for this turn (compass.py), or None. Mediating between the user and a
    friend, and deciding when the user asked for it, come before everything (they are about the user's line); its other steps come after following the
    user and a redirect, and before the ledger's own steer.
    """
    table = table or {}
    mode = DRIFT.get(drift, DRIFT["balanced"])
    mediating = bool(compass) and compass.get("kind") in ("mediate", "decide")
    following = not mediating and any(m.get("speaker") == "user" for m in recent) and 1 <= since_user <= FOLLOW_USER
    redirect = (REDIRECT.get(flow, {}).get(drift) if not mediating and not following and flow != "progressing"
                and not redirected_lately else None)
    guided = compass if compass and compass.get("move") and (mediating or not (following or redirect)) else None
    steered = None if following or redirect or guided else steer(signals, recent_moves)
    if guided:
        name, hint = guided["move"], guided["hint"]
    elif following:
        name, hint = "follow", FOLLOW_HINT
    elif redirect:
        name, hint = redirect[0], redirect[1]
    elif steered:
        name, hint = steered
    else:
        name = move if move in mode["moves"] and move != "ask" else pick_move(recent_moves, message_count, rng, drift)
        hint = MOVES[name]
    if name == "combine" and table.get("pair"):
        a, b = table["pair"]
        hint += f" 예: {quoted(a)}와 {quoted(b)}."
    shape = pick_shape(recent_shapes, rng)
    # Length follows the move, not a blanket cap: a reaction is short; a combination, cause or revision needs room.
    if name in ("react", "ask"):
        shape = "quip" if name == "react" else "short"
    elif name in ("combine", "why", "hypothesis", "revise", "challenge", "mediate", "decide", "settle", "bridge", "widen", "spread", "last_call", "gather") and shape == "quip":
        shape = "short"
    # Pulling back toward the user's question is dynamic: deep stays on the core question every turn; balanced
    # comes back once the table has run a while or stopped moving; wild only when it drifts without new value.
    if following or name in ("widen",) or redirect or guided:
        anchor = None
    elif drift == "deep":
        anchor = ANCHOR["deep"]
    elif drift == "balanced":
        anchor = ANCHOR["balanced"] if since_user >= 3 and (flow != "progressing" or since_user >= 8) else None
    else:
        anchor = ANCHOR["wild"] if flow == "drifting" else None
    avoid = repetition_notes(recent)
    if table.get("explored") and flow in STALE:
        avoid.append("이미 충분히 다룬 것(그대로 되풀이하지 마): " + " / ".join(table["explored"]))
    return {"shape": shape, "move": name, "length": SHAPES[shape][0], "cap": SHAPES[shape][1], "move_hint": hint,
            "anchor": anchor, "avoid": avoid, "flow": flow, "redirect": bool(redirect),
            "compass": guided["kind"] if guided else None}


def has_sentence_end(text, minimum=8):
    return any(m.end() >= minimum for m in _END.finditer(text.rstrip()))


def tidy_cut(text, minimum=8):
    """Trim a capped line back to its last sentence end instead of mid-word."""
    text = text.rstrip()
    ends = [m.end() for m in _END.finditer(text)]
    if ends and ends[-1] == len(text):
        return text
    good = [e for e in ends if e >= minimum]
    if good:
        return text[:good[-1]].rstrip()
    space = text.rfind(" ")
    return (text[:space] if space >= minimum else text).rstrip(" ,") + "…"
