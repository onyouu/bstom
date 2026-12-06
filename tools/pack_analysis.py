"""Gather finished evalloop sessions into one folder for analysis.

    python tools/pack_analysis.py <out folder> <run folder> [<run folder> ...]

Only complete sessions (at least --min-lines friend lines) are taken. Writes:
  분석용.xlsx      요약 / 실행 기록 (scoring columns blank) / 세션 통계 / 대화 기록 (one row per turn)
  대화기록_전체.md  every session in run order
  세션통계.csv      the 세션 통계 sheet as CSV
Needs openpyxl.
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

NAMES = {"user": "나", "naru": "민트", "sol": "보라", "mio": "핑크"}
FRIENDS = ("naru", "sol", "mio")


def load(folders, min_lines):
    records, skipped = [], 0
    for folder in folders:
        for f in sorted(Path(folder, "tables").glob("*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            if sum(m["speaker"] != "user" for m in d["lines"]) < min_lines:
                skipped += 1
                continue
            records.append(d)
    return sorted(records, key=lambda d: int(d["item"]["run_order"])), skipped


def stats(d):
    friends = [m for m in d["lines"] if m["speaker"] != "user"]
    count = Counter(m["speaker"] for m in friends)
    streak = best = 0
    prev = None
    for m in friends:
        streak = streak + 1 if m["speaker"] == prev else 1
        best, prev = max(best, streak), m["speaker"]
    chars = [len(m["text"]) for m in friends]
    return {"friend_lines": len(friends), "avg_chars": round(sum(chars) / len(chars), 1), "max_chars": max(chars),
            **{f"{NAMES[a]} 비율": round(count[a] / len(friends), 2) for a in FRIENDS},
            "같은 친구 연속 최대": best, "질문으로 끝난 발언": sum(m["text"].rstrip().endswith("?") for m in friends)}


def header(ws, row, widths=None):
    ws.append(row)
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4B5563")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = ws.cell(ws.max_row + 1, 1).coordinate
    for i, w in enumerate(widths or [], 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w


def main(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    records, skipped = load(a.folders, a.min_lines)
    rows = [(d, stats(d)) for d in records]

    wb = Workbook()
    summary = wb.active
    summary.title = "요약"
    summary.append([f"BSTOM 분석용 묶음 — 완료 세션 {len(records)}개 (제외 {skipped}개: 친구 발언 {a.min_lines}개 미만)"])
    summary["A1"].font = Font(bold=True, size=13)
    summary.append([f"설정: {records[0]['settings']}" if records else ""])
    summary.append([])
    for key, title in (("domain", "분야"), ("difficulty", "난이도"), ("task_type", "과제 유형"),
                       ("target_capability", "주 검증 능력")):
        header(summary, [title, "세션 수", "평균 친구 발언 길이(자)"])
        groups = {}
        for d, s in rows:
            groups.setdefault(str(d["item"][key]), []).append(s)
        for name in sorted(groups):
            g = groups[name]
            summary.append([name, len(g), round(sum(s["avg_chars"] for s in g) / len(g), 1)])
        summary.append([])
    summary.freeze_panes = None
    summary.column_dimensions["A"].width = 22
    summary.column_dimensions["B"].width = 10
    summary.column_dimensions["C"].width = 22

    log = wb.create_sheet("실행 기록")
    header(log, ["실행 순서", "주제 ID", "주제", "분야", "난이도", "과제 유형", "주 검증 능력", "성공 지표", "실패 지표",
                 "시스템 버전", "세션 ID", "성공 (0/1)", "실패 (0/1)", "공동 발전 (0/1)", "근거 턴 / 에이전트",
                 "근거 발언과 변화", "기능 개선 메모"],
           [8, 9, 24, 11, 6, 12, 14, 40, 40, 8, 12, 8, 8, 9, 14, 30, 30])
    for d, _ in rows:
        it = d["item"]
        log.append([int(it["run_order"]), it["id"], it["title"], it["domain"], int(it["difficulty"]), it["task_type"],
                    it["target_capability"], it["indicators"]["success"], it["indicators"]["failure"], d["label"],
                    d["session_id"], None, None, None, None, None, None])
    for row in log.iter_rows(min_row=2, min_col=8, max_col=9):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    st = wb.create_sheet("세션 통계")
    keys = list(rows[0][1]) if rows else []
    header(st, ["실행 순서", "주제 ID", "주제", "분야", "난이도", *keys], [8, 9, 24, 11, 6] + [11] * len(keys))
    for d, s in rows:
        it = d["item"]
        st.append([int(it["run_order"]), it["id"], it["title"], it["domain"], int(it["difficulty"]), *s.values()])

    talk = wb.create_sheet("대화 기록")
    header(talk, ["실행 순서", "주제 ID", "주제", "턴", "발언자", "발언"], [8, 9, 24, 6, 7, 110])
    for d, _ in rows:
        it = d["item"]
        for i, m in enumerate(d["lines"], 1):
            talk.append([int(it["run_order"]), it["id"], it["title"], f"T{i}", NAMES.get(m["speaker"], m["speaker"]),
                         m["text"]])
    for row in talk.iter_rows(min_row=2, min_col=6, max_col=6):
        row[0].alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(out / "분석용.xlsx")

    with open(out / "세션통계.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["실행 순서", "주제 ID", "주제", "분야", "난이도", *keys])
        for d, s in rows:
            it = d["item"]
            w.writerow([it["run_order"], it["id"], it["title"], it["domain"], it["difficulty"], *s.values()])

    parts = []
    for d, s in rows:
        it = d["item"]
        talk_md = "\n\n".join(f"T{i} {'**나**' if m['speaker'] == 'user' else NAMES.get(m['speaker'], m['speaker'])}: "
                              f"{m['text']}" for i, m in enumerate(d["lines"], 1))
        parts.append(f"# {it['run_order']}. {it['id']} {it['title']}\n\n`{it['domain']} · 난이도 {it['difficulty']} · "
                     f"{it['task_type']} · {it['target_capability']} · 친구 발언 {s['friend_lines']}개`\n\n"
                     f"> 성공 지표: {it['indicators']['success']}\n>\n> 실패 지표: {it['indicators']['failure']}\n\n{talk_md}\n")
    (out / "대화기록_전체.md").write_text("\n\n---\n\n".join(parts), encoding="utf-8")
    print(f"packed {len(records)} sessions, skipped {skipped} -> {out}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("folders", nargs="+")
    p.add_argument("--min-lines", type=int, default=30)
    main(p.parse_args())
