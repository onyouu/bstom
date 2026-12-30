"""The friends' memory of earlier tables with the same person: a tree, read from the top down.

Built from the saved table records only (no model call). Nothing crosses from one visitor to another.

The tree, abstract at the top and more specific further down:
- themes  (root)  what this person and the friends talked about before: the earlier topics only;
- gist    (table) one earlier table: its topic and where it landed (what was picked, or how it was summed up);
- points  (ideas) that table's main ideas as short labels, most important first (the user picked or kept it,
                  friends disputed it, several backed it: what the saved record says, as Generative Agents ranks
                  memories by importance, without asking a model);
- lines   (leaves) the exact words said.

How deep the friends may go depends on how specifically the user reaches back, so an earlier case is never
dragged in unasked (live tables 2026-12-15: a friend opened a new table with an old, very specific dish combo
nobody asked about, and the whole table slid back into it):
- the user does not point back, but an earlier table is on the same subject: the gist only, as background:
  the friends do not bring it up, they only avoid repeating it and build further;
- the user points back vaguely ("저번에 뭐 얘기했지?"): the themes and the latest table's gist;
- the user points back at a table: its gist and points;
- the user names something specific that was said: those lines too.

The table they are sitting at counts as well: a friend only sees its last few lines, so when the user points back,
its own earlier part is searched first (here()).
"""
import json
import math
import re
import time
from pathlib import Path

from .quotes import quoted

# Generic ways of pointing back at an earlier conversation (not topic words): they lower the match bar
# and ask the friends to recognise it, or to say honestly that they don't remember.
STRONG = (r"저번|지난 ?번|지난 ?(테이블|대화|얘기|이야기)|전에 ?(말|얘기|이야기|했|나왔|나온|나눈|우리)|기억(나|해|하|이)|까먹|뭐였지|말했던|"
          r"얘기했던|이야기했던|\blast time\b|\b(you|we) (said|talked|discussed|decided|mentioned|suggested|agreed|came up with)\b|\b(do you|don't you|you) remember\b|\bearlier table\b")
# These may point back, or belong to the story being told ("그때 곤장 맞은 사람"): they lower the bar, but with nothing
# found the friends are not told to ask (30-day persona run 2026-12-22: they said they forgot what was never asked).
WEAK = r"전에 ?한 |예전|그때|아까 그|했었|했더라|였더라|했던 거|했던 것|\bback then\b|\bpreviously\b"
CUE = re.compile(STRONG + "|" + WEAK, re.I)
ASKED = re.compile(STRONG, re.I)
FIRST = re.compile(r"처음|첫 ?(번째|아이디어|생각|의견|안)|\b(very )?first\b", re.I)
# Everyday chat words carry no hint of which table is meant (not topic words; the same for every topic).
CHAT = {"우리", "얘기", "이야", "야기", "그거", "그게", "이거", "저거", "다시", "하자", "보자", "해보", "생각", "같이", "하는",
        "있는", "없는", "좋아", "좋은", "근데", "그럼", "그냥", "진짜", "너무", "어떻", "떻게", "했잖", "잖아", "그때", "나온"}
# Words found in tables on any subject (counted over 58 recorded tables, 2026-12-22): no hint of which one is meant.
COMMON = set("""그럼 근데 그런데 차라리 그냥 아예 우리 이거 그거 저거 하자 해보 해봐 같아 거야 있어 없어 있는 없는 있으 없이 너무 진짜 먼저 바로 지금
이번 다음 아까 그게 이게 그건 이건 정도 하면 하는 하고 해서 되는 된다 좋아 좋은 같은 그래 그러 맞아 어때 하나 사람 대신 말고 같이 시간 보여 제일
만들 훨씬 마음 정해 이유 알아 재밌 들어 어떻 아니 붙여 안에 직접 텐데 보고 순간 자기 결국 않아 가자 전에 정리 보면 크게 하루 나오 옆에 편하 편해 올려
어디 맞춰 뒤에 싶어 모르 쉬워 해줘 해야 뭐가 뭐지 뭐야 무슨 어떤 이렇 그렇 저렇 다시 조금 많이 계속 처음 이제 오늘 내일 어제 여기 거기 저기 얘기 이야 생각
필요 합니 입니 있습 없습 했습 됩니 아이 추천 방법 하지 되면 되고 한테 까지 부터 만큼 대로""".split())
_EN_COMMON = set("""the and but for with that this then than just what when where which while into onto from have has had was were are been being not only
also even still very much more most some any all our your their its you they them her him she can could would should will won't don't doesn't isn't
about like make made first one two three every each other there here maybe want need think idea ideas help good really how why who get got let lets
something thing things know feel going time""".split())
MAX_LINES = 400        # per earlier table
SHOWN_TABLES = 2       # tables the user pointed back at
SHOWN_POINTS = 3
SHOWN_LINES = 3
SHOWN_THEMES = 3
RECENCY_HALF_LIFE_DAYS = 14   # between two equally fitting tables, the more recent one comes first
# Lines: only when the user named something said there this specifically.
LINE_BAR, LINE_HITS = .5, 4
# A match can also be a count of shared words, whatever the length of the line. The share alone (.25 to .5 of the user's
# line) failed for everyone who writes more than a short sentence: 0 of 40 lines recalled anything in the 30-day run.
# Counted against what the user said at the earlier table (their words name the subject; the friends' words wander).
SAME_SUBJECT = 4       # unasked
POINTED_BACK = 2       # the user points back
SAME_LINE = 3          # a line the user named
HERE_LINE = 2          # a line of this very table
HERE_VISIBLE = 4       # the newest lines stay in front of the friends anyway
SHOWN_SAID = 2         # the user's own earlier words, so the friends do not ask again


def importance(line, record_signals):
    """0..1 from what the saved record already says about the line (no model call)."""
    score = .6 if line["speaker"] == "user" else .3
    idea = record_signals["ideas"].get(line["id"])
    if idea:
        score += {"adopted": .3, "held": .2}.get(idea.get("status"), 0)
        score += .15 if idea.get("objectors") else 0
        score += min(.2, .1 * max(0, len(idea.get("supporters") or []) - 1))
    if any(line["text"][:40] and h.startswith(line["text"][:40]) for h in record_signals["highlights"]):
        score += .2
    return min(1., score)


def _signals(record):
    memory = record.get("memory") if isinstance(record.get("memory"), dict) else {}
    ideas = memory.get("ideas") if isinstance(memory.get("ideas"), dict) else {}
    ideas = [i for i in ideas.values() if isinstance(i, dict)]
    outcome = record.get("outcome") if isinstance(record.get("outcome"), dict) else {}
    highlights = [str(h.get("text", "")).strip() for h in outcome.get("highlights") or [] if isinstance(h, dict)]
    return {"ideas": {i.get("source"): i for i in ideas if i.get("source")}, "idea_list": ideas,
            "highlights": highlights, "deliverable": str(outcome.get("deliverable") or "")}


def _idea_weight(idea):
    return ({"adopted": 2, "held": 1}.get(idea.get("status"), 0), bool(idea.get("objectors")),
            len(idea.get("supporters") or []), idea.get("weight") or 0)


def _first_sentence(text, limit=90):
    for raw in text.splitlines():
        line = re.sub(r"^[#>*\-\s\d.]+", "", raw).replace("**", "").strip()
        if len(line) >= 6:
            return line[:limit] + ("…" if len(line) > limit else "")
    return ""


def gist_and_points(lines, signals):
    """The table's middle levels: where it landed (one line) and its main ideas (short labels)."""
    ideas = sorted((i for i in signals["idea_list"] if str(i.get("label", "")).strip()), key=_idea_weight, reverse=True)
    mark = {"adopted": "정함", "held": "보류"}
    points = [quoted(str(i['label']).strip()[:40]) + (f"({mark[i.get('status')]})" if i.get("status") in mark else "")
              + ("(의견 갈림)" if i.get("objectors") and i.get("status") not in mark else "") for i in ideas[:SHOWN_POINTS]]
    if not points:
        said = sorted((l for l in lines if l["speaker"] != "user"), key=lambda l: l["importance"], reverse=True)
        points = [quoted(re.split(r"[.!?]", l["text"])[0], 40) for l in said[:SHOWN_POINTS]]
    picked = [str(i["label"]).strip()[:40] for i in ideas if i.get("status") == "adopted"][:2]
    held = [str(i["label"]).strip()[:40] for i in ideas if i.get("status") == "held"][:2]
    if picked:
        gist = ", ".join(map(quoted, picked)) + " 쪽으로 정했음"
    elif signals["deliverable"] and (summary := _first_sentence(signals["deliverable"])):
        gist = "정리: " + summary
    elif held:
        gist = ", ".join(map(quoted, held)) + "를 보류해 둠"
    elif points:
        gist = points[0] + " 같은 이야기가 나왔음"
    else:
        gist = ""
    return gist, points


def grams(text):
    """Character bigrams of the words (Korean has no cheap tokenizer; bigrams match across endings)."""
    out = set()
    for word in re.findall(r"[0-9A-Za-z가-힣]+", text.lower()):
        out.update(word[i:i + 2] for i in range(len(word) - 1))
    return out


def words(text):
    """Word stems that can name a subject: the first two letters of a Korean word (endings change), a whole Latin
    word up to six letters."""
    out = set()
    for word in re.findall(r"[가-힣]{2,}|[0-9]+[가-힣]+|[0-9]{2,}|[A-Za-z][A-Za-z']+", text or ""):
        if word.isascii():
            word = word.lower()
            if (len(word) >= 3 or word.isdigit()) and word not in _EN_COMMON:
                out.add(word[:6])
        elif word[:2] not in COMMON:
            out.add(word[:2] if not word[0].isdigit() else word[:4])
    return out


def here(messages, topic, text):
    """The earlier part of this very table that the user points back at, as a memory node, or None.

    messages: this table's lines before the user's new one. The newest few are left out: the friends still see them."""
    if not CUE.search(text):
        return None
    old = [m for m in messages if m.text and not m.flag][:-HERE_VISIBLE]
    if not old:
        return None
    asked = words(CUE.sub(" ", text))
    name = lambda m: "사용자" if m.speaker == "user" else m.name
    node = {"when": "지금 이 테이블의 앞부분", "topic": str(topic or "")[:200]}
    hits = sorted(((len(asked & words(m.text)), i) for i, m in enumerate(old)), reverse=True)
    picks = sorted(i for n, i in hits[:SHOWN_LINES] if n >= HERE_LINE)
    if not picks and FIRST.search(text):  # "the first idea": found by its place, not by its words
        picks = [i for i, m in enumerate(old) if m.speaker != "user"][:SHOWN_LINES]
    if picks:
        return {**node, "lines": [{"name": name(old[i]), "text": old[i].text.strip()[:200]} for i in picks]}
    return None


def owner_of(record):
    """'local' for tables opened on this PC, otherwise the share visitor's cookie id. A table opened by somebody's AI
    assistant belongs to nobody: it is never remembered at another table."""
    if record.get("source") == "agent":
        return None
    return record.get("visitor") if record.get("source") == "share" and record.get("visitor") else "local"


def when(ts):
    if not ts:
        return ""
    t = time.localtime(ts)
    return f"{t.tm_mon}월 {t.tm_mday}일"


class PastTables:
    def __init__(self, tables):
        self.tables = tables
        df = {}
        for table in tables:
            for g in set().union(table["topic_grams"], *(line["grams"] for line in table["lines"])):
                df[g] = df.get(g, 0) + 1
        n = self.n = max(len(tables), 1)
        self.df = df
        # Bigrams that turn up in nearly every table ("하는", "같아") say little about which table is meant.
        self.weight = {g: 1 + math.log((n + 1) / (c + 0.5)) for g, c in df.items()}
        self.unseen = 1 + math.log((n + 1) / .5)  # a word never used before is as telling as it gets

    @classmethod
    def load(cls, data_dir, owner, exclude=None):
        tables = []
        for path in Path(data_dir).glob("*.json"):
            if path.stem == exclude:
                continue
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(record, dict) or owner_of(record) != owner:
                continue
            messages = [m for m in record.get("messages", []) if isinstance(m, dict) and str(m.get("text", "")).strip()]
            if not any(m.get("speaker") != "user" for m in messages):
                continue  # a table where nobody answered holds nothing to remember
            stamp = messages[0].get("timestamp") or path.stat().st_mtime
            lines = [{"name": "사용자" if m.get("speaker") == "user" else str(m.get("name", "")),
                      "speaker": str(m.get("speaker", "")), "id": str(m.get("id") or f"{path.stem}-{i}"),
                      "at": m.get("timestamp") if isinstance(m.get("timestamp"), (int, float)) else stamp,
                      "text": str(m["text"]).strip()[:200], "grams": grams(str(m["text"]))}
                     for i, m in enumerate(messages[:MAX_LINES])]
            signals = _signals(record)
            for line in lines:
                line["importance"] = importance(line, signals)
            gist, points = gist_and_points(lines, signals)
            topic = str(record.get("topic", "")).strip()[:200]
            said = [line for line in lines if line["speaker"] == "user" and line["text"] != topic]
            tables.append({"id": str(record.get("id", path.stem)), "topic": topic, "topic_grams": grams(topic),
                           "said": said, "words": words(topic).union(*(words(line["text"]) for line in said)),
                           "when": stamp, "lines": lines, "gist": gist, "points": points})
        tables.sort(key=lambda t: t["when"], reverse=True)
        return cls(tables)

    def score(self, query, items):
        total = sum(self.weight.get(g, self.unseen) for g in query)
        return (sum(self.weight.get(g, self.unseen) for g in query & items) / total) if total else 0.0

    def recall(self, text, now=None):
        """(the part of the memory tree that fits what the user just said, or None; whether they pointed back).

        The result: {"depth": themes|gist|points|lines, "asked": pointed back?, "themes": [...]?,
        "tables": [{"when", "topic", "gist", "points"?, "lines"?}]}."""
        found, cue, info = self._find(text, now)
        if not found:
            return None, bool(ASKED.search(text))  # only a clear pointer back is answered with "which talk was that?"
        if cue and found[0][0] is None:
            # "저번에 뭐 얘기했지?" names nothing: the earlier topics, and where the latest table landed.
            themes = [{"when": when(t["when"]), "topic": t["topic"]} for t in self.tables[:SHOWN_THEMES]]
            return {"depth": "themes", "asked": True, "themes": themes, "tables": [self.node(self.tables[0], "gist")]}, cue
        if not cue:
            # Same subject, not asked about: background only, the best-fitting table's gist and what the user told
            # the friends there (never a friend's old idea).
            node = self.node(found[0][1], "gist")
            asked = words(text)
            said = sorted(found[0][1]["said"], key=lambda l: (len(asked & words(l["text"])), len(l["text"])), reverse=True)
            if said := [l["text"][:140] for l in said[:SHOWN_SAID] if len(words(l["text"])) >= 3]:
                node["user_said"] = said
            return {"depth": "gist", "asked": False, "tables": [node]}, cue
        tables = []
        depth = "points"
        for _, table, strong in found[:SHOWN_TABLES]:
            asked = words(CUE.sub(" ", text))
            named = sorted(((len(asked & words(line["text"])), i) for i, line in enumerate(table["lines"])
                            if line["text"] != table["topic"]), reverse=True)
            specific = list(dict.fromkeys([i for sc, hits, i in strong if sc >= LINE_BAR and hits >= LINE_HITS]
                                          + [i for n, i in named if n >= SAME_LINE]))[:SHOWN_LINES]
            tables.append(self.node(table, "lines" if specific else "points", specific))
            if specific:
                depth = "lines"
        return {"depth": depth, "asked": True, "tables": tables}, cue

    @staticmethod
    def node(table, depth, picks=()):
        out = {"when": when(table["when"]), "topic": table["topic"]}
        if table["gist"]:
            out["gist"] = table["gist"]
        if depth in ("points", "lines") and table["points"]:
            out["points"] = table["points"]
        if depth == "lines" and picks:
            out["lines"] = [{"name": table["lines"][i]["name"], "text": table["lines"][i]["text"]} for i in sorted(picks)]
        return out

    def _find(self, text, now=None):
        """(found tables as (score, table, strong line matches) best first, cue, informative bigrams).
        A vague pointer back with nothing named gives [(None, latest table, [])]."""
        cue = bool(CUE.search(text))
        # Only bigrams that tell tables apart count as evidence; "하는", "같아" are in nearly every table.
        # With five or more tables, a bigram found in most of them is ordinary talk, not a pointer to one table.
        info = {g for g in grams(CUE.sub(" ", text))
                if g not in CHAT and (self.n < 5 or self.df.get(g, 0) <= .6 * self.n)}
        if not self.tables:
            return [], cue, info
        asked = words(CUE.sub(" ", text))
        if cue and len(info) < 2 and not asked:
            # "저번에 뭐 얘기했지?" names nothing: the latest earlier table is what they mean.
            return [(None, self.tables[0], [])], cue, set()
        topic_bar, line_bar, line_hits = (.25, .35, 3) if cue else (.35, .5, 4)
        found = []
        now = now or time.time()
        for table in self.tables:
            topic = self.score(info, table["topic_grams"])
            scored = sorted(((self.score(info, line["grams"]), len(info & line["grams"]), i)
                             for i, line in enumerate(table["lines"])), reverse=True)
            by_topic = topic >= topic_bar and len(info & table["topic_grams"]) >= 2
            # The opening line only repeats the topic, so it is no memory of what was said.
            strong = [(sc, hits, i) for sc, hits, i in scored if sc >= line_bar and hits >= line_hits
                      and table["lines"][i]["text"] != table["topic"]]
            shared = asked & table["words"]
            if by_topic or strong or len(shared) >= (POINTED_BACK if cue else SAME_SUBJECT):
                # The topic says which table is meant more surely than one similar line; a recent table edges ahead.
                age = max(0., now - table["when"]) / 86400
                found.append((topic + .6 * (strong[0][0] if strong else 0) + len(shared) / max(6, len(asked))
                              + .1 * .5 ** (age / RECENCY_HALF_LIFE_DAYS),
                              table, strong))
        found.sort(key=lambda f: f[0], reverse=True)
        return found, cue, info

