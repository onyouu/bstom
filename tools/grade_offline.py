"""Blind offline grading with the v21 offline evaluation text (v22 §2.3).

    python tools/grade_offline.py --out eval/v22/grades \
        --run v21=eval/v21-run --run A=eval/v22/A-on \
        --assembly asm=eval/analysis-v20/대화기록_전체.md:eval/v22-assembly/live_results.jsonl \
        --topics eval/v22/compare_topics.json

Every graded item gets a random key; the judge sees no version, label, model or settings. The key→condition
map is written to keys.json, and the judge's answers to grades.jsonl. `summary` aggregates by condition:
    python tools/grade_offline.py summary eval/v22/grades
The judge is a different model from the one that wrote the dialogue (default anthropic/claude-sonnet-5.5).
"""
import argparse
import json
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bstom.config import Settings  # noqa: E402

NAMES = {"user": "사용자", "naru": "민트", "sol": "보라", "mio": "핑크"}

JUDGE_SYSTEM = """너는 독립 평가자다. 버전·모델 이름을 보지 않고 사용자 요청, 동일 시점까지 보이는 대화와 결과, 해당 주제의 원래 성공·실패 지표로 평가해라. 결과 화면이 기록에 없으면 대화에서 찾은 근거를 쓰고, 화면의 존재 여부는 미관측으로 남겨라. 실행하지 않은 검색이나 읽지 않은 후속 턴을 추정하지 마라.

JSON 객체 하나를 출력해라. success와 failure는 원래 데이터셋의 각 지표를 따로 평가한다. 한 세션에서 둘 다 관측될 수 있다. deliverable_complete는 요청한 형식과 범위를 실제로 완성했는지, co_development는 두 명 이상이 서로의 발언을 받아 아이디어의 내용·적용조건·검증 방법 중 하나를 구체적으로 바꿨는지 뜻한다. 칭찬·동의·말투 차이만으로 공동 발전 점수를 주지 마라.

{
  "success": 0, "failure": 0, "deliverable_complete": 0, "co_development": 0,
  "evidence": [{"criterion": "co_development", "turns": [], "speakers": [], "explanation": ""}],
  "constraint_checks": [{"constraint": "", "outcome": "pass|fail|unknown", "scope": "", "evidence": ""}],
  "unsupported_claims": [],
  "remaining_disagreement": "",
  "visible_result": "present|absent|unobserved",
  "naturalness_1_to_5": null, "naturalness_reason": ""
}

네 이진 항목의 값은 충족·관측 1, 확인 가능한 범위에서 미충족 0, 자료 부족이나 적용 불가 null이다. 0은 예시 기본값일 뿐이다. 각 판정의 근거에는 실제 턴 번호·화자·짧은 설명 또는 결과물의 해당 구절을 넣고, null이면 이유를 남겨라. 친구다운 자연스러움은 1점(대부분 문구 반복), 3점(서로 응답하지만 상투적 전환이 잦음), 5점(구체적인 앞말에 각자의 목소리로 반응)을 기준으로 정해라."""

# One measurement the v22 report needs that the v21 text has no key for; asked as an extra key only.
EXTRA = ("추가 키 하나: \"co_development_in_result\" — 결과 화면이 있을 때, 두 명 이상이 바꿔 발전시킨 아이디어가 "
         "결과에 실제로 남았으면 1, 남지 않았으면 0, 결과 화면이 없거나 그런 아이디어가 대화에 없으면 null.")


# Goal-card runs: how scattered the table was, asked as extra keys only (the v21 text stays as is).
FOCUS = ("추가 키 둘: \"off_goal_lines\" — 친구 발언 중 사용자 요청의 목표와 이어지지 않고 딴 데로 샌 줄 수(정수), "
         "\"distinct_ideas\" — 목표에 쓸 수 있는 서로 다른 아이디어·방법의 수(정수, 같은 안의 변형은 하나로).")
FOCUS_ON = False


def load_topics(paths):
    items = {}
    for path in paths:
        for t in json.loads(Path(path).read_text(encoding="utf-8")):
            items[t["id"]] = t
    return items


def from_run(label, folder):
    for f in sorted(Path(folder, "tables").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        yield {"condition": label, "id": d["item"]["id"], "lines": d["lines"], "outcome": d.get("outcome")}


def from_assembly(label, spec):
    from tools.replay_outcome import read_transcripts
    transcripts, results = spec.rsplit(":", 1)
    by_id = {s["id"]: s for s in read_transcripts(transcripts)}
    for line in Path(results).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        s = by_id[r["id"]]
        yield {"condition": label, "id": r["id"], "lines": s["lines"][:r.get("cut", 40)], "outcome": r["outcome"]}


def from_plain(label, path, ids):
    """Transcripts with no result screen (e.g. the v20 dialogue as it was)."""
    from tools.replay_outcome import read_transcripts
    for s in read_transcripts(path):
        if s["id"] in ids:
            yield {"condition": label, "id": s["id"], "lines": s["lines"], "outcome": None}


def material(entry, topic):
    talk = "\n".join(f"T{i} {NAMES.get(m['speaker'], m['speaker'])}: {m['text']}" for i, m in enumerate(entry["lines"], 1))
    shown = (f"[결과 화면]\n{entry['outcome'].get('text', '')}" if entry.get("outcome") and entry["outcome"].get("text")
             else "[결과 화면]\n(기록에 결과 화면이 없다)")
    return (f"[사용자 요청]\n{topic['prompt']}\n\n[원래 성공 지표]\n{topic['indicators']['success']}\n\n"
            f"[원래 실패 지표]\n{topic['indicators']['failure']}\n\n[대화]\n{talk}\n\n{shown}\n\n{EXTRA}"
            + (f"\n{FOCUS}" if FOCUS_ON else ""))


def ask(client, model, key, text):
    body = {"model": model, "messages": [{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": text}],
            "response_format": {"type": "json_object"}, "max_tokens": 3000, "temperature": 0}
    for attempt in range(4):
        try:
            r = client.post("https://openrouter.ai/api/v1/chat/completions", json=body,
                            headers={"Authorization": f"Bearer {key}"})
            r.raise_for_status()
            data = r.json()
            raw = data["choices"][0]["message"]["content"]
            match = re.search(r"\{.*\}", raw, re.S)
            return json.loads(match.group(0)), data.get("usage", {})
        except Exception as exc:  # retry transient errors; record the last one
            error = f"{type(exc).__name__}"
            time.sleep(5 * (attempt + 1))
    return {"error": error}, {}


def grade(args):
    settings = Settings()
    key = settings.openrouter_api_key
    if not key:
        sys.exit("OPENROUTER_API_KEY is not configured")
    topics = load_topics(args.topics)
    entries = []
    for spec in args.run:
        label, folder = spec.split("=", 1)
        entries += list(from_run(label, folder))
    for spec in args.assembly:
        label, rest = spec.split("=", 1)
        entries += list(from_assembly(label, rest))
    for spec in args.plain:
        label, path = spec.split("=", 1)
        entries += list(from_plain(label, path, set(topics)))
    if args.limit:
        entries = entries[:args.limit]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    keys_path, grades_path = out / "keys.json", out / "grades.jsonl"
    keys = json.loads(keys_path.read_text(encoding="utf-8")) if keys_path.exists() else {}
    done = {json.loads(l)["key"] for l in grades_path.read_text(encoding="utf-8").splitlines()} if grades_path.exists() else set()
    known = {(v["condition"], v["id"]): k for k, v in keys.items()}
    rng = random.Random()
    todo = []
    for e in entries:
        k = known.get((e["condition"], e["id"])) or f"S{rng.getrandbits(40):010x}"
        keys[k] = {"condition": e["condition"], "id": e["id"]}
        if k not in done:
            todo.append((k, e))
    keys_path.write_text(json.dumps(keys, ensure_ascii=False, indent=1), encoding="utf-8")
    rng.shuffle(todo)  # the judge sees conditions interleaved, never in blocks
    print(f"{len(todo)} to grade with {args.model}", flush=True)
    with httpx.Client(timeout=180) as client, open(grades_path, "a", encoding="utf-8") as fh:
        def work(pair):
            k, e = pair
            result, usage = ask(client, args.model, key, material(e, topics[e["id"]]))
            return k, result, usage
        with ThreadPoolExecutor(args.parallel) as pool:
            for k, result, usage in pool.map(work, todo):
                fh.write(json.dumps({"key": k, "grade": result, "usage": usage}, ensure_ascii=False) + "\n")
                fh.flush()
                print(k, "error" if "error" in result else "ok", flush=True)


def ratio(values):
    known = [v for v in values if v in (0, 1)]
    return f"{sum(known)}/{len(known)}"


def summary(folder):
    folder = Path(folder)
    keys = json.loads((folder / "keys.json").read_text(encoding="utf-8"))
    rows = {}
    for line in (folder / "grades.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if "error" in r["grade"]:
            continue
        meta = keys[r["key"]]
        rows.setdefault(meta["condition"], {})[meta["id"]] = r["grade"]
    table = {}
    for cond, by_id in sorted(rows.items()):
        g = list(by_id.values())
        checks = [c for x in g for c in x.get("constraint_checks") or [] if isinstance(c, dict)]
        nat = [x.get("naturalness_1_to_5") for x in g if isinstance(x.get("naturalness_1_to_5"), (int, float))]
        table[cond] = {
            "n": len(g),
            **{k: ratio([x.get(k) for x in g]) for k in ("success", "failure", "deliverable_complete", "co_development",
                                                        "co_development_in_result")},
            "constraint_fail": f"{sum(c.get('outcome') == 'fail' for c in checks)}/{len(checks)}",
            "sessions_with_constraint_fail": sum(any(c.get("outcome") == "fail" for c in x.get("constraint_checks") or []
                                                     if isinstance(c, dict)) for x in g),
            "unsupported_claims": sum(len(x.get("unsupported_claims") or []) for x in g),
            "sessions_with_unsupported": sum(bool(x.get("unsupported_claims")) for x in g),
            "visible_result": {v: sum(x.get("visible_result") == v for x in g) for v in ("present", "absent", "unobserved")},
            "naturalness_mean": round(sum(nat) / len(nat), 2) if nat else None,
            **{key: round(sum(v) / len(v), 2) for key in ("off_goal_lines", "distinct_ideas")
               if (v := [x[key] for x in g if isinstance(x.get(key), (int, float))])},
            "ids": sorted(by_id),
        }
    (folder / "summary.json").write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")
    for cond, t in table.items():
        print(cond, {k: v for k, v in t.items() if k != "ids"})
    return table


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "summary":
        summary(sys.argv[2])
        sys.exit()
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--run", action="append", default=[], help="label=evalloop folder")
    p.add_argument("--assembly", action="append", default=[], help="label=transcripts.md:live_results.jsonl")
    p.add_argument("--plain", action="append", default=[], help="label=transcripts.md (no result screen)")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--focus", action="store_true", help="also ask off_goal_lines and distinct_ideas")
    p.add_argument("--topics", action="append", required=True)
    p.add_argument("--model", default="anthropic/claude-sonnet-5.5")
    p.add_argument("--parallel", type=int, default=4)
    a = p.parse_args()
    FOCUS_ON = a.focus
    grade(a)
