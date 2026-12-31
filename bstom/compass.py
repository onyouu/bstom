"""The invisible hand: a table-level coordinator that never speaks in the chat. No model call.

JEV picks who talks next one turn at a time, and each friend sees the lines around them. Nobody holds the
whole table in view: where it is in its arc, whether the user's wish and a friend's objection are pulling
apart, whether two friends are stuck on opposite sides, whether the talk has wandered off the goal. This
module reads that from the ledger and the idea board every turn (cheap, local) and, when something needs
coordinating, turns it into the next speaker's move. It adds no line, calls no model and takes no side: it
only decides what the next line should do, and the friend still says it in their own words.

What it coordinates, most urgent first:
0. decide   - the user asked the friends to choose from what is already there: each friend names a pick once, one
              line closes on the pick with more backing, and the round ends. No new branch, no last call. (Trial
              2026-12-30: asked to "pick one name", all three agreed within four lines, then a widen step told them
              to open another branch and ten more lines undid the choice.)
1. mediate  - a friend pushed back on what the user wants (their latest line, or an idea they picked): the
              next line looks for a way that keeps the user's wish and answers the concern.
2. settle   - friends split on one idea (one more backs it, someone objects): the next line names what the
              split turns on, judged against the goal, or a middle way.
3. bridge   - the last few lines no longer touch the goal: the next line builds a bridge back to it.
4. widen    - the last few lines keep stacking details on one side branch (the same specific words, which the
              goal and the user never used) while still mentioning the goal: the next line steps back to the goal
              and opens a different branch. Not in deep mode, where digging is what the user asked for. (Live
              tables 2026-12-15: a "tastiest food" table spent ten lines on one frozen-soup combo.)
4a. spread   - a relay: the last few lines each only take the line right before them and push it somewhere new,
              so one opinion grows in many directions while the other ideas of this stretch get no detail at all.
              The next line leaves that thread as it is and makes the most different earlier idea of this stretch
              concrete (or, with none, puts a different kind of answer next to it). The table should end with several ideas each worked out a little, not one idea
              with ten variants (user feedback 2026-12-15).
4b. last call - the table is cooling (Heat, below): before closing, one line looks at the goal from a big angle
              nobody took yet (or answers a question about the goal left hanging), never a buried side detail.
              If the table warms up again it goes on; if not, it gathers.
5. gather   - the table cooled and the last call did not rekindle it: narrow to what serves the goal (deep: the
              key cause; balanced: compare and combine; wild: the most promising leap).
6. conclude - after gathering, the table ends this round (engine.conclude): a summary card and the question
              whether to go on, the way YES AND's Sage closes a session. No friend line is spent on it.

When the round ends (Heat). YES AND asks each agent for a confidence score and ends when nobody clears the bar in
one round. BSTOM reads the same kind of score from JEV (desire and novelty, already given every round, no extra
call), and measures from the lines themselves how much of what was just said is new to the table: a table that
still brings new things goes on, one that keeps saying the same things in other words, or whose friends lose
interest, gets a last call, then converges, then concludes. The line counts are a
floor (no ending right after the user spoke), a ceiling (WARM_MAX: a table JEV keeps scoring warm while it circles
the same ideas still ends) and, without JEV (rules fallback, mock), the old fixed point.

The depth picked when the table opens (deep / balanced / wild) sets how many ideas count as enough, how long
the table roams before gathering and how far it may wander before it is bridged back. The goal is the
table's goal card when there is one, else the topic, plus the user's latest line. When the user moves on to another
question (JEV's intent new_topic), that question is the goal from then on. (Live table 2026-12-31: after "and what
do we have for dessert" every step still named the first topic, the main dish, and pulled the friends back to it.)
"""
import re

from .meaning import closeness
from .outcome import _OBJECT, _PROPOSE
from .quotes import quoted
from .thinking import short, terms

# A friend's reply that pushes back instead of building on (a counter-proposal is already a way through).
_PUSHBACK = re.compile(r"별로|안\s*돼|안\s*될|어렵|힘들|무리|반대(?!로)|글쎄|아닌\s*것\s*같|걱정|위험|문제는|문제야|"
                       r"won't work|not sure|I doubt|risky|the problem is", re.I)

# "One more look" while the table is choosing: a line (or a sentence in it) that opens with "잠깐" / "wait" and names
# what the picks skipped. Words that only say it went too fast name nothing.
_HOLD = re.compile(r"(?:^|[.!?…~]\s+)\W*((?:잠깐만?|잠시만|wait|hold on)\s*[,.!…~:—–-].*)", re.I | re.S)
_MOOD = re.compile(r"잠깐만?|잠시만|너무|빨리|빨라\w*|빠른\w*|성급\w*|정한\w*|정하\w*|결정\w*|같아\w*|"
                   r"\b(?:wait|hold on|too|fast|quick(?:ly)?|soon|we|agreed|decided|deciding|picked|this|that|feels?)\b", re.I)

# Distinct new ideas a stretch needs before it is past opening (deep digs into few, wild wants many).
OPEN_IDEAS = {"deep": 2, "balanced": 3, "wild": 5}
# Without JEV scores (rules fallback, mock): friend lines since the user last spoke (or pressed continue) before
# the table gathers. With JEV the table's temperature decides instead (Heat).
GATHER_AFTER = {"deep": 11, "balanced": 13, "wild": 16}
# With JEV: friend lines a stretch needs before cooling may close it (no ending right after the user spoke).
MIN_LINES = {"deep": 8, "balanced": 10, "wild": 12}
# With JEV: friend lines after which a stretch counts as cooled even if its temperature never fell. A warm table may
# run past GATHER_AFTER, but not forever: JEV keeps scoring a table that recombines the same few ideas as warm
# (crowd pilot 2026-12-16: four tables held .55-.69 for 29-35 lines with 13-16 `combine` moves each, never ended,
# and every tester called the talk too long). Past this point it gets its last call, then gathers.
WARM_MAX = {"deep": 15, "balanced": 16, "wild": 20}

# Table temperature (Heat), from two readings.
# 1. Freshness, the temperature shown: the share of the last FRESH_LINES friend lines' words that nobody said in the
#    FRESH_BACK lines before (words of the goal and the user do not count either way), rescaled to 0..1.
#    JEV cannot see this. Over 46 recorded tables (753 lines, 2026-12-16) it called the talk "progressing" 881 times
#    out of 882 and its score stayed at .61 (sd .05) or rose with length, while the share of new words fell from .9 to
#    .5. Unrelated lines from different tables, the control, stay near .8 after 25 lines.
FRESH_LINES = 4
FRESH_BACK = 30
FRESH_LOW, FRESH_HIGH = .4, .9  # shares of new words that read as temperature 0 and 1
FRESH_COOL = .6                 # cooling below this (a share of .7), whatever JEV says. Was .5 until 2026-12-29: in 32 long
                                # saved stretches the summary would have come near line 17 with .5, near line 14 with .6.
# 1b. Newness (semantic_heat): the same question asked of meaning instead of words. Each of the last FRESH_LINES friend
#    lines is as new as its distance (1 - cosine) from the closest line before it. The table is as warm as the lower
#    of the two: repeating words and repeating an idea in other words both cool it.
LATE_LINES = 2                  # newest lines whose vector may still be on its way; read up to the line before them
NEW_LOW, NEW_HIGH = .15, .45    # distances that read as temperature 0 and 1, so FRESH_COOL falls at .33. Measured
                                # 2026-12-29 (baai/bge-m3): written talks that repeat one idea in new words sit at
                                # .25-.37, ones with a new idea each line at .36-.46. Over 40 saved stretches .33 ends 3
                                # sooner and cools none of 40 shuffled ones; .36 would already end 12 sooner.
# 2. Keenness: each JEV round scores the keenest friend, .6 * desire + .4 * novelty (both 0..1). Friends who lose
#    interest still cool a table that is saying new things.
HEAT_ALPHA = .5   # weight of the newest round in the running temperature
HEAT_ROUNDS = 3   # rounds before the table's temperature says anything
HEAT_COOL = .55   # cooling: below this and fallen HEAT_DROP from the most recent peak
HEAT_DROP = .12
HEAT_COLD = .4    # cold whatever the peak (a stretch that never warmed up)
# Fewer new ideas than this in a stretch that went cold: nothing to gather or sum up, so the round skips gathering
# and asks the user for one more condition or direction instead (YES AND's Sage asks for more rounds).
THIN_IDEAS = 2
# Friend lines of picks after the user asked for a decision (every friend once, or this many) before the closing line.
DECIDE_LINES = 4
# Words a "one more look" call needs beyond the mood ones before it counts as naming something.
GAP_WORDS = 2
# Lines spent gathering before the table concludes this round.
GATHER_LINES = 2
# Friend lines in a row that miss the goal before the table is bridged back. Deep has none: its anchor already
# keeps every line on the user's core question, and a deep table digging into one idea often stops repeating the
# goal's words while staying on it (live check 2026-12-14: two false bridges in 19 lines).
BRIDGE_WINDOW = {"balanced": 5, "wild": 7}
# Lines before the same kind of coordination may run again (never every turn).
COOLDOWN = {"mediate": 3, "settle": 6, "bridge": 6, "widen": 6, "spread": 5}
# Spread: the last SPREAD_WINDOW friend lines form a relay (each answers the line right before it, none objects).
# At most SPREAD_MAX times per stretch.
SPREAD_WINDOW = {"deep": 6, "balanced": 4, "wild": 4}
SPREAD_MAX = 2
# Widen: in the last WIDEN_WINDOW friend lines, at least WIDEN_UNITS specific words each turn up in WIDEN_LINES of
# them, and none of them belongs to the frame (the goal, the user's line, the stretch's first FRAME_LINES friend
# lines: a topic's own axis, e.g. accountability vs independence in an impeachment talk, is not a side branch).
# At most WIDEN_MAX times per stretch.
FRAME_LINES = 3
WIDEN_WINDOW = {"balanced": 5, "wild": 5}
WIDEN_LINES = 3
WIDEN_UNITS = 2
WIDEN_MAX = 2
# Word starts that say nothing about which branch the talk is on.
_PLAIN = {"그럼", "그런", "그게", "그거", "그래", "그냥", "진짜", "정말", "제일", "가장", "우리", "이거", "이건", "이런", "저런",
          "하면", "해서", "해도", "하는", "하고", "되는", "되면", "있어", "있는", "있으", "없어", "없는", "같아", "같은", "같이",
          "좋아", "좋은", "좋겠", "먼저", "바로", "결국", "차라리", "아니", "이번", "지금", "계속", "다시", "어떻", "어때",
          "생각", "느낌", "사람", "때문", "정도", "한번", "하나", "부분", "방법", "쪽으", "거야", "거지", "같네", "보면", "보자"}

STAGES = {"open": "펼치기: 아직 생각이 적어 새 가지를 여는 중",
          "develop": "키우기: 나온 생각을 잇고 다듬는 중",
          "gather": "모으기: 목표에 가장 맞는 안으로 좁히는 중",
          "handed": "마무리: 정리해서 사용자에게 넘김"}
STEPS = {"decide": "사용자가 부탁한 대로 하나로 정하기",
         "recheck": "정하기 전에 빠뜨린 것 하나 보기",
         "mediate": "사용자의 바람과 친구의 반론을 잇기",
         "settle": "갈린 의견의 판가름 기준 찾기",
         "bridge": "목표로 돌아오는 다리 놓기",
         "widen": "한 갈래에 빠진 이야기를 목표로 넓히기",
         "spread": "한 안에만 몰린 살 붙이기를 다른 안으로 나누기",
         "last_call": "식기 전에 목표를 큰 각도로 한 번 더 보기",
         "gather": "목표에 맞는 안으로 좁히기",
         "conclude": "정리하고 이어갈지 묻기"}
GATHER = {
    "deep": "새 후보는 그만 늘리고, 지금까지 파고든 원인·가설 중 목표에 가장 중요한 하나를 골라 왜 그게 핵심인지와 어떻게 확인할지로 모아.",
    "balanced": "새 후보는 그만 늘리고, 지금까지 나온 안 중 목표에 가장 맞는 한두 개를 골라 견주고, 합치거나 다듬어 쓸 만한 안으로 모아.",
    "wild": "새 가지는 그만 열고, 펼친 것 중 목표로 이어질 가능성이 가장 큰 하나를 붙잡아 목표와 어떻게 이어지는지 보여줘.",
}


LAST_CALL_ANGLE = ("실제로 쓸 사람의 입장, 드는 비용·시간, 실패하면 어떻게 되는지")


def units(text):
    """The words a line is about: word starts (Korean) or whole words (Latin), minus plain talk."""
    out = set()
    for word in re.findall(r"[가-힣]{2,}|[A-Za-z]{3,}", text):
        unit = word.lower()[:6] if word.isascii() else word[:2]
        if unit not in _PLAIN:
            out.add(unit)
    return out


def _name(names, speaker):
    return "사용자" if speaker == "user" else names.get(speaker, speaker)


def freshness(lines, goal=""):
    """How much of what the friends just said is new to the table, 0..1. None with no words to judge.

    lines: ledger lines (speaker, text), oldest first. Local, no model call."""
    given = terms(goal)
    for line in lines:
        if line["speaker"] == "user":
            given |= terms(line["text"])
    said = [terms(line["text"]) - given for line in lines if line["speaker"] != "user"]
    cut = max(0, len(said) - FRESH_LINES)
    seen = set().union(*said[max(0, cut - FRESH_BACK):cut])
    new = total = 0
    for words in said[cut:]:
        new += len(words - seen)
        total += len(words)
        seen |= words
    if not total:
        return None
    return max(0., min(1., (new / total - FRESH_LOW) / (FRESH_HIGH - FRESH_LOW)))


def newness(lines, vectors):
    """How far the last friend lines are in meaning from everything the friends said before them, 0..1. None until
    they have their vectors (the newest LATE_LINES may lag) and something came before.

    lines: ledger lines (id, speaker), oldest first. vectors: line id -> unit vector (meaning.py). Local."""
    said = [vectors.get(line.get("id")) for line in lines if line["speaker"] != "user"]
    for _ in range(LATE_LINES):
        if said and said[-1] is None:
            said.pop()
    cut = max(1, len(said) - FRESH_LINES)
    if len(said) < 2 or any(v is None for v in said[cut:]):
        return None
    gaps = []
    for i in range(cut, len(said)):
        before = [v for v in said[max(0, i - FRESH_BACK):i] if v is not None]
        if before:
            gaps.append(1 - max(closeness(said[i], v) for v in before))
    if not gaps:
        return None
    return max(0., min(1., (sum(gaps) / len(gaps) - NEW_LOW) / (NEW_HIGH - NEW_LOW)))


def skipped(text):
    """What a "one more look" line says the picks skipped, from "잠깐" / "wait" on; None when it calls for no second
    look or names nothing (only that it went too fast). Local."""
    found = _HOLD.search(text or "")
    if not found or len(terms(_MOOD.sub(" ", found[1]))) < GAP_WORDS:
        return None
    return found[1].strip()


class Heat:
    """The table's temperature over its JEV rounds: how fresh the talk is (fresh) and how keen the friends are
    (value, with its peak). It runs on through the whole table: a new direction from the user brings new words, and
    JEV already reads the user's line. The peak is the most recent one (each rise sets it), so a new direction is
    not held to an older, hotter stretch."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.value, self.peak, self.rounds = 0., 0., 0
        self.fresh = None

    def observe(self, plans, fresh=None):
        """One JEV round: the keenest friend's score moves the running keenness; fresh is freshness() of the lines
        so far. Returns the round's score."""
        self.fresh = fresh
        score = max((.6 * p.desire + .4 * p.novelty for p in plans.values() if p.thought), default=0.)
        before = self.value
        self.value = score if not self.rounds else self.value + HEAT_ALPHA * (score - self.value)
        if not self.rounds or self.value >= before:
            self.peak = self.value  # rising (or the first round): this is the most recent peak
        self.rounds += 1
        return score

    def cooled(self):
        if self.rounds < HEAT_ROUNDS:
            return False
        if self.fresh is not None and self.fresh < FRESH_COOL:
            return True  # the same things in other words, however keen the friends are
        return self.value < HEAT_COLD or (self.value < HEAT_COOL and self.value <= self.peak - HEAT_DROP)

    def export(self):
        return {"heat": round(self.value if self.fresh is None else self.fresh, 2), "keen": round(self.value, 2),
                "peak": round(self.peak, 2), "rounds": self.rounds, "cooled": self.cooled(), "cool": FRESH_COOL}


class Compass:
    """Per-table state: what was coordinated and when, so nothing is pushed every turn."""

    def __init__(self):
        self.used = {}        # kind -> message count when it was last applied
        self.keys = set()     # situations coordinated once already (an objection, a split)
        self.gathered = 0     # gathering lines in this stretch
        self.handed = None    # set when this round concluded (the summary went to the user)
        self.start_turn = 0   # ledger turn this stretch began after (a continue press)
        self.heat = Heat()    # fed by the engine after each JEV round
        self.called = None    # heat rounds seen when this stretch's last call was spoken (one per stretch)
        self.call_now = False # nobody asked to speak: the next line is the last call, whatever the temperature
        self.widened = 0      # widen steps in this stretch
        self.spread = 0       # spread steps in this stretch
        self.decided = False  # the closing line of a decision was given to a friend

    def new_stretch(self, turn=0):
        """The user spoke or asked for more: the last call and gathering start over. The temperature runs on (Heat);
        the minimum length still counts from here, so a new direction always gets its lines."""
        self.gathered, self.handed, self.start_turn = 0, None, turn
        self.called, self.call_now, self.widened, self.spread = None, False, 0, 0
        self.decided = False

    def can_call(self):
        return self.called is None

    def export(self):
        return {"gathered": self.gathered, "handed": bool(self.handed), "used": dict(self.used),
                "called": self.called is not None, **self.heat.export()}

    def _cooling(self, kind, count):
        last = self.used.get(kind)
        return last is not None and count - last < COOLDOWN.get(kind, 0)

    # ---- reading --------------------------------------------------------------------------------------

    def read(self, *, drift, goal, lines, board, count, names, handoff=True, since=None):
        """Where the table is and, if something needs coordinating, the next line's move.

        lines: ledger lines (turn, speaker, text, links_to, relation). board: the idea board, synced.
        count: messages so far (for cooldowns). since: the turn the goal was asked at, when it is a question the
        user moved on to rather than the topic. Returns {"stage", "label"} plus kind/move/hint/key when the
        next line should coordinate something."""
        drift = drift if drift in OPEN_IDEAS else "balanced"
        last_user = next((l for l in reversed(lines) if l["speaker"] == "user"), None)
        start = max(self.start_turn, last_user["turn"] if last_user else 0)
        stretch = [l for l in lines if l["turn"] > start and l["speaker"] != "user"]
        origins = {l.get("id") for l in stretch}
        fresh = [n for n in board.nodes if n["origin"] in origins and n["relation"] != "detail"]
        opening = len(fresh) < OPEN_IDEAS[drift]
        closing = calling = False
        if self.heat.rounds:
            # JEV scores: the temperature decides. Cooling past the floor -> one last call; still cool after the
            # last call was judged -> gather. A stretch that warms up again just goes on.
            cooled = ((self.heat.cooled() and len(stretch) >= MIN_LINES[drift])
                      or len(stretch) >= WARM_MAX[drift])
            judged_after_call = self.called is not None and self.heat.rounds > self.called
            calling = self.can_call() and (self.call_now or cooled)
            closing = bool(self.gathered) or (cooled and judged_after_call)
        else:
            closing = not opening and len(stretch) >= GATHER_AFTER[drift]
        if self.handed:
            stage = "handed"
        elif closing:
            stage = "gather"
        elif opening:
            stage = "open"
        else:
            stage = "develop"
        thin = len(fresh) < THIN_IDEAS  # too little to sum up: the round asks the user for more instead
        out = {"stage": stage, "label": STAGES[stage], "thin": thin}
        if stage == "handed":
            return out
        if (last_user and start == last_user["turn"] and getattr(board, "frame", {}).get("last_kind") == "decide"
                and any(l["speaker"] != "user" and l["turn"] < start for l in lines)):
            out.update(stage="gather", label=STAGES["gather"] + " / 이번에 필요한 일: " + STEPS["decide"], thin=False)
            out.update(self._decide(stretch, names) or ({"kind": "conclude"} if handoff else {}))
            if out.get("recheck"):
                out["label"] = STAGES["gather"] + " / 이번에 필요한 일: " + STEPS["recheck"]
            return out
        target = " ".join(x for x in (goal, last_user["text"][:200] if last_user else "") if x)
        if since:
            # Answers rarely repeat the question's words ("dessert?" - "ice cream"): the first ones say what it is about.
            answers = [l["text"] for l in lines if l["turn"] > since and l["speaker"] != "user"][:FRAME_LINES]
            target = " ".join([target, *answers])
        step = (self._mediate(lines, board, last_user, names, count)
                or self._settle(lines, board, names, goal, count, since)
                or self._bridge(lines, stretch, target, goal, drift, count)
                or (self._widen(stretch, target, goal, drift, count) if stage != "gather" else None)
                or (self._spread(stretch, board, goal, drift, count, names) if stage == "develop" else None)
                or (self._last_call(lines, stretch, board, goal, names) if calling and stage != "gather" else None)
                or self._gather(stage, drift, goal, handoff, thin))
        if step:
            out.update(step)
            out["label"] += " / 이번에 필요한 일: " + STEPS[step["kind"]]
        return out

    def _decide(self, stretch, names):
        """The user asked for a choice: pick, second or counter with something already said, close. None when done.

        One more look, once per choice: a friend after the first pick may stop the table by naming what the picks
        skipped. The next friend answers it, and the closing line has to deal with it."""
        if self.decided:
            return None
        step = {"kind": "decide", "move": "decide"}
        held = next(((i, l, gap) for i, l in enumerate(stretch) if i and (gap := skipped(l["text"]))), None)
        answered = held and any(l["speaker"] != held[1]["speaker"] for l in stretch[held[0] + 1:])
        if held and not answered and len(stretch) <= DECIDE_LINES:
            return {**step, "recheck": True, "reply_to": held[1].get("id"),
                    "hint": f"정하기 전에 {_name(names, held[1]['speaker'])}가 빠뜨린 걸 짚었어: {quoted(short(held[2], 80))}. "
                            "지금 고르려는 안이 거기서 괜찮은지 먼저 구체적으로 답해. 괜찮거나 조금 고쳐서 풀리면 그 안으로 가고, 안 풀리면 "
                            "이미 나온 안 중 풀리는 걸로 바꿔 골라. 새 안이나 다른 걱정은 꺼내지 마."}
        if not stretch:
            return {**step, "hint": "사용자가 지금까지 나온 것 중에서 정해 달라고 했어. 사용자가 말한 조건에 가장 맞는 안 하나를 이름을 대고 골라. "
                                    "이유는 하나만. 딱 맞는 게 없으면 그중 하나를 조금 고쳐도 되지만 새로 여러 개를 늘어놓지는 마."}
        if len({l["speaker"] for l in stretch}) < len(names) and len(stretch) < DECIDE_LINES:
            first = stretch[0]
            return {**step, "hint": f"사용자가 하나로 정해 달라고 했고 {_name(names, first['speaker'])}가 {quoted(short(first['text'], 60))}라고 골랐어. "
                                    "동의하면 동의한다고 말하고 실제로 쓸 때 챙길 것 하나만 보태. 동의하지 않으면 이미 나온 안 중 다른 하나를 "
                                    "이유와 함께 골라. 새 안은 꺼내지 마."
                                    + ("" if held else " 단, 사용자가 말한 조건이나 실제로 쓸 때 문제가 될 만한 것 중 아무도 안 본 게 정말 있으면 "
                                       "'잠깐,'(영어로는 'Wait,')으로 시작해 그게 무엇인지 콕 집어 말해. 그냥 너무 빨리 정했다는 말은 하지 말고, "
                                       "없으면 억지로 만들지 마.")}
        return {**step, "close": True,
                "hint": "모두 한 번씩 골랐어. 지금까지 더 많은 친구가 민 안 하나로 정하고, 사용자에게 그걸로 하자고 이름을 대며 분명히 말해. "
                        + (f"그 안이 앞에서 나온 {quoted(short(held[2], 60))}에는 어떻게 답이 되는지도 짧게 넣어. " if held else "")
                        + "네가 앞에서 다른 안을 골랐으면 왜 바꿨는지 한마디 해. 다른 후보를 다시 견주거나 새 안을 꺼내지 마."}

    def _mediate(self, lines, board, last_user, names, count):
        if self._cooling("mediate", count):
            return None
        if last_user:
            # The first few friend replies to the user's line: one that pushes back on what the user said.
            wanted = terms(last_user["text"])
            after = [l for l in lines if l["turn"] > last_user["turn"]][:3]
            for i, line in enumerate(after):
                text = line["text"]
                pushes = bool(_PUSHBACK.search(text)) or (bool(_OBJECT.search(text)) and not _PROPOSE.search(text))
                about_user = i == 0 or bool(terms(text) & wanted)
                fresh = lines[-1]["turn"] - line["turn"] <= 1  # said just now: the next line can still answer it
                if pushes and about_user and fresh:
                    key = ("user", last_user["turn"])
                    if key in self.keys:
                        break
                    return {"kind": "mediate", "move": "mediate", "key": key,
                            "hint": (f"{_name(names, line['speaker'])}가 사용자의 {quoted(short(last_user['text']))}에 "
                                     f"{quoted(short(line['text']))}라며 반대했어. 어느 편도 들지 말고, 사용자가 원하는 건 지키면서 "
                                     "그 걱정도 풀리는 방법이나 조건 하나를 찾아 둘을 이어 줘.")}
        for node in board.nodes:
            if node["status"] == "adopted" and node["objectors"]:
                key = ("adopted", node["id"], len(node["objectors"]))
                if key in self.keys:
                    continue
                who = ", ".join(_name(names, s) for s in node["objectors"])
                return {"kind": "mediate", "move": "mediate", "key": key,
                        "hint": (f"사용자가 고른 {quoted(node['label'])}에 {who}가 반대했어. 사용자의 선택을 버리지 말고, "
                                 "그 반론을 풀어 안을 살리는 쪽으로 조율해. 정말 안 되는 이유가 있으면 대신 고칠 점을 분명히.")}
        return None

    def _settle(self, lines, board, names, goal, count, since=None):
        if self._cooling("settle", count) or not lines:
            return None
        now = lines[-1]["turn"]
        for node in reversed(board.nodes):
            if now - node["last"] > 4 or (since and node["last"] < since):
                continue  # not talked about lately, or a split from before the user moved on
            backers = [s for s in node["supporters"] if s not in node["objectors"]]
            if not node["objectors"] or len(backers) < 2:
                continue
            key = ("split", node["id"], len(node["objectors"]), len(backers))
            if key in self.keys:
                continue
            pro = ", ".join(_name(names, s) for s in backers)
            con = ", ".join(_name(names, s) for s in node["objectors"])
            return {"kind": "settle", "move": "settle", "key": key,
                    "hint": (f"{quoted(node['label'])}를 두고 {pro}는 밀고 {con}는 반대해서 의견이 갈렸어. 네가 당사자라도 네 편만 들지 말고, "
                             f"목표({quoted(short(goal, 50))})에 비춰 무엇이 갈림길인지 짚고, 판가름할 기준이나 양쪽을 살리는 절충안 하나를 내.")}
        return None

    def _bridge(self, lines, stretch, target, goal, drift, count):
        wanted = terms(target)
        window = BRIDGE_WINDOW.get(drift)
        if not window or len(wanted) < 2 or len(stretch) < window or self._cooling("bridge", count):
            return None
        need = 1 if len(wanted) < 8 else 2
        by_turn = {l["turn"]: l for l in lines}
        touches = lambda l: len(terms(l["text"]) & wanted) >= need
        # A line on the goal, or one answering a line on the goal (developing it, objecting, revising), is on it.
        if any(touches(l) or (l.get("links_to") in by_turn and touches(by_turn[l["links_to"]]))
               for l in stretch[-window:]):
            return None
        return {"kind": "bridge", "move": "bridge",
                "hint": (f"최근 몇 마디가 목표({quoted(short(goal, 50))})에서 멀어졌어. 지금 이야기를 버리지 말고, 그게 목표에 어떻게 닿는지 "
                         "다리 하나를 놓거나, 목표에 더 직접 닿는 쪽으로 한 걸음 돌아와.")}

    def _widen(self, stretch, target, goal, drift, count):
        window = WIDEN_WINDOW.get(drift)
        if not window or self.widened >= WIDEN_MAX or len(stretch) < window + FRAME_LINES or self._cooling("widen", count):
            return None
        wanted = units(target) | terms(target)
        for line in stretch[:FRAME_LINES]:
            wanted |= units(line["text"])
        seen = {}
        for line in stretch[-window:]:
            for unit in units(line["text"]) - wanted:
                seen[unit] = seen.get(unit, 0) + 1
        cluster = sorted((u for u, n in seen.items() if n >= WIDEN_LINES), key=lambda u: -seen[u])
        if len(cluster) < WIDEN_UNITS:
            return None
        about = "·".join(cluster[:3])
        return {"kind": "widen", "move": "widen",
                "hint": (f"최근 몇 마디가 {quoted(about)} 한 갈래에 계속 세부를 얹고 있어. 그 얘기를 더 잇지 말고, 목표({quoted(short(goal, 50))})로 "
                         "한 걸음 물러나 아직 아무도 안 본 다른 갈래(다른 종류의 답이나 관점)를 하나 열어. 앞 이야기는 짧게만 언급해도 돼.")}

    def _spread(self, stretch, board, goal, drift, count, names):
        window = SPREAD_WINDOW.get(drift, 4)
        if (self.spread >= SPREAD_MAX or len(stretch) < window + 1
                or self._cooling("spread", count) or self._cooling("widen", count)):
            return None
        recent = stretch[-window:]
        for before, line in zip(recent, recent[1:]):
            if line.get("links_to") != before["turn"] or line.get("relation") == "object":
                return None  # someone went back to another idea or pushed back: not a relay
        frame = units(goal)
        thread = set().union(*(units(l["text"]) for l in recent)) - frame
        earlier = [l for l in stretch[:-window] if len(l["text"]) >= 15]
        scored = sorted(earlier, key=lambda l: (len((units(l["text"]) - frame) & thread), -l["turn"]))
        main = short(recent[0]["text"], 30)
        if scored and len((units(scored[0]["text"]) - frame) & thread) <= 1:
            pick = scored[0]
            hint = (f"최근 {window}마디가 바로 앞 말만 받아서 {quoted(main)} 하나를 여러 방향으로 늘리고 있어. 그 흐름은 그대로 두고, "
                    f"앞에서 {_name(names, pick['speaker'])}가 낸 {quoted(short(pick['text'], 40))} 쪽에 구체적인 살(누가·언제·어떻게, 예시 하나)을 "
                    "붙여 봐. 목표에 대한 안 여러 개가 각각 조금씩 구체적이 되는 게 좋아.")
        else:
            hint = (f"최근 {window}마디가 바로 앞 말만 받아서 {quoted(main)} 하나의 변형만 만들고 있어. 그 흐름은 그대로 두고, "
                    f"목표({quoted(short(goal, 50))})에 대한 전혀 다른 종류의 답을 하나 나란히 놓아. 변형이 아니라 다른 안이어야 해.")
        step = {"kind": "spread", "move": "spread", "hint": hint}
        if scored and len((units(scored[0]["text"]) - frame) & thread) <= 1 and scored[0].get("id"):
            step["reply_to"] = scored[0]["id"]  # the line answers that idea, not the relay's last line
        return step

    def _last_call(self, lines, stretch, board, goal, names):
        """Before the table closes: one big angle on the goal nobody took, or a question about the goal left hanging.
        Never a buried side detail: that is what makes a cooling table wander off (live check 2026-12-15)."""
        now = lines[-1]["turn"] if lines else 0
        wanted = terms(goal)
        asked = [l for l in stretch if l["text"].rstrip().endswith("?") and not l.get("linked_by") and now - l["turn"] >= 2
                 and len(terms(l["text"]) & wanted) >= 1]
        if asked:
            line = asked[-1]
            hint = (f"테이블이 식어 가. 새 안을 막 던지지 말고, 앞에서 {_name(names, line['speaker'])}가 던지고 아무도 답하지 않은 "
                    f"{quoted(short(line['text']))}에 목표({quoted(short(goal, 50))})에 비춰 답해 봐.")
        else:
            hint = (f"테이블이 식어 가. 세부를 더 파거나 새 안을 막 던지지 말고, 목표({quoted(short(goal, 50))})를 아직 아무도 안 본 큰 각도 하나"
                    f"({LAST_CALL_ANGLE} 중 하나)에서 보고, 지금까지 나온 안이 그 각도에서 어떤지 짧게 짚어.")
        return {"kind": "last_call", "move": "last_call", "hint": hint}

    def _gather(self, stage, drift, goal, handoff, thin=False):
        if stage != "gather":
            return None
        if self.gathered < GATHER_LINES and not thin:
            return {"kind": "gather", "move": "gather", "hint": f"{GATHER[drift]} 목표: {quoted(short(goal, 60))}."}
        if handoff:
            return {"kind": "conclude"}  # not a move: the engine ends the round instead of starting a line
        return None

    # ---- applying -------------------------------------------------------------------------------------

    def use(self, step, count, message_id=None):
        """The next line took this step: remember it so it is not pushed again right away."""
        kind = step.get("kind")
        if not kind:
            return
        self.used[kind] = count
        if step.get("key"):
            self.keys.add(step["key"])
        if step.get("close"):
            self.decided = True
        if kind == "gather":
            self.gathered += 1
        elif kind == "last_call":
            self.called, self.call_now = self.heat.rounds, False
        elif kind == "widen":
            self.widened += 1
        elif kind == "spread":
            self.spread += 1
        elif kind == "conclude":
            self.handed = message_id or True
