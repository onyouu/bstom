"""Offline replay of finished tables: what v21's ledger would have kept at T10/20/30/40.

    python tools/replay_outcome.py eval/v20/transcripts.md --out eval/v20-replay

No model call. For each session and cut it rebuilds the ledger from the lines visible at that point and
records the explicit conditions, allocation checks, early ideas restored to the friends' view, unsupported
specifics and line chains; with --results it also writes the no-model result text (`fallback_outcome`).
With --live ID[,ID...] it also makes one real result call per listed session at the last cut, using the
configured speech provider (.env.local) — the "result assembly only" experiment, dialogue unchanged. It spends
API budget, so it is never the default.
"""
import asyncio
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bstom.outcome import Ledger, assemble_messages, fallback_outcome, finish_outcome, task_view  # noqa: E402

SPEAKERS = {"**나**": "user", "나": "user", "민트": "naru", "보라": "sol", "핑크": "mio"}
HEAD = re.compile(r"^# \d+\. (\S+) (.+)$")
META = re.compile(r"^`(?:[^·`]+ · )?(.+?) · 난이도 (\d) · (.+?) · (.+?) · ")
TURN = re.compile(r"^T(\d+) (\*\*나\*\*|민트|보라|핑크): (.*)$")


def read_transcripts(path):
    sessions, current = [], None
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        if m := HEAD.match(raw):
            current = {"id": m.group(1), "title": m.group(2), "lines": []}
            sessions.append(current)
        elif current is not None and (m := META.match(raw)) and "domain" not in current:
            current.update(domain=m.group(1), difficulty=int(m.group(2)), task_type=m.group(3), capability=m.group(4))
        elif current is not None and (m := TURN.match(raw)):
            name = "나" if m.group(2) == "**나**" else m.group(2)
            current["lines"].append({"speaker": SPEAKERS[m.group(2)], "name": name, "text": m.group(3)})
        elif current is not None and current["lines"] and raw.strip() and not raw.startswith(("#", ">", "`", "---", "**결과")):
            current["lines"][-1]["text"] += "\n" + raw  # a line that wrapped inside one utterance
    return sessions


STRICT_CHAINS = False


def make_ledger(lines):
    return Ledger(lines, strict_chains=STRICT_CHAINS)


def replay(session, cut):
    ledger = make_ledger(session["lines"][:cut])
    view = task_view(ledger)
    allocations = [l for l in ledger.lines if l.get("allocation_check")]
    chains = ledger.chains()
    return {"id": session["id"], "cut": cut, "lines": len(ledger.lines),
            "conditions": [c["label"] for c in ledger.constraints],
            "condition_kinds": sorted({c["kind"] for c in ledger.constraints}),
            "deliverables": ledger.deliverables,
            "allocations": [{"turn": l["turn"], **{k: v for k, v in l["allocation_check"].items() if k in ("outcome", "evidence")}}
                            for l in allocations],
            "earlier_ideas": [i["turn"] for i in view.get("earlier_ideas", [])],
            "unverified": [f"{u['turn']} {u['value']}" for u in ledger.unverified(limit=20)],
            "chains": [c["turns"] for c in chains],
            "chain_with_three_friends": any(len(set(c["speakers"])) >= 3 and "revise" in c["relations"] for c in chains),
            "task_view_chars": len(json.dumps(view, ensure_ascii=False))}


class _Table:
    """The bits of a Session that a provider's gate touches."""

    def __init__(self):
        self.id, self.calls, self.call_counts, self.usage = "replay", 0, {"decision": 0, "speech": 0}, []

    def emit(self, kind, agent_id=None, **data):
        if kind == "usage":
            self.usage.append(data)


async def live_results(sessions, ids, cut, out):
    from bstom.config import Settings
    from bstom.llm import CallGate, make_provider
    settings = Settings()
    if not settings.live_available:
        raise SystemExit("live model is not configured")
    provider = make_provider(settings, CallGate(settings))
    table = _Table()
    try:
        with open(out / "live_results.md", "w", encoding="utf-8") as fh, open(out / "live_results.jsonl", "w", encoding="utf-8") as raw:
            for s in [s for s in sessions if s["id"] in ids]:
                ledger = make_ledger(s["lines"][:cut])
                try:
                    text = await provider.complete(assemble_messages(ledger, "replay"), table, kind="result",
                                                   max_tokens=settings.result_max_output_tokens)
                    outcome = finish_outcome(ledger, text, "replay")
                except Exception as exc:  # keep going; record the failure instead of a result
                    outcome = fallback_outcome(ledger, "replay", f"결과 호출 실패: {type(exc).__name__}")
                raw.write(json.dumps({"id": s["id"], "cut": cut, "outcome": outcome}, ensure_ascii=False) + "\n")
                fh.write(f"# {s['id']} {s['title']} (T{cut})\n\n{outcome['text']}\n\n---\n\n")
                print(s["id"], outcome["source"], flush=True)
    finally:
        await provider.close()
    (out / "live_usage.json").write_text(json.dumps(table.usage, ensure_ascii=False), encoding="utf-8")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("transcripts")
    p.add_argument("--out", required=True)
    p.add_argument("--cuts", default="10,20,30,40")
    p.add_argument("--results", action="store_true", help="also write the no-model result text at the last cut")
    p.add_argument("--live", default="", help="comma-separated session IDs for real result calls (spends API budget)")
    p.add_argument("--strict-chains", action="store_true", help="v22 D: only chains whose every step changed the idea")
    args = p.parse_args()
    global STRICT_CHAINS
    STRICT_CHAINS = args.strict_chains
    sessions = read_transcripts(args.transcripts)
    cuts = [int(c) for c in args.cuts.split(",")]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = [replay(s, cut) for s in sessions for cut in cuts]
    with open(out / "replay.jsonl", "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    if args.results:
        with open(out / "ledger_results.md", "w", encoding="utf-8") as fh:
            for s in sessions:
                result = fallback_outcome(make_ledger(s["lines"][:cuts[-1]]), "replay")
                fh.write(f"# {s['id']} {s['title']}\n\n{result['text']}\n\n---\n\n")
    n = len(sessions)
    summary = {"sessions": n, "turns": sum(len(s["lines"]) for s in sessions), "by_cut": {}}
    for cut in cuts:
        at = [r for r in rows if r["cut"] == cut]
        summary["by_cut"][cut] = {
            "with_explicit_conditions": sum(bool(r["conditions"]) for r in at),
            "condition_kinds": dict(Counter(k for r in at for k in r["condition_kinds"])),
            "with_allocation_candidates": sum(bool(r["allocations"]) for r in at),
            "allocation_candidates_pass_fail": dict(Counter(a["outcome"] for r in at for a in r["allocations"])),
            "with_restored_earlier_ideas": sum(bool(r["earlier_ideas"]) for r in at),
            "with_unverified_specifics": sum(bool(r["unverified"]) for r in at),
            "with_three_friend_revision_chain": sum(r["chain_with_three_friends"] for r in at),
            "task_view_chars_mean": round(sum(r["task_view_chars"] for r in at) / max(1, len(at))),
            "task_view_chars_max": max((r["task_view_chars"] for r in at), default=0),
        }
    by_capability = Counter()
    for s in sessions:
        last = next(r for r in rows if r["id"] == s["id"] and r["cut"] == cuts[-1])
        if last["unverified"]:
            by_capability[s.get("capability", "?")] += 1
    summary["unverified_by_capability_at_last_cut"] = dict(by_capability)
    summary["capability_sizes"] = dict(Counter(s.get("capability", "?") for s in sessions))
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.live:
        asyncio.run(live_results(sessions, set(args.live.split(",")), cuts[-1], out))


if __name__ == "__main__":
    main()
