"""Idea-board numbers for saved tables (no model call, nothing leaves this PC).

    python tools/thinking_stats.py data/*.json                 # one row per table
    python tools/thinking_stats.py --show 40 data/<id>.json    # the first 40 friend lines with their relation
    python tools/thinking_stats.py --csv out.csv data/*.json

Reads `messages` from saved table JSON, rebuilds the ledger and the idea board exactly as the engine does,
and prints branches, depth, combinations, hypotheses, repeat and detail rates. Used for the Phase 2 baseline
(old engine, real logs) and for comparing runs of the new engine. Word overlap is a proxy for meaning; read
`--show` output before trusting a rate.
"""
import argparse
import csv
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bstom.outcome import Ledger  # noqa: E402
from bstom.thinking import IdeaBoard  # noqa: E402


def board_of(data):
    lines = [{"id": m.get("id"), "speaker": m["speaker"], "name": m.get("name", ""), "text": m.get("text", "")}
             for m in data.get("messages", []) if m.get("text") and not m.get("flag")]
    ledger = Ledger(lines, topic=data.get("topic", ""))
    return IdeaBoard(data.get("topic", "")).sync(ledger.lines), ledger


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--show", type=int, default=0)
    parser.add_argument("--csv")
    parser.add_argument("--first", type=int, default=0, help="only the first N lines of each table")
    args = parser.parse_args()
    rows = []
    for pattern in args.paths:
        for path in sorted(glob.glob(pattern)):
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if args.first:
                data["messages"] = data.get("messages", [])[:args.first]
            board, ledger = board_of(data)
            stats = board.stats()
            if stats["friend_lines"] < 3:
                continue
            row = {"table": Path(path).stem[:8], "topic": (data.get("topic") or "")[:24], "drift": data.get("drift", ""), **stats}
            rows.append(row)
            if args.show:
                print(f"\n== {row['table']} {row['topic']}")
                for line, info in list(zip(ledger.lines, board.lines))[:args.show]:
                    print(f"T{line['turn']:>3} {line['name'][:2]:>2} {info['rel'] or '-':>10} {info['idea'] or '':>5}  {line['text'][:70]}")
    if not rows:
        return
    keys = list(rows[0])
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, keys)
            writer.writeheader()
            writer.writerows(rows)
    print("\t".join(keys))
    for row in rows:
        print("\t".join(str(row[k]) for k in keys))
    total = sum(r["friend_lines"] for r in rows)
    weighted = lambda k: sum(r[k] * r["friend_lines"] for r in rows) / max(1, total)
    print(f"\n{len(rows)} tables, {total} friend lines | repeat {weighted('repeat_rate'):.3f} detail {weighted('detail_rate'):.3f} "
          f"react {weighted('react_rate'):.3f} | combines {sum(r['combines'] for r in rows)} hypotheses {sum(r['hypotheses'] for r in rows)} "
          f"revisions {sum(r['revisions'] for r in rows)}")


if __name__ == "__main__":
    main()
