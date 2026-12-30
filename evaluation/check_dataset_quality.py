#!/usr/bin/env python3
"""Check Dataset_v14.xlsx for duplicates, blank cells and open review issues.

Run from the project folder:
    .venv/bin/python evaluation/check_dataset_quality.py
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
XLSX = ROOT / "Dataset_v14.xlsx"
OUT = ROOT / "evaluation" / "dataset_quality_report.md"


def norm(s: str) -> str:
    return " ".join(re.sub(r"[\W_]+", " ", str(s or "").lower().translate(
        str.maketrans({"ي": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "آ": "ا", "ؤ": "و", "ئ": "ی", "ى": "ی", "ۀ": "ه"})
    )).split())


def main() -> None:
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    ws = wb["Sheet1"]
    header = [str(c) for c in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))]
    data = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        vals = ["" if v is None else str(v).strip() for v in r[:10]]
        if any(vals):
            data.append(dict(zip(header, vals)))

    lines = ["# Dataset quality check — Dataset_v14.xlsx", ""]
    lines.append(f"- Sheet1 data rows: **{len(data)}**")
    blank = sum(1 for row in data for c in header if not row[c])
    lines.append(f"- Blank cells in the 10 main columns: **{blank}**")
    lines.append(f"- Sheets: {', '.join(wb.sheetnames)}")

    lines += ["", "## Exact duplicate values in one column", ""]
    for col in header:
        if col in ("Sentiment", "context_of_use"):
            continue
        counts = Counter(row[col] for row in data if row[col])
        dups = {k: v for k, v in counts.items() if v > 1}
        if dups:
            lines.append(f"- **{col}**: {len(dups)} repeated value(s)")
            for k, v in list(dups.items())[:20]:
                rows = [i + 2 for i, row in enumerate(data) if row[col] == k]
                lines.append(f"  - rows {rows}: {k}")

    # Near-duplicate rows by normalized English idiom.
    by_eng = defaultdict(list)
    for i, row in enumerate(data):
        by_eng[norm(row["English"])].append(i + 2)
    near = {k: v for k, v in by_eng.items() if len(set(v)) > 1 and k}
    lines += ["", "## Duplicate normalized English idioms", ""]
    if near:
        for k, v in near.items():
            lines.append(f"- rows {v}")
    else:
        lines.append("- None")

    # Sheets included by the dataset authors.
    for extra in ("Possible_duplicates", "Review"):
        if extra in wb.sheetnames:
            rows = list(wb[extra].iter_rows(min_row=2, values_only=True))
            lines += ["", f"## Sheet `{extra}`: {len(rows)} row(s)", ""]
            if extra == "Possible_duplicates":
                lines.append("Possible duplicate pairs listed by the authors (row A / row B):")
                for r in rows:
                    lines.append(f"- rows {r[0]} and {r[1]}: {r[2]}  ||  {r[3]}")
            else:
                lines.append("Open review notes listed by the authors (row, language, issue, suggested fix):")
                for r in rows:
                    lines.append(f"- row {r[0]} ({r[2]}, {r[1]}): {r[4]} -> suggested: {r[5]}")

    # Check whether the suggested Review fixes were applied in Sheet1.
    review_fixed = review_open = 0
    if "Review" in wb.sheetnames:
        for r in wb["Review"].iter_rows(min_row=2, values_only=True):
            if not r or r[0] is None:
                continue
            row_no, col_name, current, suggested = r[0], str(r[2] or ""), str(r[3] or ""), str(r[5] or "")
            if not isinstance(row_no, int) or not (2 <= row_no <= len(data) + 1):
                continue
            cell = data[row_no - 2].get(col_name, "")
            if suggested and cell and norm(cell) == norm(suggested):
                review_fixed += 1
            else:
                review_open += 1
    lines += ["", "## Review fixes status", ""]
    lines.append(f"- Review notes whose suggested text matches Sheet1: **{review_fixed}**")
    lines.append(f"- Review notes still open (suggested text not in Sheet1): **{review_open}**")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("saved", OUT)
    print("rows", len(data), "blank", blank, "review fixed", review_fixed, "open", review_open)


if __name__ == "__main__":
    main()
