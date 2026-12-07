"""Per-turn variety for free chat: uneven lengths, rotating moves, no repeated tics.

Real friends talk in short, uneven turns. Each turn gets a length shape and a move,
chosen so the same pattern does not repeat back to back. The hard character cap
backs up the prompt, and `tidy_cut` trims an over-long turn at a sentence end.
"""
import random
import re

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
}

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

# How far a table may wander from its topic and the user's questions.
# moves: which moves a turn may draw; anchor_after: lines since the user spoke before a turn is
# pulled back (0 = every turn, None = never); fit: (relevance, novelty) weights for picking a speaker.
DRIFT = {
    "deep": {"moves": ("build", "try", "pick", "branch"), "anchor_after": 0, "fit": (1.5, .5)},
    "balanced": {"moves": ("build", "twist", "try", "tease", "reframe", "pick", "branch"), "anchor_after": 3, "fit": (1, 1)},
    "wild": {"moves": tuple(MOVES), "anchor_after": None, "fit": (.7, 1.3)},
}
ANCHOR = {
    "deep": ("주제와 사용자가 물은 것에 바로 붙어서 말해. 새 방향으로 틀지 말고, 지금 생각이 왜 좋은지나 "
             "실제로 어떻게 하는지를 더 구체적으로. 작은 규칙이나 장면 묘사만 계속 늘리지는 마."),
    "balanced": "이야기가 꽤 퍼졌어. 사용자가 물은 것이나 주제로 한 걸음 돌아와서, 지금까지 나온 생각과 이어 줘.",
}


def drift_fit(drift, relevance, novelty):
    wr, wn = DRIFT.get(drift, DRIFT["balanced"])["fit"]
    return wr * relevance + wn * novelty


# Habits the model falls into; always steer away from them.
TICS = ("진짜 신기해", "만만치 않", "빼놓을 수 없", "세지 않아")

REPLACE = re.compile(r"(대신|말고|차라리|보단|보다는|아예 .{0,8}(하자|바꾸))")
_END = re.compile(r"[.!?…~](?=\s|$)|[.!?…~]$")


def pick_shape(recent_shapes, rng=random):
    names = list(SHAPES)
    if recent_shapes and recent_shapes[-1] == "two":
        names.remove("two")  # never two long-ish turns in a row
    return rng.choices(names, weights=[SHAPES[n][2] for n in names])[0]


def pick_move(recent_moves, message_count, rng=random, drift="wild"):
    allowed = DRIFT.get(drift, DRIFT["balanced"])["moves"]
    blocked = set(recent_moves[-3:])
    if message_count < 4:
        blocked |= {"pick", "tease"}  # nothing to pick from or tease yet
    elif drift != "wild" and "branch" in allowed and not {"branch", "follow"} & set(recent_moves[-4:]):
        return "branch"  # one thread never runs more than a few lines before a new kind of idea comes in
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
    notes.append("쓰지 말 입버릇: " + ", ".join(used or TICS))
    notes.append("감탄·맞장구·'딱 좋겠다' 같은 평가만으로 끝내지 마. 새 방법·이유·반론, 아니면 앞 안을 더 구체적으로 다듬는 것 중 하나는 담아.")
    if sum(bool(REPLACE.search(line)) for line in lines[-2:]) == 2:
        # 22.6% of v20 lines swap the previous idea out ('대신/말고/차라리'); 79/300 tables did it 3 lines running.
        notes.append("최근 말들이 앞 안을 갈아치우기만 했어. 이번엔 '대신·말고·차라리'로 바꾸지 말고, 앞 안에서 살릴 부분을 짚어 이어서 다듬어.")
    notes.append("앞 사람 말을 그대로 받아 '○○면 △△도'로 새 후보 이름만 하나 더 대는 릴레이는 하지 마.")
    return notes


def steer(signals, recent_moves):
    """A move the table's shape calls for, read from the ledger (no model call), or None.

    An objection nobody has answered comes first: the idea gets fixed under real conditions instead of being
    dropped. Then a table circling one point widens its view. Then, now and then, a promising idea is checked
    against the conditions it would have to work under."""
    signals = signals or {}
    if signals.get("objection") and recent_moves[-1:] != ["refine"]:
        o = signals["objection"]
        return "refine", (f"{o['name']}가 ‘{o['idea']}’에 ‘{o['objection']}’라고 짚었어. 그 안을 버리거나 다른 안으로 갈아타지 말고, "
                          "이 반론을 풀 방법을 붙여 안을 고쳐. 실제로 하려면 확인해야 할 조건(누가·언제·어디서·순서·비용·안전 등) 하나도 짚어.")
    if signals.get("narrow") and "widen" not in recent_moves[-5:]:
        return "widen", (f"최근 몇 마디가 ‘{signals['narrow']}’ 언저리에서 방법만 바꿔 가며 맴돌았어. 지금 안을 깎아내리지 말고 한 걸음 물러서서, "
                         "아직 안 본 쪽 하나를 주제에 맞게 꺼내: 이 일이 생기는 다른 원인, 다른 대상·시간·장소, 결과를 어떻게 재고 확인할지 같은 것. "
                         "'다른 원인도 볼까?'처럼 자연스럽게 시야를 넓혀.")
    if signals.get("untested") and "refine" not in recent_moves[-6:]:
        return "refine", ("지금까지 나온 안 중 가장 해볼 만한 하나를 골라, 실제로 적용하려면 확인해야 할 조건(사람·순서·시간·비용·안전 등) 하나를 짚고 "
                          "그에 맞게 안을 다듬어. 새 후보를 하나 더 대는 건 이번엔 하지 마.")
    return None


def turn_shape(recent, recent_shapes, recent_moves, message_count, rng=random, drift="wild", since_user=0, signals=None):
    shape = pick_shape(recent_shapes, rng)
    following = any(m.get("speaker") == "user" for m in recent) and 1 <= since_user <= FOLLOW_USER
    steered = None if following else steer(signals, recent_moves)
    move = "follow" if following else steered[0] if steered else pick_move(recent_moves, message_count, rng, drift)
    hint = FOLLOW_HINT if following else steered[1] if steered else MOVES[move]
    anchor_after = DRIFT.get(drift, DRIFT["balanced"])["anchor_after"]
    # Widening already says where to look; pulling back to the user's question in the same turn would undo it.
    anchor = ANCHOR.get(drift) if not following and move != "widen" and anchor_after is not None and since_user >= anchor_after else None
    return {"shape": shape, "move": move, "length": SHAPES[shape][0], "cap": SHAPES[shape][1],
            "move_hint": hint, "anchor": anchor, "avoid": repetition_notes(recent)}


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
