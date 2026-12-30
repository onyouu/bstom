"""Daily usage report for the operator: counts and money only, never what visitors wrote.

    python3 tools/usage_report.py [--data DIR] [--day YYYY-MM-DD] [--env FILE] [--save DIR]

Reads the server's data directory (table event logs, visitors, credits, feedback), asks OpenRouter for the key's
spend (the key is read from the env file and never printed), and adds server health. Prints a subject line, a blank
line and a plain-text body in Korean. The day is a Korea-time calendar day, yesterday by default. Standard library
only, so it also runs outside the app's virtualenv.
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
# Alert thresholds; override with REPORT_DAY_COST_ALERT / REPORT_REMAINING_ALERT in the env file or environment.
DAY_COST_ALERT = 1.0
REMAINING_ALERT = 3.0


def day_bounds(day):
    start = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=KST)
    return start.timestamp(), (start + timedelta(days=1)).timestamp()


def read_env(path):
    values = {}
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    return values


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def developer_ids(data):
    visitors = load_json(os.path.join(data, "meta", "visitors.json"), {})
    return {key for key, value in visitors.items() if isinstance(value, dict) and value.get("developer")}


def table_stats(data, start, end, developers=frozenset()):
    """Cost, calls, friend lines and tables inside [start, end), from every table's event log (trash included).

    Visitor tables and visitors leave out the developer's own browsers; cost and lines count everything."""
    out = {"cost": 0.0, "calls": 0, "lines": 0, "tables": 0, "visitor_tables": 0, "visitors": set(), "by_call": {},
           "agent_tables": 0, "agent_cost": 0.0}
    logs = glob.glob(os.path.join(data, "*.jsonl")) + glob.glob(os.path.join(data, "trash", "*.jsonl"))
    for log in logs:
        if os.path.basename(log) == "feedback.jsonl" or os.path.getmtime(log) < start:
            continue  # untouched since before the day: nothing of it falls inside
        record = load_json(log[:-1], {})  # the .json record next to the .jsonl log
        who = record.get("visitor") if record.get("source") == "share" else None
        if who in developers:
            who = None
        agent = record.get("source") == "agent"  # opened by somebody's AI assistant: never a visitor
        try:
            handle = open(log, encoding="utf-8")
        except OSError:
            continue
        with handle:
            for line in handle:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                at = event.get("timestamp") or 0
                if not start <= at < end:
                    continue
                kind = event.get("type")
                if kind == "usage":
                    info = event.get("data") or {}
                    cost = float(info.get("cost") or 0)
                    out["cost"] += cost
                    out["agent_cost"] += cost if agent else 0
                    out["calls"] += 1
                    call = str(info.get("call") or "other")
                    out["by_call"][call] = out["by_call"].get(call, 0.0) + cost
                elif kind == "agent_finished":
                    out["lines"] += 1
                elif kind == "session_started":
                    out["tables"] += 1
                    out["agent_tables"] += agent
                    if who:
                        out["visitor_tables"] += 1
                if who and kind in ("session_started", "user_spoke"):
                    out["visitors"].add(who)
    return out


def visitor_stats(data, start, end, active):
    visitors = load_json(os.path.join(data, "meta", "visitors.json"), {})
    developers = {key for key, value in visitors.items() if isinstance(value, dict) and value.get("developer")}
    real = {key: value for key, value in visitors.items()
            if isinstance(value, dict) and value.get("real") and key not in developers}
    new = sum(1 for value in real.values() if start <= value.get("first_seen", 0) < end)
    seen = sum(1 for value in real.values() if value.get("last_seen", 0) >= start)
    talkers = active - developers
    returning = sum(1 for key in talkers if real.get(key, {}).get("first_seen", end) < start)
    return {"total": len(real), "new": new, "seen_since": seen, "talkers": len(talkers), "returning": returning,
            "developers": developers}


def credit_stats(data, day, developers):
    book = load_json(os.path.join(data, "meta", "credits.json"), {})
    grant = int((book.get("config") or {}).get("grant") or 100)
    wallets = {key: value for key, value in (book.get("wallets") or {}).items()
               if isinstance(value, dict) and key not in developers}
    # A wallet resets lazily on its next use, so yesterday's wallets still hold yesterday's period in the morning.
    of_day = [value for value in wallets.values() if value.get("period") in (day, day[:7])]
    return {"grant": grant, "wallets": len(of_day), "used": sum(int(value.get("used") or 0) for value in of_day),
            "ran_out": sum(1 for value in of_day if int(value.get("used") or 0) >= grant and not value.get("bonus"))}


def feedback_count(data, start, end):
    count = 0
    try:
        with open(os.path.join(data, "feedback.jsonl"), encoding="utf-8") as handle:
            for line in handle:
                try:
                    note = json.loads(line)
                except ValueError:
                    continue
                at = note.get("time") or note.get("at") or note.get("timestamp") or 0
                count += isinstance(at, (int, float)) and start <= at < end
    except OSError:
        pass
    return count


def agent_reviews(data, start, end):
    """How the owners of AI assistants answered, as counts only."""
    seen = {"useful": 0, "partly": 0, "not_useful": 0, None: 0}
    try:
        lines = Path(data, "agent_reviews.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return seen
    for line in lines:
        try:
            row = json.loads(line)
            if start <= row["at"] < end and row.get("owner") in seen:
                seen[row.get("owner")] += 1
        except (ValueError, KeyError, TypeError):
            continue
    return seen


def openrouter(key):
    if not key:
        return None
    request = urllib.request.Request("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            info = json.load(response).get("data") or {}
    except (OSError, ValueError):
        return None
    return {"used": info.get("usage"), "limit": info.get("limit"), "remaining": info.get("limit_remaining"),
            "month": info.get("usage_monthly"), "week": info.get("usage_weekly")}


def run(*command):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def health(data):
    disk = shutil.disk_usage(data)
    errors = run("bash", "-c", "journalctl -u bstom --since '-24 hours' --no-pager 2>/dev/null"
                               " | grep -ciE 'traceback|exception| error' || true")
    backups = sorted(glob.glob(os.path.expanduser("~/backups/data-*.tar.gz")))
    return {"service": run("systemctl", "is-active", "bstom") or "unknown",
            "disk": round(100 * disk.used / disk.total), "errors": int(errors or 0),
            "backup": os.path.basename(backups[-1]) if backups else "없음"}


def money(value):
    return "?" if value is None else f"${value:,.2f}" if value >= 0.995 else f"${value:.3f}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=os.path.join(os.path.dirname(__file__), "..", "data"))
    parser.add_argument("--day", default=(datetime.now(KST) - timedelta(days=1)).strftime("%Y-%m-%d"))
    parser.add_argument("--env", default=os.path.join(os.path.dirname(__file__), "..", ".env.local"))
    parser.add_argument("--save", default="")
    args = parser.parse_args()
    data = os.path.abspath(args.data)
    env = {**read_env(args.env), **os.environ}

    start, end = day_bounds(args.day)
    developers = developer_ids(data)
    today = table_stats(data, start, end, developers)
    before = table_stats(data, start - 86400, start, developers)
    people = visitor_stats(data, start, end, today["visitors"])
    credits = credit_stats(data, args.day, people["developers"])
    notes = feedback_count(data, start, end)
    reviews = agent_reviews(data, start, end)
    key = openrouter(env.get("OPENROUTER_API_KEY", ""))
    state = health(data)

    alerts = []
    if today["cost"] >= float(env.get("REPORT_DAY_COST_ALERT") or DAY_COST_ALERT):
        alerts.append(f"어제 AI 비용 {money(today['cost'])} (기준 {money(float(env.get('REPORT_DAY_COST_ALERT') or DAY_COST_ALERT))} 이상)")
    if key and key["remaining"] is not None and key["remaining"] < float(env.get("REPORT_REMAINING_ALERT") or REMAINING_ALERT):
        alerts.append(f"OpenRouter 남은 한도 {money(key['remaining'])}")
    if key is None:
        alerts.append("OpenRouter 사용량을 못 읽음")
    if state["service"] != "active":
        alerts.append(f"서버 상태 {state['service']}")
    if state["errors"]:
        alerts.append(f"최근 24시간 서버 오류 로그 {state['errors']}줄")
    if state["disk"] >= 85:
        alerts.append(f"디스크 {state['disk']}% 사용")

    def change(now, then):
        return "" if not then else f" (전날 {then:,})" if isinstance(then, int) else f" (전날 {money(then)})"

    weekday = "월화수목금토일"[datetime.strptime(args.day, "%Y-%m-%d").weekday()]
    subject = (f"[BSTOM] {args.day[5:].replace('-', '/')}({weekday}) "
               f"{'⚠ ' if alerts else ''}AI {money(today['cost'])} · 방문자 {people['talkers']}명 · 테이블 {today['tables']}개")
    per_line = today["cost"] / today["lines"] if today["lines"] else 0
    split = ", ".join(f"{name} {money(cost)}" for name, cost in sorted(today["by_call"].items(), key=lambda kv: -kv[1]))
    body = [f"BSTOM 하루 사용 보고 — {args.day}({weekday}), 한국 시간 0시~24시", ""]
    if alerts:
        body += ["⚠ 확인할 것"] + [f"- {alert}" for alert in alerts] + [""]
    body += [
        "■ 비용 (서버 기록 기준)",
        f"- AI 비용: {money(today['cost'])}{change(today['cost'], before['cost'])}",
        f"- 호출 {today['calls']:,}회 / 친구 발언 {today['lines']:,}줄 / 한 마디당 {money(per_line) if per_line else '-'}",
        f"- 항목별: {split or '없음'}",
        "",
        "■ 사람",
        f"- 대화한 방문자: {people['talkers']}명 (처음 온 사람 {people['talkers'] - people['returning']}, 다시 온 사람 {people['returning']})",
        f"- 새로 기억된 브라우저: {people['new']}개 / 지금까지 전체 {people['total']}개",
        f"- 테이블: {today['tables']}개{change(today['tables'], before['tables'])}, 그중 방문자 {today['visitor_tables']}개",
        f"- AI 손님(다른 사람의 AI 비서): 테이블 {today['agent_tables']}개, {money(today['agent_cost'])}, 후기 {sum(reviews.values())}개"
        f" (도움 됨 {reviews['useful']}, 조금 {reviews['partly']}, 안 됨 {reviews['not_useful']})",
        f"- 크레딧: {credits['wallets']}명이 {credits['used']:,} 사용, 하루치({credits['grant']})를 다 쓴 사람 {credits['ran_out']}명",
        f"- 새 의견(피드백): {notes}건",
        "",
        "■ OpenRouter 키 (OpenRouter 집계)",
    ]
    if key:
        body += [f"- 누적 사용 {money(key['used'])} / 이번 달 {money(key['month'])} / 이번 주 {money(key['week'])}",
                 f"- 한도 {money(key['limit']) if key['limit'] is not None else '없음'}, 남은 금액 "
                 f"{money(key['remaining']) if key['remaining'] is not None else '한도 없음'}"]
    else:
        body += ["- 읽지 못함"]
    body += ["", "■ 서버",
             f"- 상태 {state['service']}, 디스크 {state['disk']}%, 최근 24시간 오류 로그 {state['errors']}줄",
             f"- 최근 기록 백업: {state['backup']}",
             "", "방문자가 쓴 내용은 이 보고에 넣지 않습니다. 숫자만 모았습니다.",
             "개발자 모드: https://161-33-13-97.sslip.io/#dev"]
    text = subject + "\n\n" + "\n".join(body) + "\n"
    if args.save:
        Path(args.save).mkdir(parents=True, exist_ok=True)
        Path(args.save, f"{args.day}.txt").write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
