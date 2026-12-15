"""Phase 4: what each part of the JEV request and the speech prompt costs, on saved tables (no model call).

    .venv/Scripts/python.exe -X utf8 tools/prompt_profile.py data/<id>.json [more.json ...] [--at 6,11,21,41] [--csv]

For each table and cut point it rebuilds the JEV payload and the speech prompt the engine would send for the next
line, splits them into parts, and prints bytes and estimated tokens per part. Tokens are an estimate
(`TOKENS_PER_BYTE`, calibrated against the provider's reported prompt_tokens; see design/PHASE4-REPORT-*.md),
not a tokenizer count. The speech prompt's cached prefix is reported apart: it is billed at the cache price
when the provider reuses it.
"""
import argparse
import json
import statistics
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bstom.config import Settings  # noqa: E402
from bstom.engine import Session  # noqa: E402
from bstom.jev import JevSelector  # noqa: E402
from bstom.models import Decision, Message  # noqa: E402
from bstom.prompts import speech_messages  # noqa: E402
from bstom.variety import turn_shape  # noqa: E402

# Calibrated 2026-12-09: provider-reported prompt_tokens (speech ~3,400, JEV ~10,400 a call in the logs) over the
# UTF-8 bytes this tool rebuilds for comparable tables. An estimate, not a tokenizer.
TOKENS_PER_BYTE = {"speech": 0.25, "jev": 0.37}


def size(value):
    return len((value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, separators=(",", ":"))).encode())


def table_session(record, upto, settings):
    session = Session(record.get("topic", ""), None, settings, conversation_style=record.get("conversation_style") or "focused",
                      drift=record.get("drift") or "balanced", language=record.get("language") or "ko")
    for m in [m for m in record["messages"] if m.get("text")][:upto]:
        session.messages.append(Message(m["speaker"], m.get("name", ""), m["text"], finished=True, id=m.get("id")))
    return session


def speech_parts(messages):
    parts = {"system (cached prefix)": size(messages[0]["content"])}
    try:
        context = json.loads(messages[1]["content"])
        for key, value in context.items():
            parts[f"context.{key}"] = size(value) + len(key) + 4
    except (ValueError, TypeError):
        parts["context"] = size(messages[1]["content"])
    parts["recent chat"] = sum(size(m["content"]) + 20 for m in messages[2:-1])
    parts["turn instructions"] = size(messages[-1]["content"])
    return parts


def jev_parts(payload):
    parts = {}
    for key, value in payload.items():
        if isinstance(value, dict) and key in ("state", "questions"):
            for sub, inner in value.items():
                parts[f"{key}.{sub}"] = size(inner) + len(sub) + 4
        else:
            parts[key] = size(value) + len(key) + 4
    return parts


def profile(record, upto, settings):
    session = table_session(record, upto, settings)
    payload = JevSelector(settings).payload_for(session)
    agent = next(a for a in session.agents if a.id != session.messages[-1].speaker)
    view = session.view()
    board = session.thinking()
    shape = turn_shape(view["recent"], [], [], len(session.messages), drift=session.drift, since_user=session.since_user(),
                       signals={}, flow=session.current_flow(), table={"explored": board.explored(3)})
    view["stance"], view["turn_shape"] = board.stance(agent.id), shape
    decision = Decision(desire=.9, relevance=.8, novelty=.5, thought="생각", interest="", reply_to=session.messages[-1].id)
    return jev_parts(payload), speech_parts(speech_messages(agent, view, decision))


# Effective prices measured from the providers' own per-call cost reports (2026-12-04..09 logs, see the Phase 4
# report): Gemini speech input not cached / cached, and JEV per input token (its output cost folded in).
PRICE = {"speech_uncached": 0.785e-6, "speech_cached": 0.11e-6, "jev": 0.042e-6}


def run(paths, cuts, settings, csv=False):
    totals = {"jev": defaultdict(list), "speech": defaultdict(list)}
    whole = {"jev": [], "speech": []}
    for path in paths:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
        lines = [m for m in record.get("messages", []) if m.get("text")]
        for upto in cuts:
            if upto > len(lines):
                continue
            jev, speech = profile(record, upto, settings)
            for kind, parts in (("jev", jev), ("speech", speech)):
                whole[kind].append(sum(parts.values()))
                for key, value in parts.items():
                    totals[kind][key].append(value)
                if csv:
                    for key, value in parts.items():
                        print(f"{Path(path).stem[:8]},{upto},{kind},{key},{value}")
    return totals, whole


def report(totals, whole):
    for kind in ("speech", "jev"):
        n = len(whole[kind])
        if not n:
            continue
        total = statistics.mean(whole[kind])
        print(f"\n{kind}: {n} prompts, mean {total:.0f} bytes ≈ {total * TOKENS_PER_BYTE[kind]:.0f} tokens (estimate)")
        rows = sorted(((sum(v) / n, k) for k, v in totals[kind].items()), reverse=True)
        for mean, key in rows:
            if mean >= 20:
                print(f"  {key:<34} {mean:7.0f} B  {100 * mean / total:5.1f}%  ≈{mean * TOKENS_PER_BYTE[kind]:6.0f} tok")


def line_cost(totals, whole):
    """Estimated cost of one line (one JEV + one speech call) if the cached prefix is always reused."""
    n = len(whole["speech"])
    cached = sum(totals["speech"]["system (cached prefix)"]) / n
    uncached = statistics.mean(whole["speech"]) - cached
    jev = statistics.mean(whole["jev"])
    tok = TOKENS_PER_BYTE
    cost = {"speech_uncached": uncached * tok["speech"] * PRICE["speech_uncached"],
            "speech_cached": cached * tok["speech"] * PRICE["speech_cached"],
            "jev": jev * tok["jev"] * PRICE["jev"]}
    return {"speech_cached_B": round(cached), "speech_uncached_B": round(uncached), "jev_B": round(jev),
            **{k: round(v, 6) for k, v in cost.items()}, "line": round(sum(cost.values()), 6)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tables", nargs="+")
    parser.add_argument("--at", default="6,11,21,41")
    parser.add_argument("--csv", action="store_true")
    parser.add_argument("--compare", action="store_true", help="Phase 3 prompts (full) against Phase 4 (lean)")
    args = parser.parse_args()
    cuts = [int(x) for x in args.at.split(",")]
    base = dict(_env_file=None, data_dir=tempfile.mkdtemp(), jev_api_key="profile")
    if not args.compare:
        totals, whole = run(args.tables, cuts, Settings(**base), args.csv)
        if not args.csv:
            report(totals, whole)
            print("\nper line (estimate):", line_cost(totals, whole))
        return
    results = {}
    for name, extra in (("full", dict(speech_context="full", jev_short_ids=False)), ("lean", {})):
        totals, whole = run(args.tables, cuts, Settings(**base, **extra))
        results[name] = line_cost(totals, whole)
        print(name, results[name])
    a, b = results["full"], results["lean"]
    print(f"speech uncached {a['speech_uncached_B']} -> {b['speech_uncached_B']} B ({b['speech_uncached_B'] / a['speech_uncached_B'] - 1:+.1%}),"
          f" JEV {a['jev_B']} -> {b['jev_B']} B ({b['jev_B'] / a['jev_B'] - 1:+.1%}),"
          f" line ${a['line']:.5f} -> ${b['line']:.5f} ({b['line'] / a['line'] - 1:+.1%}, estimate)")


if __name__ == "__main__":
    main()
