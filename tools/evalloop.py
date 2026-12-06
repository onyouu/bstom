"""Unattended BSTOM runs over a topic set, kept as readable transcripts for later scoring.

    python tools/evalloop.py run --topics eval/topics/bstom_topics_100.json --label v20 --out eval/v20
    python tools/evalloop.py book eval/v20          # rebuild transcripts.md and run_log.csv

Topic set: the JSON array from bstom_topics_100.json. Following its guide, each session gets only the
item's `prompt` (as the table topic and the one user message), runs in `run_order`, and is a new
session. The table then talks on its own until the server's message or time budget ends it.
Outputs per run folder:
  tables/<order>-<id>.json   raw transcript and run settings
  transcripts.md             every session in run order, turn-numbered, with the item's indicators
  run_log.csv                the workbook's "실행 기록" columns; scoring columns are left blank
Re-running skips finished sessions. Create <out>/STOP to stop after the sessions in flight.
"""
import argparse
import csv
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bstom.config import APP_REVISION, Settings  # noqa: E402

NAMES = {"user": "나", "naru": "민트", "sol": "보라", "mio": "핑크"}
LOG_COLUMNS = ["실행 순서", "주제 ID", "주제", "시스템 버전", "세션 ID", "실행 설정", "성공 (0/1)", "실패 (0/1)",
               "공동 발전 (0/1)", "근거 턴 / 에이전트", "근거 발언과 변화", "기능 개선 메모"]


def load_topics(path):
    items = json.loads(Path(path).read_text(encoding="utf-8"))
    return sorted(items, key=lambda t: int(t["run_order"]))


def run_settings(args, settings):
    return (f"model={settings.llm_model}; agents=3(민트·보라·핑크); roles=동등한 친구; drift={args.drift}; "
            f"max_messages={settings.session_max_messages}; max_seconds={int(settings.session_max_seconds)}; "
            f"search=없음; revision={APP_REVISION}")


def play(args, prompt):
    with httpx.Client(base_url=args.base, timeout=60) as c:
        snap = c.post("/api/sessions", json={"topic": prompt[:500], "mode": "compatible", "drift": args.drift,
                                             "replace_active": False}).raise_for_status().json()
        sid = snap["id"]
        c.post(f"/api/sessions/{sid}/message", json={"text": prompt}).raise_for_status()
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            time.sleep(15)
            snap = c.get(f"/api/sessions/{sid}").raise_for_status().json()
            if snap.get("status") == "ended":
                break
        else:
            c.post(f"/api/sessions/{sid}/end", json={}).raise_for_status()
            snap = c.get(f"/api/sessions/{sid}").raise_for_status().json()
        settle = time.monotonic() + 120  # the result call starts when the table ends on its limit
        while snap.get("outcome_pending") and time.monotonic() < settle:
            time.sleep(3)
            snap = c.get(f"/api/sessions/{sid}").raise_for_status().json()
    lines = [{"speaker": m["speaker"], "text": m["text"]} for m in snap["messages"]]
    return sid, snap.get("end_reason") or snap.get("status"), lines, snap.get("outcome")


def one(args, setup, item):
    out = Path(args.out) / "tables" / f"{int(item['run_order']):03d}-{item['id']}.json"
    if out.exists() or (Path(args.out) / "STOP").exists():
        return
    try:
        sid, reason, lines, outcome = play(args, item["prompt"])
    except Exception as exc:
        print(f"[{item['run_order']}] {item['id']} failed: {type(exc).__name__}", flush=True)
        return
    record = {"label": args.label, "item": item, "session_id": sid, "settings": setup, "ended": reason, "lines": lines,
              "outcome": outcome}
    friends = sum(m["speaker"] != "user" for m in lines)
    if friends < args.min_lines:  # e.g. the provider failed all session; keep it aside and retry on the next run
        failed = Path(args.out) / "failed"
        failed.mkdir(exist_ok=True)
        (failed / out.name).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[{item['run_order']}] {item['id']} failed: only {friends} friend lines", flush=True)
        return
    out.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{item['run_order']}] {item['id']} done, {len(lines)} lines", flush=True)


def render(d):
    item = d["item"]
    friends = sum(m["speaker"] != "user" for m in d["lines"])
    talk = "\n\n".join(f"T{i} {'**나**' if m['speaker'] == 'user' else NAMES.get(m['speaker'], m['speaker'])}: {m['text']}"
                       for i, m in enumerate(d["lines"], 1))
    return (f"# {item['run_order']}. {item['id']} {item['title']}\n\n"
            f"`{d['label']} · {item['domain']} · 난이도 {item['difficulty']} · {item['task_type']} · "
            f"{item['target_capability']} · 친구 발언 {friends}개 · 종료 {d.get('ended')}`\n\n"
            f"> 성공 지표: {item['indicators']['success']}\n>\n> 실패 지표: {item['indicators']['failure']}\n\n{talk}\n"
            + (f"\n**결과 화면** (`{d['outcome'].get('source')}`)\n\n{d['outcome'].get('text', '')}\n" if d.get("outcome") else ""))


def write_outputs(folder):
    records = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(Path(folder, "tables").glob("*.json"))]
    (folder / "transcripts.md").write_text("\n\n---\n\n".join(render(d) for d in records), encoding="utf-8")
    with open(folder / "run_log.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(LOG_COLUMNS)
        for d in records:
            item = d["item"]
            w.writerow([item["run_order"], item["id"], item["title"], d["label"], d["session_id"], d["settings"],
                        "", "", "", "", "", ""])


def run(args):
    settings = Settings()
    if not settings.live_available:
        sys.exit("live model is not configured")
    folder = Path(args.out)
    (folder / "tables").mkdir(parents=True, exist_ok=True)
    items = load_topics(args.topics)[args.start:args.start + args.limit]
    if args.reverse:  # a second runner on another server can work from the end so the two rarely overlap
        items.reverse()
    setup = run_settings(args, settings)
    print(f"{len(items)} sessions, {setup}", flush=True)
    with ThreadPoolExecutor(args.parallel) as pool:
        list(pool.map(lambda item: one(args, setup, item), items))
    write_outputs(folder)
    print("finished", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--base", default="http://127.0.0.1:8899")
    r.add_argument("--topics", required=True)
    r.add_argument("--label", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--drift", default="balanced", choices=["deep", "balanced", "wild"])
    r.add_argument("--parallel", type=int, default=4, help="the server allows 4 running tables at once")
    r.add_argument("--timeout", type=int, default=1200, help="seconds before a session is ended by force")
    r.add_argument("--reverse", action="store_true")
    r.add_argument("--min-lines", type=int, default=30, help="fewer friend lines than this counts as a failed session")
    r.add_argument("--start", type=int, default=0)
    r.add_argument("--limit", type=int, default=1000)
    b = sub.add_parser("book")
    b.add_argument("folders", nargs="+")
    a = p.parse_args()
    if a.cmd == "run":
        run(a)
    else:
        for f in a.folders:
            write_outputs(Path(f))
