"""Phase 4: run real tables headless and record their cost, under a hard spending cap. PAID: uses the configured
providers (.env.local). Never run it without an agreed budget.

    .venv/Scripts/python.exe -X utf8 tools/live_eval.py --scenarios s.json --out DIR --ledger spend.json \
        --cap 0.90 --table-cap 0.06 --variant lean [--variant full] [--only name,...]

scenarios JSON: [{"name": "...", "topic": "...", "drift": "balanced", "lines": 12, "language": "ko",
                  "user": {"4": "user line said after the 4th friend line", ...}}]

Before every table the ledger's spent total plus that table's own hard cap must stay under --cap, or the table is
skipped. Each table's hard cap is the engine's own per-table cost limit (Phase 1), so an in-flight call cannot
take it past its cap. Data goes to --out (a temporary directory), never to data/. Keys are never printed.
"""
import argparse
import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bstom.config import Settings  # noqa: E402
from bstom.engine import Session  # noqa: E402
from bstom.llm import CallGate, make_provider  # noqa: E402

VARIANTS = {
    "full": {"speech_context": "full", "jev_short_ids": False, "adaptive_prefetch": False},   # Phase 3 prompts
    "lean": {"speech_context": "lean", "jev_short_ids": True, "adaptive_prefetch": False},    # Phase 4 prompts
}
FAST = {"turn_pause_seconds": 0, "turn_reading_chars_per_second": 0, "brainstorm_pause_seconds": .3,
        "reevaluate_seconds": .3, "unwatched_pause_seconds": 0, "max_autonomous_turns": 0, "typing_hold_seconds": 0}


def load_ledger(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"entries": []}


def spent(ledger):
    return round(sum(e["cost"] for e in ledger["entries"]), 6)


async def run_table(scenario, variant, out, table_cap):
    settings = Settings(data_dir=str(out / "data"), session_max_cost_usd=table_cap, **FAST, **VARIANTS[variant])
    if settings.bstom_mode != "compatible":
        raise SystemExit("live_eval needs BSTOM_MODE=compatible (real providers)")
    provider = make_provider(settings, CallGate(settings))
    session = Session(scenario["topic"], provider, settings, "compatible", conversation_style="focused",
                      drift=scenario.get("drift", "balanced"), language=scenario.get("language", "ko"))
    user = {int(k): v for k, v in scenario.get("user", {}).items()}
    target = scenario.get("lines", 12)
    started = time.monotonic()
    await session.start()
    said = set()
    try:
        while time.monotonic() - started < 60 + 25 * target:
            friends = sum(1 for m in session.messages if m.speaker != "user" and m.text and m.finished)
            if friends in user and friends not in said and not session.active_agent:
                said.add(friends)
                await session.user_message(user[friends])
            if friends >= target or session.status != "running" or (session.phase == "quiet" and not
                                                                       any(k > friends for k in user)):
                break
            if session.phase == "quiet":
                nxt = min(k for k in user if k > friends)
                said.add(nxt)
                await session.user_message(user[nxt])
            await asyncio.sleep(.2)
    finally:
        await session.end("eval")
        await asyncio.sleep(.5)
        if hasattr(provider, "close"):
            await provider.close()
    calls = [e["data"] | {"agent": e.get("agent_id")} for e in session.events if e["type"] == "api_call"]
    usage = session.usage_view()
    return {"scenario": scenario["name"], "variant": variant, "drift": session.drift, "optimizations": session.optimizations(),
            "phase": session.phase, "quiet_reason": session.quiet_reason, "seconds": round(time.monotonic() - started, 1),
            "usage": usage, "cost": round(usage["cost"] + usage["estimated_cost"], 6), "calls": calls,
            "events": {t: sum(1 for e in session.events if e["type"] == t) for t in
                       ("decision_fallback", "conversation_rest", "thinking_redirect", "speech_unused", "provider_error")},
            "messages": [{"speaker": m.speaker, "name": m.name, "text": m.text, "flag": m.flag}
                         for m in session.messages if m.text]}


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--ledger", required=True)
    parser.add_argument("--cap", type=float, required=True, help="stop before the ledger could pass this total")
    parser.add_argument("--table-cap", type=float, default=0.06)
    parser.add_argument("--variant", action="append", choices=sorted(VARIANTS), required=True)
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    out, ledger_path = Path(args.out), Path(args.ledger)
    out.mkdir(parents=True, exist_ok=True)
    scenarios = json.loads(Path(args.scenarios).read_text(encoding="utf-8"))
    only = {x for x in args.only.split(",") if x}
    for scenario in scenarios:
        if only and scenario["name"] not in only:
            continue
        for variant in args.variant:
            ledger = load_ledger(ledger_path)
            if spent(ledger) + args.table_cap > args.cap:
                print(f"SKIP {scenario['name']}/{variant}: spent ${spent(ledger):.4f} + table cap ${args.table_cap} > cap ${args.cap}")
                continue
            result = await run_table(scenario, variant, Path(tempfile.mkdtemp(dir=out)), args.table_cap)
            ledger["entries"].append({"label": f"{scenario['name']}/{variant}", "cost": result["cost"],
                                      "calls": result["usage"]["calls"], "at": time.time()})
            ledger_path.write_text(json.dumps(ledger, indent=1), encoding="utf-8")
            (out / f"{scenario['name']}__{variant}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            friends = sum(1 for m in result["messages"] if m["speaker"] != "user")
            print(f"{scenario['name']}/{variant}: {friends} lines, ${result['cost']:.4f}, calls {result['usage']['calls']}, "
                  f"phase {result['phase']}, total spent ${spent(ledger):.4f}")


if __name__ == "__main__":
    asyncio.run(main())
