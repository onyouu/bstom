"""Per-turn variety for free chat: uneven lengths, rotating moves, no repeated tics.

Real friends talk in short, uneven turns. Each turn gets a length shape and a move,
chosen so the same pattern does not repeat back to back. The hard character cap
backs up the prompt, and `tidy_cut` trims an over-long turn at a sentence end.
"""
import random
import re

# name: (instruction, hard character cap, weight)
SHAPES = {
    "quip": ("짧은 반응 한마디에 아주 작은 생각 하나. 25자 안쪽.", 45, 25),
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
}

# Habits the model falls into; always steer away from them.
TICS = ("진짜 신기해", "만만치 않", "빼놓을 수 없", "세지 않아")

_END = re.compile(r"[.!?…~](?=\s|$)|[.!?…~]$")


def pick_shape(recent_shapes, rng=random):
    names = list(SHAPES)
    if recent_shapes and recent_shapes[-1] == "two":
        names.remove("two")  # never two long-ish turns in a row
    return rng.choices(names, weights=[SHAPES[n][2] for n in names])[0]


def pick_move(recent_moves, message_count, rng=random):
    blocked = set(recent_moves[-3:])
    if message_count < 4:
        blocked |= {"pick", "tease"}  # nothing to pick from or tease yet
    choices = [m for m in MOVES if m not in blocked] or list(MOVES)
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
    notes.append("앞 사람 말을 그대로 받아 '○○면 △△도'로 새 후보 이름만 하나 더 대는 릴레이는 하지 마.")
    return notes


def turn_shape(recent, recent_shapes, recent_moves, message_count, rng=random):
    shape = pick_shape(recent_shapes, rng)
    move = pick_move(recent_moves, message_count, rng)
    return {"shape": shape, "move": move, "length": SHAPES[shape][0], "cap": SHAPES[shape][1],
            "move_hint": MOVES[move], "avoid": repetition_notes(recent)}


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
