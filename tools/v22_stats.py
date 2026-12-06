"""Transcript-only measurements for the v22 report (no model calls).

    python tools/v22_stats.py v21=eval/v21-run A=eval/v22/A-on E-off=eval/v22/E-off ...

Per condition: first speaker, back-to-back pairs (and at which turn), speaking share, line length
distribution, lines cut mid-sentence, stall rate (B detector, offline) and missing-body rate (C detector).
"""
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bstom.outcome import Ledger  # noqa: E402

# A finished Korean chat line ends in punctuation, an emoticon/laugh, or a sentence-final ending.
FINISHED = re.compile(r"([.!?~…ㅋㅎ)\]\"'”’]|[다요죠네야지어아게래까데걸군나봐자해줘라고]|[\U0001F300-\U0001FAFF])\s*$")


def load(folder):
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(Path(folder, "tables").glob("*.json"))]


def stats(records):
    first, pairs, pair_turns, share, lengths, cut, ellipsis = Counter(), Counter(), Counter(), Counter(), [], 0, 0
    stalled = body_missing = body_eligible = 0
    for d in records:
        lines = d["lines"]
        friends = [(i, m) for i, m in enumerate(lines, 1) if m["speaker"] != "user"]
        if friends:
            first[friends[0][1]["speaker"]] += 1
        for (i, a), (j, b) in zip(friends, friends[1:]):
            if a["speaker"] == b["speaker"] and j == i + 1:
                pairs[b["speaker"]] += 1
                pair_turns[j] += 1
        for _, m in friends:
            share[m["speaker"]] += 1
            lengths.append(len(m["text"]))
            text = m["text"].rstrip()
            ellipsis += text.endswith(("…", "..."))
            cut += not FINISHED.search(text) or text.endswith(("…", "..."))
        if any(Ledger(lines[:n]).stalled() for n in range(10, len(lines) + 1)):
            stalled += 1
        texty = Ledger(lines[:1]).deliverables
        if {"편지 전문", "작품 전문", "사용자에게 보여줄 문장"} & set(texty["items"]):
            body_eligible += 1
            body_missing += Ledger(lines).missing_body(40) is not None
    total = sum(share.values()) or 1
    q = sorted(lengths)
    pct = lambda p: q[min(len(q) - 1, int(len(q) * p))] if q else None
    return {"sessions": len(records), "first_speaker": dict(first), "back_to_back_pairs": sum(pairs.values()),
            "pairs_by_speaker": dict(pairs), "pairs_at_turn": dict(sorted(pair_turns.items())),
            "share": {k: round(v / total, 3) for k, v in sorted(share.items())},
            "length": {"mean": round(statistics.mean(lengths), 1) if lengths else None, "p10": pct(.1), "p50": pct(.5),
                       "p90": pct(.9), "max": max(lengths) if lengths else None, "over_120": sum(l > 120 for l in lengths)},
            "friend_lines": len(lengths), "cut_lines": cut, "ellipsis_endings": ellipsis,
            "stalled_sessions": stalled, "text_deliverable_sessions": body_eligible, "no_body_at_end": body_missing}


if __name__ == "__main__":
    out = {}
    for spec in sys.argv[1:]:
        label, folder = spec.split("=", 1)
        out[label] = stats(load(folder))
        print(label, json.dumps(out[label], ensure_ascii=False))
