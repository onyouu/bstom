"""Shared thinking state of a table, read from the published lines. No model call.

The ledger (outcome.py) links each line to the line it took up. This module goes one level up and keeps,
for the whole table:

- an idea board: ideas as nodes (not lines), each friend line classified by what it did to the ideas
  (new branch, develop, object, revise, combine, question, hypothesis, why, reframe, revisit, repeat, detail,
  react). This is what lets a table tell "the same idea said again in other words" (repeat / circle) from
  "the same idea taken further" (develop / revise / hypothesis), across the whole table, not a 6-line window;
- each friend's stance: the idea they back, what they objected to, what they took from others, and where
  they changed their mind;
- the user's frame: directions the user gave (and what they asked to leave out) kept apart from opinions,
  which friends judge on their own;
- the flow of the last lines: progressing, repeating, circling back, stuck on small details, or drifting.

The engine reads this every turn (cheap, incremental). JEV's answers in the same call it already makes
(flow, move) refine it; nothing here calls a model. The state is saved with the table so Phase 3 (QUIET,
memory) and Phase 5 (map, result) can use it.

Word overlap is a proxy for meaning, not meaning itself: two lines about one idea in entirely different words
are not merged here. JEV's flow answer covers that case; see the Phase 2 report for measured limits.
"""
import re

re_words = re.compile(r"[가-힣]{2,}|[A-Za-z0-9']{2,}")

from .outcome import EN_STOP, _CHANGE, _GROUND, _STOP, _mentions_removed, nfc

MERGE = 0.42      # share of a line's word pairs already in an idea: the same idea (same value as the map)
TOUCH = 0.18      # enough overlap to count as touching an idea (for combinations)
COMBINE_HIT = 0.3 # without a combining word, a line must reuse this much of each of two ideas
RECENT = 6        # an idea last touched this many lines ago is "left behind": coming back is a revisit

_Q = re.compile(r"\?\s*$|(?:까|니|냐|나요|을까|ㄹ까|어때|없을까|있을까)\s*[?.]?\s*$")
_HYP = re.compile(r"만약.{0,20}(?:라면|다면)|가설|원인은|원인이|때문일|때문인지|거\s*아닐까|게\s*아닐까|일지도|탓일|라서\s*그런\s*거|추측|"
                  r"hypothes|my guess|probably because|might be because|could be because|the reason (?:is|why)|suspect that", re.I)
_WHY = re.compile(r"왜\s*그런|왜\s*(?:사람들|다들|우리)|근본|애초에\s*왜|진짜\s*문제는|핵심\s*문제|본질|무엇\s*때문|뭐\s*때문|"
                  r"why (?:do|does|would|are|is|did)|root cause|underlying|real problem", re.I)
_REFRAME = re.compile(r"거꾸로|반대로\s*보면|다르게\s*보면|질문을\s*바꿔|관점을|뒤집어|전제|사실\s*문제는|꼭\s*.{0,8}해야\s*하나|flip|what if", re.I)
_COMBINE = re.compile(r"합치|합쳐|섞|같이\s*쓰|둘\s*다|묶|결합|더하면|붙이면|엮|섞으면|combine|together", re.I)
_DETAIL = re.compile(r"색깔|색상|(?:글자|배경|포인트|테두리)\s*색|색(?:을|이|만|으로)\s|글씨|글자\s*크기|폰트|굵기|배치|버튼|아이콘|여백|정렬|테두리|"
                     r"밑줄|그림자|모서리|스피너|로딩\s*바|애니메이션|모션|전환\s*효과|\d+(?:\.\d+)?\s*초짜리|0\.\d+\s*초|픽셀|px|"
                     r"스티커|포스트잇|이모지|문구\s*하나|한\s*글자|font|colou?r|button|pixel|underline|spinner|animation|border", re.I)
_SELF_REVISE = re.compile(r"생각해\s*보니|다시\s*보니|내가\s*틀|취소|바꿀게|수정할게|인정|듣고\s*보니|그\s*말\s*맞|일리\s*있|"
                          r"내\s*말은\s*접|my\s+bad|I\s+was\s+wrong|fair\s+point", re.I)
_AGREE = re.compile(r"^(맞아|그렇네|그치|오|아|와|ㅇㅇ|ㅇㅈ|인정|좋다|좋아|헐|ㅋㅋ|yeah|right|true)", re.I)

# The user's own words: a direction to follow vs an opinion to weigh.
_EXCLUDE = re.compile(r"([가-힣A-Za-z0-9]{1,12}(?:\s[가-힣A-Za-z0-9]{1,12})?)\s*(?:은|는|이|가)?\s*(?:말고|빼고|제외하고|말구|대신에?\s*다른|이외의?)")
_DIRECT = re.compile(r"(해\s*줘|해줘|찾아\s*봐|찾아봐|알려\s*줘|해\s*봐|해봐|보자|정리해|골라|써\s*줘|만들어\s*줘|생각해\s*봐|떠올려\s*봐|"
                     r"말해\s*줘|추천해|비교해|줘[.!]?$|하자[.!]?$|말고|빼고|집중해|더\s*파고|넘어가|바꿔\s*보|please|let'?s|give me|find|focus)", re.I)
_OPINION = re.compile(r"(것\s*같아|것\s*같다|같은데|생각해[.!]?$|생각이야|생각함|좋겠다|최고|별로|나는\s|난\s|내\s*생각엔|I think|I feel|seems)", re.I)
_ASK = re.compile(r"\?|뭐야|뭘까|어떻게|왜|할까|있을까|어때|인가|일까|무엇|what|how|why", re.I)
# "X만 하는 거야?" is a complaint about narrowness: the user wants something other than X.
_ONLY = re.compile(r"([가-힣A-Za-z0-9]{1,10})만\s*[가-힣\s]{0,10}?(?:거야|건가|건지|냐|니|나요|는\s*거지)\s*\?")
_OTHER = re.compile(r"다른\s*(?:거|것|방법|전략|아이디어|쪽|방향|방안|안)|새로운\s*(?:거|것|방법|방향)|something else|other (?:ways|ideas|options)", re.I)
_ADOPT = re.compile(r"그걸로\s*하자|그거\s*좋다|그거\s*좋아|채택|그걸로\s*가|이걸로\s*하자|마음에\s*들어|좋네\s*그거|\blet's (?:go with|do) (?:that|this|it)\b|\bgo(?:ing)? with (?:that|this)\b|\bI (?:love|like) (?:that|this)(?: one| idea)?\b", re.I)
# "Pick one of these": the user wants a decision, not more ideas. ("하나만 더" and "pick up" ask for something else.)
_CHOOSE = re.compile(r"골라\s*(?:줘|주|봐)|하나만(?!\s*더)|하나로\s*(?:정|골|추려)|정해\s*(?:줘|주|보자)|정하자|결정해|선택해|추려\s*(?:줘|주)|"
                     r"뭐가\s*(?:제일|가장)\s*(?:나|좋)|\b(?:pick(?! up)|choose|decide|settle) (?:just |only |on )?(?:one|a|the|between|for)\b|"
                     r"\bwhich (?:one|is (?:the )?best)\b|\bjust one\b(?! more)|\bnarrow (?:it|this|them|these) down\b", re.I)
_HOLD = re.compile(r"보류|나중에|일단\s*빼|접어\s*두|미뤄|\b(?:park|shelve|save) (?:that|this|it)\b|\bnot (?:right )?now\b", re.I)

USER_INTENTS = {
    "redirect": "지금까지와 다른 방향을 찾으라는 요청(불만·질문 형태 포함, 'X만 하는 거야?', 'X 말고')",
    "decide": "이미 나온 것들 중에서 고르거나 하나로 정해 달라는 요청(새로 더 찾아 달라는 말은 아님)",
    "direction": "따라야 할 지시·조건·요청",
    "opinion": "의견·취향(친구는 동의도 반대도 가능)",
    "new_topic": "정하거나 찾을 대상이 지금까지와 다른 것으로 바뀜. 지금까지 이야기하던 문제를 떠난 새 질문·부탁은 물론, 같은 상황에서 "
                 "이어지는 말이라도 이제 다른 것을 묻거나 부탁하면 이것이다(같은 대상의 다른 안을 바라면 redirect)",
    "question": "지금까지 이야기하던 바로 그 대상이나 이미 나온 안에 대해 방법·비용·이유 등을 더 묻는 질문",
    "info": "상황·정보 제공",
    "chat": "가벼운 말",
    "none": "최근 발언이 사용자 말이 아님",
}

# Friends sound most like themselves when each keeps an angle of their own.
LENSES = {
    "naru": ("다른 분야에서 빌려 올 연결", "모두가 당연하게 여기는 전제 뒤집기", "아무도 안 본 대상이나 상황"),
    "sol": ("실제로 돌아가게 하는 조건", "작게 확인해 볼 방법", "비용·시간·사람 같은 제약"),
    "mio": ("사람들이 진짜 원하는 것", "쓰는 사람이 실제로 겪는 순간", "감정이 행동을 바꾸는 지점"),
}

# How the last lines are moving; JEV answers with one of these in the call it already makes.
FLOWS = {"progressing": "생각이 실제로 발전 중",
         "repeating": "같은 생각을 말만 바꿔 되풀이",
         "circling": "예전 생각으로 새 근거 없이 되돌아옴",
         "detail": "목적에 비해 사소한 세부(색·크기·문구·도구)만 손질",
         "drifting": "직전 말의 연상만 이어 새 가치 없이 멀어짐",
         "needs_user": "사용자만 아는 정보 없이는 못 나아감"}


def terms(text):
    """Units of meaning for overlap. Korean words give 2-character pieces (so 조사/어미 changes still match);
    Latin words count whole (2-letter pieces of English words overlap between any two sentences)."""
    out = set()
    for word in re_words.findall(nfc(_mentions_removed(text))):
        if word.isascii():
            word = word.lower()
            if len(word) >= 3 and word not in EN_STOP:
                out.add(word[:6])  # a crude stem: tag/tags/tagging, test/tested
        elif word not in _STOP:
            out.update(word[i:i + 2] for i in range(len(word) - 1))
    return out


def _overlap(a, b):
    return len(a & b) / max(1, min(len(a), len(b)))


def _closeness(own, parts):
    """How much a line repeats an idea: the best overlap with any single line of it, not with the union of all
    its words (a union grows with every merge until it swallows the whole table)."""
    return max((_overlap(own, part) for part in parts), default=0.0)


def short(text, limit=40):
    text = re.split(r"(?<=[.!?。])\s+|\n", (text or "").strip())[0]
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def asked_part(text):
    """The user's line from the sentence that asks on: "잘 먹었다! 후식은 뭐 먹지?" is about the dessert."""
    parts = re.split(r"(?<=[.!?。])\s+|\n", (text or "").strip())
    start = next((i for i, part in enumerate(parts) if _ASK.search(part) or _DIRECT.search(part)), len(parts) - 1)
    return " ".join(part for part in parts[start:] if part)


class IdeaBoard:
    """Ideas and what each friend line did to them. Grows one line at a time; rebuilt only if lines change."""

    def __init__(self, topic=""):
        self.topic = topic or ""
        self.topic_grams = terms(self.topic)
        self.nodes = []          # {"id","label","origin","speaker","parents","relation","depth","weight","last","speakers",
                                 #  "supporters","objectors","status","revisits"}
        self.grams = {}          # node id -> word pairs seen in it
        self.lines = []          # per processed line: {"id","turn","speaker","rel","idea","parents"}
        self.keys = []           # (id, text length) of processed lines, to notice a changed history
        self.frame = {"directions": [], "exclude": [], "opinions": [], "questions": [], "adopted": [], "held": [],
                      "last_kind": None, "last_turn": 0}

    # ---- building -------------------------------------------------------------------------------------

    def sync(self, ledger_lines):
        """Process ledger lines not seen yet; rebuild from scratch if earlier lines changed (a flagged line)."""
        keys = [(l.get("id"), len(l["text"])) for l in ledger_lines]
        if keys[:len(self.keys)] != self.keys:
            self.__init__(self.topic)
        for line in ledger_lines[len(self.keys):]:
            self._add(line)
            self.keys.append((line.get("id"), len(line["text"])))
        return self

    def node(self, node_id):
        return next((n for n in self.nodes if n["id"] == node_id), None)

    def _node_of_turn(self, turn):
        return next((l["idea"] for l in self.lines if l["turn"] == turn), None)

    def _new_node(self, line, relation, parents, own):
        depth = max((self.node(p)["depth"] for p in parents if self.node(p)), default=0) + 1
        node = {"id": f"n{line['turn']}", "label": short(line["text"]), "origin": line.get("id"), "speaker": line["speaker"],
                "parents": list(parents), "relation": relation, "depth": depth, "weight": 1, "last": line["turn"],
                "speakers": [line["speaker"]], "supporters": [line["speaker"]], "objectors": [], "status": "open", "revisits": 0}
        self.nodes.append(node)
        self.grams[node["id"]] = [set(own)]
        return node

    def _add(self, line):
        text, turn = nfc(line["text"]), line["turn"]
        if line["speaker"] == "user":
            self._user(line)
            self.lines.append({"id": line.get("id"), "turn": turn, "speaker": "user", "rel": "user", "idea": None, "parents": []})
            return
        own = terms(text) - self.topic_grams if len(terms(text) - self.topic_grams) >= 3 else terms(text)
        scored = sorted(((_closeness(own, self.grams[n["id"]]), n) for n in self.nodes), key=lambda s: -s[0])
        best, score = (scored[0][1], scored[0][0]) if scored else (None, 0.0)
        linked = self._node_of_turn(line.get("links_to")) if line.get("links_to") else None
        relation = line.get("relation")  # ledger: extend / object / revise / None
        changed = bool(line.get("changes") or _CHANGE.search(text) or _GROUND.search(text))
        rel, idea, parents = None, None, []
        if len(own) < 4 and len(text) < 30:
            rel, idea = ("agree" if _AGREE.search(text) else "react"), linked or (best["id"] if best and score >= TOUCH else None)
        elif best is not None and score >= MERGE:
            idea = best["id"]
            gap = turn - best["last"]
            mine = best["speaker"] == line["speaker"]
            if _SELF_REVISE.search(text) or (relation == "revise" and mine):
                rel = "revise"
            elif relation == "object" or (relation == "revise" and not mine):
                rel = "object"
            elif gap > RECENT:
                rel = "revisit" if changed or _HYP.search(text) or _WHY.search(text) else "circle"
            elif _WHY.search(text):
                rel = "why"
            elif _HYP.search(text):
                rel = "hypothesis"
            elif changed:
                rel = "develop"
            elif _DETAIL.search(text):
                rel = "detail"
            else:
                rel = "repeat"
        else:
            # A combination draws on two ideas of different friends that are not already parent and child: either it
            # says so ("합치면", "둘 다") or it clearly reuses both (each at least COMBINE_HIT of the line's pairs).
            touched = [(s, n) for s, n in scored if s >= TOUCH]
            pair = next(((a, b) for i, (sa, a) in enumerate(touched) for sb, b in touched[i + 1:]
                         if a["speaker"] != b["speaker"] and a["id"] not in b["parents"] and b["id"] not in a["parents"]
                         and (_COMBINE.search(text) or min(sa, sb) >= COMBINE_HIT)), None)
            if pair:
                rel, parents = "combine", [pair[0]["id"], pair[1]["id"]]
            else:
                parents = [linked] if linked else ([best["id"]] if best is not None and score >= TOUCH else [])
                if _SELF_REVISE.search(text) and parents:
                    rel = "revise"
                elif _REFRAME.search(text):
                    rel = "reframe"
                elif relation == "object":
                    rel = "object"
                elif _WHY.search(text):
                    rel = "why"
                elif _HYP.search(text):
                    rel = "hypothesis"
                elif _Q.search(text):
                    rel = "question"
                elif parents and _DETAIL.search(text):
                    rel = "detail"
                elif parents:
                    rel = "develop"
                else:
                    rel = "branch"
            idea = self._new_node(line, rel, parents, own)["id"]
        node = self.node(idea) if idea else None
        if node is not None and node["origin"] != line.get("id"):  # the line joined an existing idea
            node["weight"] += 1
            self.grams[node["id"]] = (self.grams[node["id"]] + [set(own)])[-8:]
            if rel in ("revisit", "circle"):
                node["revisits"] += 1
            if line["speaker"] not in node["speakers"]:
                node["speakers"].append(line["speaker"])
            node["last"] = turn
        if node is not None:
            target = node if rel != "object" or node["origin"] != line.get("id") else (self.node(parents[0]) if parents else None)
            if rel == "object" and target is not None:
                if line["speaker"] not in target["objectors"]:
                    target["objectors"].append(line["speaker"])
                if line["speaker"] in target["supporters"] and target["speaker"] != line["speaker"]:
                    target["supporters"].remove(line["speaker"])
            elif rel in ("develop", "agree", "combine", "revisit", "hypothesis", "why") and line["speaker"] not in node["supporters"]:
                node["supporters"].append(line["speaker"])
            for p in parents:
                parent = self.node(p)
                if parent is not None and rel in ("develop", "combine") and line["speaker"] not in parent["supporters"]:
                    parent["supporters"].append(line["speaker"])
        small = bool(_DETAIL.search(text)) and not (_WHY.search(text) or _HYP.search(text))
        self.lines.append({"id": line.get("id"), "turn": turn, "speaker": line["speaker"], "rel": rel, "idea": idea,
                           "parents": parents, "small": small})

    def _user(self, line):
        text, frame = nfc(line["text"]), self.frame
        frame["last_turn"] = line["turn"]
        excluded = [m.group(1).strip() for m in _EXCLUDE.finditer(text)] + [m.group(1) for m in _ONLY.finditer(text)]
        directive = bool(_DIRECT.search(text)) or bool(excluded)
        asking = bool(_ASK.search(text))
        redirect = bool(excluded) or bool(_OTHER.search(text) and (directive or asking))
        opinion = bool(_OPINION.search(text)) and not directive
        if excluded:
            for item in excluded:
                if item not in frame["exclude"]:
                    frame["exclude"].append(item)
            frame["exclude"] = frame["exclude"][-6:]
        if directive:
            frame["directions"] = (frame["directions"] + [text[:160]])[-3:]
        if opinion:
            frame["opinions"] = (frame["opinions"] + [text[:160]])[-3:]
        if asking and not directive:
            frame["questions"] = (frame["questions"] + [text[:160]])[-3:]
        last_friend = next((l for l in reversed(self.lines) if l["speaker"] != "user" and l["idea"]), None)
        if last_friend and _ADOPT.search(text):
            self.node(last_friend["idea"])["status"] = "adopted"
            frame["adopted"] = (frame["adopted"] + [self.node(last_friend["idea"])["label"]])[-4:]
        if last_friend and _HOLD.search(text):
            self.node(last_friend["idea"])["status"] = "held"
            frame["held"] = (frame["held"] + [self.node(last_friend["idea"])["label"]])[-4:]
        if _DETAIL.search(text):
            frame["asked_detail"] = True  # the user cares about a small detail: polishing it is the point, not a drift
        decide = last_friend and _CHOOSE.search(text)  # only when there is something to choose from
        frame["last_kind"] = ("redirect" if redirect else "decide" if decide else "direction" if directive else "question" if asking
                              else "opinion" if opinion else "info")
        frame["redirect"] = self._away(excluded) if redirect else None

    def _away(self, excluded=()):
        """What the user asked to move away from: the items they named, then what the table has dwelt on most."""
        recent = []  # what the friends said since the user's line before this one, newest first
        for line in reversed(self.lines):
            if line["speaker"] == "user" and recent:
                break
            if line["speaker"] != "user" and line["idea"]:
                recent.append(self.node(line["idea"])["label"])
        # What the user named is what they meant; only when they named nothing ("다른 거 없어?") is it what the
        # table has dwelt on most, or else what it said just now.
        away = list(dict.fromkeys(excluded)) or self.explored(3) or list(dict.fromkeys(recent))[:3]
        return {"turn": self.frame["last_turn"], "away_from": away[:5]}

    def apply_intent(self, intent):
        """JEV's reading of the user's latest line, which wins over the word rules (it reads '영상만?' as a
        request to look elsewhere without a word list). Applied once per user line. True when the line turned the
        table to a new question (new_topic after the friends have talked)."""
        frame = self.frame
        if intent not in USER_INTENTS or intent == "none" or not frame["last_turn"] or frame.get("intent_for") == frame["last_turn"]:
            return False
        frame["intent_for"] = frame["last_turn"]
        if intent == "new_topic":
            frame["redirect"] = None  # nothing to move away from: the table just goes on to the new question
            # A new question asked as "pick one" has nothing on the table to pick from yet.
            frame["last_kind"] = "direction" if frame["last_kind"] in ("direction", "decide", "redirect") else "question"
            return bool(self.friend_lines())
        if intent == "redirect" and not frame.get("redirect"):
            frame["redirect"] = self._away(frame["exclude"][-2:] if frame["last_kind"] == "redirect" else ())
        elif intent != "redirect" and frame["last_kind"] == "redirect" and not frame["exclude"]:
            frame["redirect"] = None
        if intent == "decide" and not self.friend_lines():
            intent = "direction"  # nothing to choose from yet: the friends have to find it first
        if intent != "direction" or frame["last_kind"] != "decide":  # "direction" covers any request, so it does not undo it
            frame["last_kind"] = intent
        return False

    # ---- reading ----------------------------------------------------------------------------------------

    def friend_lines(self):
        return [l for l in self.lines if l["speaker"] != "user"]

    def flow(self, window=8):
        """How the last friend lines are moving. Lines since the user last spoke only."""
        since = []
        for l in reversed(self.lines):
            if l["speaker"] == "user":
                break
            since.append(l)
        last = list(reversed(since))[-window:]
        if len(last) < 4:
            return "progressing"
        rels = [l["rel"] for l in last]
        stale = sum(r in ("repeat", "circle") for r in rels)
        if stale >= max(3, len(last) // 2):
            return "repeating"
        if rels.count("circle") >= 2:
            return "circling"
        if not self.frame.get("asked_detail") and sum(l.get("small") for l in last[-6:]) >= 3:
            return "detail"
        # A chain of fresh nodes, each hung on the line just before, none developed, none tied to the topic or user.
        chain = last[-6:]
        if len(chain) == 6 and all(l["rel"] in ("develop", "branch", "react") for l in chain) and \
                all(self.node(l["idea"]) and self.node(l["idea"])["weight"] == 1 for l in chain if l["idea"]) and \
                all(self.node(l["idea"]) and self.node(l["idea"])["depth"] >= 3 for l in chain[2:] if l["idea"]):
            return "drifting"
        return "progressing"

    def root(self, node_id):
        node, seen = self.node(node_id), set()
        while node and node["parents"] and node["id"] not in seen:
            seen.add(node["id"])
            parent = self.node(node["parents"][0])
            if parent is None:
                break
            node = parent
        return node["id"] if node else None

    def explored(self, limit=4):
        """Ideas talked about the most (well covered, or worn out)."""
        heavy = sorted((n for n in self.nodes if n["weight"] >= 3), key=lambda n: (-n["weight"] - 2 * n["revisits"], n["last"]))
        return [n["label"] for n in heavy[:limit]]

    def combinable(self):
        """Two strong ideas from different friends, not already parent and child or combined: a pair worth joining."""
        strong = sorted((n for n in self.nodes if n["relation"] != "detail"), key=lambda n: (-n["weight"], -n["last"]))[:6]
        joined = {tuple(sorted(n["parents"])) for n in self.nodes if n["relation"] == "combine"}
        for i, a in enumerate(strong):
            for b in strong[i + 1:]:
                if a["speaker"] != b["speaker"] and a["id"] not in b["parents"] and b["id"] not in a["parents"] \
                        and tuple(sorted((a["id"], b["id"]))) not in joined:
                    return a, b
        return None

    def open_threads(self, limit=3):
        """Ideas someone objected to and nobody revised, and questions or hypotheses nobody took up."""
        answered = {p for n in self.nodes for p in n["parents"]}
        out = [n for n in self.nodes if (n["objectors"] and not any(l["rel"] == "revise" and l["idea"] == n["id"] for l in self.lines))
               or (n["relation"] in ("question", "hypothesis", "why") and n["id"] not in answered and n["weight"] == 1)]
        return [n["label"] for n in out[-limit:]]

    def stance(self, agent_id):
        """One friend's position, read from what they said: backed idea, objections, borrowings, changes."""
        mine = [l for l in self.lines if l["speaker"] == agent_id and l["idea"]]
        if not mine:
            return {}
        own = [n for n in self.nodes if n["speaker"] == agent_id and n["relation"] not in ("detail",)]
        backing = max(own, key=lambda n: (n["last"], n["weight"]), default=None)
        objected = [n["label"] for n in self.nodes if agent_id in n["objectors"]][-2:]
        took = [self.node(l["idea"])["label"] for l in mine if l["rel"] in ("develop", "combine")
                and self.node(l["idea"]) and any(self.node(p) and self.node(p)["speaker"] != agent_id
                                                 for p in self.node(l["idea"])["parents"])][-2:]
        changed = [self.node(l["idea"])["label"] for l in mine if l["rel"] == "revise"][-2:]
        out = {}
        if backing is not None:
            out["backing"] = backing["label"]
            others = [o for o in backing["objectors"] if o != agent_id]
            if others:
                out["challenged_by"] = others
                out["challenges"] = len(others)
        if objected:
            out["objected_to"] = objected
        if took:
            out["took_from_others"] = took
        if changed:
            out["changed_mind_on"] = changed
        moves = [l["rel"] for l in mine[-6:]]
        lenses = LENSES.get(agent_id, ())
        if lenses:
            out["unexplored_angle"] = lenses[(len(mine) // 3) % len(lenses)]
        out["recent_moves"] = moves[-3:]
        return out

    def stats(self):
        """Counts for evaluation (tools/thinking_stats.py) and for the developer view."""
        rels = [l["rel"] for l in self.friend_lines()]
        n = max(1, len(rels))
        ideas = [x for x in self.nodes]
        return {"friend_lines": len(rels),
                "branches": sum(x["relation"] in ("branch", "reframe") for x in ideas),
                "ideas": len(ideas),
                "max_depth": max((x["depth"] for x in ideas), default=0),
                "combines": rels.count("combine"),
                "hypotheses": sum(r in ("hypothesis", "why") for r in rels),
                "revisions": rels.count("revise"),
                "objections": rels.count("object"),
                "repeat_rate": round(sum(r in ("repeat", "circle") for r in rels) / n, 3),
                "detail_rate": round(rels.count("detail") / n, 3),
                "react_rate": round(sum(r in ("react", "agree") for r in rels) / n, 3)}

    def export(self, limit=60):
        """Saved with the table; the interface for later phases (QUIET, memory, map, result)."""
        return {"nodes": [{k: n[k] for k in ("id", "label", "origin", "speaker", "parents", "relation", "depth", "weight",
                                             "supporters", "objectors", "status", "revisits")} for n in self.nodes[-limit:]],
                "frame": self.frame, "flow": self.flow(), "explored": self.explored(), "open": self.open_threads(),
                "stats": self.stats()}
