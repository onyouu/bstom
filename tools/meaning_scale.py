"""Where the meaning temperature's scale should sit (compass.NEW_LOW, NEW_HIGH), from this PC's own saved tables.

    python tools/meaning_scale.py                 # what would be sent and its price; nothing is sent
    python tools/meaning_scale.py --send          # ask the embedding model once per line, then print the numbers

Prints, by line of the stretch, how far the last lines are from the closest line before them (1 - cosine), next to the
share of new words, and the same for a control: friend lines drawn from different tables, which cannot circle.
Vectors are kept in --cache so a second run costs nothing. Only numbers are printed, never what was said.
"""
import argparse
import asyncio
import glob
import hashlib
import json
import random
import statistics
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bstom import compass  # noqa: E402
from bstom.config import Settings  # noqa: E402
from bstom.meaning import MAX_CHARS, MeaningReader  # noqa: E402

PRICE = 0.00000001  # baai/bge-m3, dollars per token (2026-12)


def stretches(folder, shortest):
    """Friend lines between two user lines, from real-model tables."""
    for path in sorted(glob.glob(f"{folder}/*.json")):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or data.get("mode") == "mock":
            continue
        run = []
        for m in [*data.get("messages", []), {"speaker": "user", "text": "-"}]:
            if not m.get("text") or m.get("flag"):
                continue
            if m["speaker"] != "user":
                run.append({"id": hashlib.sha1(m["text"][:MAX_CHARS].encode()).hexdigest(), "speaker": m["speaker"], "text": m["text"]})
                continue
            if len(run) >= shortest:
                yield data.get("goal") or data.get("topic") or "", run[:40]
            run = []


def gap(lines, vectors):
    low, high, compass.NEW_LOW, compass.NEW_HIGH = compass.NEW_LOW, compass.NEW_HIGH, 0, 1
    try:
        return compass.newness(lines, vectors)
    finally:
        compass.NEW_LOW, compass.NEW_HIGH = low, high


async def vectors_for(texts, cache):
    known = json.loads(cache.read_text()) if cache.exists() else {}
    missing = [k for k in texts if k not in known]
    reader = MeaningReader(Settings())
    spent = []
    table = SimpleNamespace(calls=0, call_counts={}, emit=lambda name, *_, **data: spent.append(data.get("cost") or 0) if name == "usage" else None)
    for i in range(0, len(missing), 64):
        keys = missing[i:i + 64]
        found = await reader.read(table, [texts[k] for k in keys])
        if not found:
            raise SystemExit("the embedding model gave no answer")
        known.update((k, [round(x, 5) for x in v]) for k, v in zip(keys, found))
        cache.write_text(json.dumps(known))
    await reader.close()
    print(f"sent {len(missing)} lines, reported cost ${sum(spent):.6f}")
    return known


def show(name, runs, vectors):
    print(f"\n{name}: {len(runs)} stretches\nline  distance  p10   p90   new words")
    for n in (4, 6, 8, 10, 12, 14, 16, 18, 20, 25, 30, 35):
        rows = [(gap(r[:n], vectors), compass.freshness(r[:n], goal)) for goal, r in runs if len(r) >= n]
        gaps = sorted(g for g, _ in rows if g is not None)
        if len(gaps) >= 5:
            words = [w for _, w in rows if w is not None]
            print(f"{n:4}  {statistics.mean(gaps):.3f}     {gaps[len(gaps) // 10]:.3f} {gaps[len(gaps) * 9 // 10]:.3f}  {statistics.mean(words):.2f}   ({len(gaps)})")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="data")
    p.add_argument("--shortest", type=int, default=12)
    p.add_argument("--cache", type=Path, required="--send" in sys.argv)
    p.add_argument("--send", action="store_true")
    a = p.parse_args()
    runs = list(stretches(a.data, a.shortest))
    texts = {l["id"]: l["text"] for _, r in runs for l in r}
    tokens = sum(len(t.encode()) for t in texts.values()) // 2
    print(f"{len(runs)} stretches, {len(texts)} lines, at most {tokens} tokens, about ${tokens * PRICE:.5f}")
    if not a.send:
        return
    vectors = asyncio.run(vectors_for(texts, a.cache))
    show("saved tables", runs, vectors)
    rng, pool = random.Random(7), [l for _, r in runs for l in r]
    show("control (lines from different tables)", [("", rng.sample(pool, min(40, len(pool)))) for _ in range(40)], vectors)


if __name__ == "__main__":
    main()
