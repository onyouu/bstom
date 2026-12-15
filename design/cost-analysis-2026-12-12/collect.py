"""Cost report data: every usage record we have, per call, with its table, line index, date and source."""
import json, glob, collections, time, statistics as st, os
ROOT = r"C:/Users/PC/OneDrive/Desktop/과학고/BSTOM/"
SR = r"C:/Users/PC/AppData/Local/Temp/claude/s/700134590163/scratchpad/server_records/"
P4 = r"C:/Users/PC/AppData/Local/Temp/claude/s/700134590163/scratchpad/p4/runs/"
calls = []   # dict(src, table, kind, idx (friend lines before it), ts, prompt, cached, out, reasoning, cost, ms, status)
tables = []  # dict(src, table, topic, speed, drift, lines, users, t0, t1, call_counts, cost_known, gaps)

def friend_index(messages, ts):
    return sum(1 for m in messages if m.get("speaker") != "user" and m.get("text") and m.get("timestamp", 0) <= ts)

def add_table(src, rec):
    msgs = [m for m in rec.get("messages", []) if m.get("text")]
    ts = [m["timestamp"] for m in msgs if m.get("timestamp")]
    fr = [m for m in msgs if m["speaker"] != "user"]
    gaps = []
    for a, b in zip(msgs, msgs[1:]):
        if a["speaker"] != "user" and b["speaker"] != "user" and a.get("timestamp") and b.get("timestamp"):
            gaps.append(b["timestamp"] - a["timestamp"])
    tables.append(dict(src=src, table=rec.get("id", "")[:8], topic=rec.get("topic", "")[:30], speed=rec.get("speed") or "normal",
                       drift=rec.get("drift"), lines=len(fr), users=len(msgs) - len(fr), t0=min(ts) if ts else 0,
                       t1=max(ts) if ts else 0, call_counts=rec.get("call_counts") or {}, usage=rec.get("usage"),
                       gaps=gaps, status=rec.get("status"), pause_reason=rec.get("pause_reason"),
                       user_ts=[m["timestamp"] for m in msgs if m["speaker"] == "user" and m.get("timestamp")]))
    return msgs

# Local logs (2026-12-04..07): events in data/<id>.jsonl, table in data/<id>.json
for p in glob.glob(ROOT + "data/*.jsonl"):
    try:
        rec = json.load(open(p[:-1], encoding="utf-8"))
    except Exception:
        continue
    msgs = add_table("local", rec)
    for line in open(p, encoding="utf-8"):
        if not line.strip():
            continue
        e = json.loads(line)
        if e.get("type") == "usage":
            d = e["data"]
            calls.append(dict(src="local", table=rec["id"][:8], kind={"jev": "decision"}.get(d.get("call"), d.get("call")),
                              idx=friend_index(msgs, e.get("timestamp", 0)), ts=e.get("timestamp", 0),
                              prompt=d.get("prompt_tokens"), cached=d.get("cached_tokens"), out=d.get("completion_tokens"),
                              reasoning=d.get("reasoning_tokens"), cost=d.get("cost"), ms=None, status="ok"))
# Server copies (last 100 events per table only; call_counts are complete)
for p in glob.glob(SR + "*.json"):
    rec = json.load(open(p, encoding="utf-8"))
    msgs = add_table("server", rec)
    for e in rec.get("events") or []:
        if e.get("type") == "usage":
            d = e["data"]
            calls.append(dict(src="server", table=rec["id"][:8], kind={"jev": "decision"}.get(d.get("call"), d.get("call")),
                              idx=friend_index(msgs, e.get("timestamp", 0)), ts=e.get("timestamp", 0),
                              prompt=d.get("prompt_tokens"), cached=d.get("cached_tokens"), out=d.get("completion_tokens"),
                              reasoning=d.get("reasoning_tokens"), cost=d.get("cost"), ms=None, status="ok"))
# Phase 4 runs (2026-12-10, api_call events: every call with status and latency)
for p in glob.glob(P4 + "*.json"):
    r = json.load(open(p, encoding="utf-8"))
    name = os.path.basename(p)[:-5]
    k = 0
    for c in r["calls"]:
        calls.append(dict(src="p4:" + r["variant"], table=name, kind=c["kind"], idx=None, ts=0, prompt=c.get("prompt_tokens"),
                          cached=c.get("cached_tokens"), out=c.get("completion_tokens"), reasoning=c.get("reasoning_tokens"),
                          cost=c["cost"] if c["cost_source"] == "reported" else None, est=c["cost"] if c["cost_source"] != "reported" else None,
                          ms=c["milliseconds"], status=c["status"]))
    tables.append(dict(src="p4:" + r["variant"], table=name, topic=r["scenario"], speed="(fast eval)", drift=r["drift"],
                       lines=sum(1 for m in r["messages"] if m["speaker"] != "user"), users=sum(1 for m in r["messages"] if m["speaker"] == "user"),
                       cost=r["cost"], usage=r["usage"], gaps=[], call_counts=r["usage"]["by_kind"]))
json.dump({"calls": calls, "tables": tables}, open(r"C:/Users/PC/AppData/Local/Temp/claude/s/700134590163/scratchpad/cost/data.json", "w", encoding="utf-8"))
print(len(calls), "calls", len(tables), "tables")
print(collections.Counter((c["src"], c["kind"]) for c in calls))
