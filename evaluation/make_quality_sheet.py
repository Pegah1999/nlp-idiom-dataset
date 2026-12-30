#!/usr/bin/env python3
"""Make the 100-trio rating sheet for the inter-annotator agreement check.

Two raters (Shivangi and Pegah) rate each trio as:
  exact   = same meaning and same tone
  partial = related meaning, but weaker or narrower
  poor    = different meaning or wrong idiom

Fill both rating columns in evaluation/quality_review_v14.csv, then run:
    .venv/bin/python evaluation/compute_kappa.py
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
XLSX = ROOT / "Dataset_v14.xlsx"
OUT = ROOT / "evaluation" / "quality_review_v14.csv"


def main() -> None:
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    ws = wb["Sheet1"]
    rows = []
    for excel_row, values in enumerate(ws.iter_rows(min_row=2, max_col=10, values_only=True), start=2):
        vals = ["" if v is None else str(v).strip() for v in values]
        if not any(vals[:3]):
            continue
        rows.append(
            {
                "excel_row": excel_row,
                "concept_id": vals[5],
                "hindi": vals[0],
                "english": vals[1],
                "persian": vals[2],
                "literal_en": vals[3],
                "english_meaning": vals[8],
            }
        )
    rng = random.Random(14)
    sample = rng.sample(rows, 100)
    sample.sort(key=lambda r: r["excel_row"])
    with OUT.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["excel_row", "concept_id", "hindi", "english", "persian", "literal_en", "english_meaning",
                        "shivangi_rating", "pegah_rating", "notes"],
        )
        writer.writeheader()
        for r in sample:
            r.update({"shivangi_rating": "", "pegah_rating": "", "notes": ""})
            writer.writerow(r)
    print("saved", OUT, "rows", len(sample))


if __name__ == "__main__":
    main()
