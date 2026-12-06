"""Blind count of how scattered a table was: off-goal friend lines and distinct usable ideas (goal card runs).

    python tools/grade_focus.py --out eval/v22/focus --run goal-off=eval/v22/goal-off --run goal-on=eval/v22/goal-on
"""
import argparse
import json
import random
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bstom.config import Settings  # noqa: E402
from tools.grade_offline import NAMES, ask  # noqa: E402
import tools.grade_offline as base  # noqa: E402

SYSTEM = """너는 독립 평가자다. 버전 이름은 모른다. 사용자 요청과 친구 세 명의 대화를 읽고 아래 JSON 하나만 출력해라.
{"off_goal_turns": [턴 번호], "distinct_ideas": 정수, "idea_switches": 정수, "focus_1_to_5": 정수, "reason": "한 줄"}
off_goal_turns: 사용자 요청의 목표와 이어지지 않고 딴 데로 샌 친구 발언의 턴 번호. 엉뚱해도 목표와 연결을 밝히면 포함하지 않는다.
distinct_ideas: 목표에 쓸 수 있는 서로 다른 아이디어·방법의 수. 같은 안의 변형·보완은 하나로 센다.
idea_switches: 바로 앞 발언과 상관없는 새 안으로 화제가 바뀐 횟수.
focus_1_to_5: 1=정신없이 이 안 저 안으로 튄다, 3=대체로 따라가지만 자주 튄다, 5=목표 안에서 앞말을 받아 차근차근 발전한다."""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--run", action="append", required=True)
    p.add_argument("--model", default="anthropic/claude-sonnet-5.5")
    a = p.parse_args()
    key = Settings().openrouter_api_key
    items = []
    for spec in a.run:
        label, folder = spec.split("=", 1)
        for f in sorted(Path(folder, "tables").glob("*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            talk = "\n".join(f"T{i} {NAMES.get(m['speaker'], m['speaker'])}: {m['text']}" for i, m in enumerate(d["lines"], 1))
            items.append((label, d["item"]["id"], f"[사용자 요청]\n{d['item']['prompt']}\n\n[대화]\n{talk}"))
    random.shuffle(items)
    base.JUDGE_SYSTEM = SYSTEM
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=180) as client, ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda it: (it[0], it[1], ask(client, a.model, key, it[2])[0]), items))
    (out / "focus.jsonl").write_text("\n".join(json.dumps({"condition": c, "id": i, "grade": g}, ensure_ascii=False)
                                               for c, i, g in rows), encoding="utf-8")
    for label in sorted({r[0] for r in rows}):
        g = [r[2] for r in rows if r[0] == label and "error" not in r[2]]
        mean = lambda k: round(statistics.mean(x[k] for x in g if isinstance(x.get(k), (int, float))), 2)
        print(label, {"n": len(g), "off_goal_lines": round(statistics.mean(len(x.get("off_goal_turns") or []) for x in g), 2),
                      "distinct_ideas": mean("distinct_ideas"), "idea_switches": mean("idea_switches"),
                      "focus_1_to_5": mean("focus_1_to_5")})


if __name__ == "__main__":
    main()
