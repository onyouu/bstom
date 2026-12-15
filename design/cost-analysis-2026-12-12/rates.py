import json, glob, statistics as st, time, collections
d = json.load(open(r"C:/Users/PC/AppData/Local/Temp/claude/s/700134590163/scratchpad/cost/data.json", encoding="utf-8"))
SR = r"C:/Users/PC/AppData/Local/Temp/claude/s/700134590163/scratchpad/server_records/"
# JEV billing outliers
de = [c for c in d["calls"] if c["kind"] == "decision" and c["cost"]]
out = [c for c in de if c["cost"] > 0.002]
print("JEV outliers", len(out), "of", len(de), "share of JEV $", round(sum(c["cost"] for c in out) / sum(c["cost"] for c in de), 3),
      collections.Counter(time.strftime("%m-%d", time.localtime(c["ts"])) for c in out), "mean", round(st.mean(c["cost"] for c in out), 5))
# active friend-line rate per table, current pacing (normal 6 s floor from 2026-12-08 16:00)
CUT = time.mktime((2026, 12, 8, 16, 0, 0, 0, 0, -1))
rows = []
for p in glob.glob(SR + "*.json"):
    r = json.load(open(p, encoding="utf-8"))
    ms = [m for m in r["messages"] if m.get("text") and m.get("timestamp")]
    if not ms or ms[0]["timestamp"] < CUT: continue
    active = sum(min(b["timestamp"] - a["timestamp"], 0) or (b["timestamp"] - a["timestamp"]) for a, b in zip(ms, ms[1:]) if b["timestamp"] - a["timestamp"] < 120)
    fr = sum(1 for m in ms if m["speaker"] != "user"); us = len(ms) - fr
    wall = ms[-1]["timestamp"] - ms[0]["timestamp"]
    rows.append((r["id"][:8], r.get("speed"), fr, us, round(active / 60, 1), round(wall / 60, 1), round(fr / (active / 60), 1) if active else None))
for x in sorted(rows, key=lambda x: -x[2]): print(x)
rates = [x[6] for x in rows if x[6] and x[2] >= 20]
print("active lines/min (>=20 lines):", "n", len(rates), "mean", round(st.mean(rates), 2), "sd", round(st.pstdev(rates), 2), "min", min(rates), "max", max(rates))
# gap distribution current normal
g = []
for p in glob.glob(SR + "*.json"):
    r = json.load(open(p, encoding="utf-8"))
    ms = [m for m in r["messages"] if m.get("text") and m.get("timestamp")]
    if not ms or ms[0]["timestamp"] < CUT or (r.get("speed") or "normal") != "normal": continue
    g += [b["timestamp"] - a["timestamp"] for a, b in zip(ms, ms[1:]) if a["speaker"] != "user" and b["speaker"] != "user" and 0 < b["timestamp"] - a["timestamp"] < 60]
print("current normal friend->friend gap: n", len(g), "mean", round(st.mean(g), 2), "sd", round(st.pstdev(g), 2), "p50", round(st.median(g), 1), "p90", round(sorted(g)[int(.9*len(g))], 1), "max", round(max(g), 1))
