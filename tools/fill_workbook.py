"""Copy an analysis workbook and fill its "실행 기록" sheet from an evalloop run folder.

    python tools/fill_workbook.py <analysis.xlsx> <run folder> <output.xlsx>

Fills 시스템 버전 / 세션 ID / 실행 설정 for every session that finished, matching rows by 주제 ID,
and adds a "대화 기록" sheet (one row per turn) so 근거 턴 can be looked up. Scoring columns stay blank.
The source workbook is never modified. Needs openpyxl.
"""
import json
import sys
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font

NAMES = {"user": "나", "naru": "민트", "sol": "보라", "mio": "핑크"}


def main(src, folder, dst):
    records = {}
    for f in sorted(Path(folder, "tables").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        records[d["item"]["id"]] = d
    wb = load_workbook(src)
    log = wb["실행 기록"]
    header = {cell.value: cell.column for cell in log[5] if cell.value}
    filled = 0
    for row in range(6, log.max_row + 1):
        d = records.get(log.cell(row, header["주제 ID"]).value)
        if not d:
            continue
        log.cell(row, header["시스템 버전"], d["label"])
        log.cell(row, header["세션 ID"], d["session_id"])
        log.cell(row, header["실행 설정"], d["settings"])
        filled += 1
    if "대화 기록" in wb.sheetnames:
        del wb["대화 기록"]
    talk = wb.create_sheet("대화 기록")
    talk.append(["실행 순서", "주제 ID", "주제", "턴", "발언자", "에이전트 ID", "발언"])
    for cell in talk[1]:
        cell.font = Font(bold=True)
    for d in sorted(records.values(), key=lambda r: int(r["item"]["run_order"])):
        item = d["item"]
        for i, m in enumerate(d["lines"], 1):
            talk.append([int(item["run_order"]), item["id"], item["title"], f"T{i}",
                         NAMES.get(m["speaker"], m["speaker"]), m["speaker"], m["text"]])
    for col, width in zip("ABCDEFG", (9, 10, 24, 6, 8, 10, 100)):
        talk.column_dimensions[col].width = width
    for row in talk.iter_rows(min_row=2, min_col=7, max_col=7):
        row[0].alignment = Alignment(wrap_text=True, vertical="top")
    talk.freeze_panes = "A2"
    wb.save(dst)
    print(f"filled {filled} of {len(records)} sessions -> {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
