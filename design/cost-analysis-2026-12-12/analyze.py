import json, statistics as st, collections, time
d = json.load(open(r"C:/Users/PC/AppData/Local/Temp/claude/s/700134590163/scratchpad/cost/data.json", encoding="utf-8"))
calls, tables = d["calls"], d["tables"]
def q(v, p):
    v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))] if v else None
def day(c): return time.strftime("%m-%d", time.localtime(c["ts"])) if c["ts"] else "12-10"
def period(c):
    if c["src"].startswith("p4"): return c["src"]
    return ("cache" if day(c) >= "12-08" else "nocache") if c["kind"] == "speech" else "all"
def summ(v):
    v = [x for x in v if isinstance(x, (int, float))]
    return dict(n=len(v), mean=round(st.mean(v), 6), p50=q(v, .5), p90=q(v, .9), max=max(v)) if v else None

print("== 1. per-call by kind/period")
g = collections.defaultdict(list)
for c in calls:
    if c["kind"] == "speech" or c["kind"] == "decision":
        g[(c["kind"], period(c) if c["kind"] == "speech" else ("p4" if c["src"].startswith("p4") else "logs"))].append(c)
for k, v in sorted(g.items()):
    print(k, "prompt", summ([c["prompt"] for c in v]), "\n   cached", summ([c["cached"] or 0 for c in v if c["prompt"]]),
          "\n   out", summ([c["out"] for c in v]), "\n   reasoning", summ([c["reasoning"] for c in v]),
          "\n   cost", summ([c["cost"] for c in v]), "\n   ms", summ([c["ms"] for c in v]))
print("cancelled/estimated p4:", [(c["kind"], c["status"], c.get("est"), c["ms"]) for c in calls if c["src"].startswith("p4") and c["status"] != "ok"])
print("other kinds:", [(c["kind"], c["prompt"], c["out"], c["cost"]) for c in calls if c["kind"] not in ("speech", "decision")])

print("== 2. growth with line index (logs, by friend lines before the call)")
bins = [(0, 5), (5, 10), (10, 20), (20, 40), (40, 80), (80, 160), (160, 400), (400, 10**6)]
for kind in ("speech", "decision"):
    for lo, hi in bins:
        v = [c for c in calls if c["kind"] == kind and c["idx"] is not None and lo <= c["idx"] < hi]
        if not v: continue
        sp = [c for c in v if kind == "decision" or period(c) == "nocache"]
        print(kind, f"{lo}-{hi}", "n", len(v), "prompt p50", q([c["prompt"] for c in v], .5), "p90", q([c["prompt"] for c in v], .9),
              "cost p50", q([c["cost"] for c in v if c["cost"]], .5), "p90", q([c["cost"] for c in v if c["cost"]], .9),
              "| nocache-only cost p50", q([c["cost"] for c in sp if c["cost"]], .5) if kind == "speech" else "")

print("== 3. decisions per friend line (complete call counts)")
ratio = []
for t in tables:
    cc = t["call_counts"]; dec = cc.get("decision", 0); sp = cc.get("speech", 0)
    if isinstance(dec, dict): dec, sp = dec["calls"], sp["calls"] if isinstance(sp, dict) else sp
    if t["lines"] >= 5 and sp:
        ratio.append((t["src"], t["table"], t["lines"], dec, sp, round(dec / max(1, t["lines"]), 2), round(sp / max(1, t["lines"]), 2)))
for src in ("local", "server", "p4:full", "p4:lean"):
    v = [r for r in ratio if r[0] == src]
    if v: print(src, len(v), "dec/line p50", q([r[5] for r in v], .5), "mean", round(st.mean([r[5] for r in v]), 2), "max", max(r[5] for r in v),
                "| speech/line p50", q([r[6] for r in v], .5), "mean", round(st.mean([r[6] for r in v]), 2), "max", max(r[6] for r in v))

print("== 4. pace: seconds between consecutive friend lines (no user line between)")
for src in ("local", "server"):
    for sp in ("slow", "normal", "fast"):
        gaps = [g for t in tables if t["src"] == src and t["speed"] == sp for g in t["gaps"] if 0 < g < 120]
        if gaps: print(src, sp, "n", len(gaps), "p10", round(q(gaps, .1), 1), "p50", round(q(gaps, .5), 1), "p90", round(q(gaps, .9), 1),
                       "lines/min at p50", round(60 / q(gaps, .5), 1))
# by date for server (normal changed 12-08)
for t in tables:
    pass
srv = [t for t in tables if t["src"] == "server" and t["t0"]]
for lo, hi, name in ((0, 1796659200, "<=12-07"), (1796659200, 10**10, ">=12-08")):
    gaps = [g for t in srv if lo <= t["t0"] < hi and t["speed"] == "normal" for g in t["gaps"] if 0 < g < 120]
    if gaps: print("server normal", name, "n", len(gaps), "p50", round(q(gaps, .5), 1), "p90", round(q(gaps, .9), 1))

print("== 5. sessions: length, duration, lines")
for src in ("local", "server"):
    v = [t for t in tables if t["src"] == src and t["lines"] >= 1]
    dur = [(t["t1"] - t["t0"]) / 60 for t in v if t["t1"]]
    print(src, "tables", len(v), "lines p50", q([t["lines"] for t in v], .5), "p90", q([t["lines"] for t in v], .9), "max", max(t["lines"] for t in v),
          "| minutes p50", round(q(dur, .5), 1), "p90", round(q(dur, .9), 1), "max", round(max(dur), 1),
          "| user lines p50", q([t["users"] for t in v], .5))
big = max(tables, key=lambda t: t["lines"])
print("largest:", big["src"], big["table"], big["topic"], big["lines"], "lines", round((big["t1"] - big["t0"]) / 3600, 2), "h", big["call_counts"],
      "user times(min from start):", [round((u - big["t0"]) / 60, 1) for u in big["user_ts"]])
