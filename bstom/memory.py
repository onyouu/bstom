"""The friends' memory of earlier tables with the same person.

Built from the saved table records only (no model call): when the user speaks, earlier tables from the same
browser (or from this PC) are matched against what they said, and the closest lines are handed to the friends
so they can recognise "that thing we talked about last time". Nothing crosses from one visitor to another.
"""
import json
import math
import re
import time
from pathlib import Path

# Generic ways of pointing back at an earlier conversation (not topic words): they lower the match bar
# and ask the friends to recognise it, or to say honestly that they don't remember.
CUE = re.compile(r"저번|지난번|지난 ?번|전에 ?(말|얘기|이야기|했|나왔|나온|한 |우리)|예전|그때|아까 그|기억(나|해|하|이)|했었|했더라|였더라|뭐였지|말했던|얘기했던|이야기했던|했던 거|했던 것")
# Everyday chat words carry no hint of which table is meant (not topic words; the same for every topic).
CHAT = {"우리", "얘기", "이야", "야기", "그거", "그게", "이거", "저거", "다시", "하자", "보자", "해보", "생각", "같이", "하는",
        "있는", "없는", "좋아", "좋은", "근데", "그럼", "그냥", "진짜", "너무", "어떻", "떻게", "했잖", "잖아", "그때", "나온"}
MAX_LINES = 400        # per earlier table
SHOWN_TABLES = 2
SHOWN_LINES = 3


def grams(text):
    """Character bigrams of the words (Korean has no cheap tokenizer; bigrams match across endings)."""
    out = set()
    for word in re.findall(r"[0-9A-Za-z가-힣]+", text.lower()):
        out.update(word[i:i + 2] for i in range(len(word) - 1))
    return out


def owner_of(record):
    """'local' for tables opened on this PC, otherwise the share visitor's cookie id."""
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
            lines = [{"name": "사용자" if m.get("speaker") == "user" else str(m.get("name", "")),
                      "text": str(m["text"]).strip()[:200], "grams": grams(str(m["text"]))}
                     for m in messages[:MAX_LINES]]
            stamp = messages[0].get("timestamp") or path.stat().st_mtime
            topic = str(record.get("topic", "")).strip()[:200]
            tables.append({"id": str(record.get("id", path.stem)), "topic": topic, "topic_grams": grams(topic),
                           "when": stamp, "lines": lines})
        tables.sort(key=lambda t: t["when"], reverse=True)
        return cls(tables)

    def score(self, query, items):
        total = sum(self.weight.get(g, self.unseen) for g in query)
        return (sum(self.weight.get(g, self.unseen) for g in query & items) / total) if total else 0.0

    def recall(self, text):
        """(earlier tables that fit what the user just said, whether they pointed back at an earlier talk)."""
        cue = bool(CUE.search(text))
        # Only bigrams that tell tables apart count as evidence; "하는", "같아" are in nearly every table.
        # With five or more tables, a bigram found in most of them is ordinary talk, not a pointer to one table.
        info = {g for g in grams(CUE.sub(" ", text))
                if g not in CHAT and (self.n < 5 or self.df.get(g, 0) <= .6 * self.n)}
        if not self.tables:
            return [], cue
        if cue and len(info) < 2:
            # "저번에 뭐 얘기했지?" names nothing: the latest earlier table is what they mean.
            table = self.tables[0]
            picks = [i for i, line in enumerate(table["lines"]) if line["name"] != "사용자"][-SHOWN_LINES:]
            return [self.shown(table, picks)], cue
        topic_bar, line_bar, line_hits = (.25, .35, 3) if cue else (.35, .5, 4)
        found = []
        for table in self.tables:
            topic = self.score(info, table["topic_grams"])
            scored = sorted(((self.score(info, line["grams"]), len(info & line["grams"]), i)
                             for i, line in enumerate(table["lines"])), reverse=True)
            by_topic = topic >= topic_bar and len(info & table["topic_grams"]) >= 2
            # The opening line only repeats the topic, so it is no memory of what was said.
            strong = [(sc, i) for sc, hits, i in scored if sc >= line_bar and hits >= line_hits
                      and table["lines"][i]["text"] != table["topic"]]
            if by_topic or strong:
                # With no line that matches, the table's last friend lines show where it ended up.
                picks = [i for sc, i in strong[:SHOWN_LINES]]
                if not any(table["lines"][i]["name"] != "사용자" for i in picks):
                    friends = [i for i, line in enumerate(table["lines"]) if line["name"] != "사용자"]
                    picks += friends[-(SHOWN_LINES - len(picks) or 1):]
                # The topic says which table is meant more surely than one similar line.
                found.append((topic + .6 * (strong[0][0] if strong else 0), table, sorted(picks)))
        found.sort(key=lambda f: f[0], reverse=True)
        return [self.shown(table, picks) for _, table, picks in found[:SHOWN_TABLES]], cue

    @staticmethod
    def shown(table, picks):
        return {"when": when(table["when"]), "topic": table["topic"],
                "lines": [{"name": table["lines"][i]["name"], "text": table["lines"][i]["text"]} for i in picks]}
