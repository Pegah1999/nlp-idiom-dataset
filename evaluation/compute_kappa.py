#!/usr/bin/env python3
"""Compute Cohen's kappa for the two raters in quality_review_v14.csv.

Ratings must be: exact, partial, poor. Blank rating cells are skipped.
Run:
    .venv/bin/python evaluation/compute_kappa.py
"""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "evaluation" / "quality_review_v14.csv"
VALID = {"exact", "partial", "poor"}


def main() -> None:
    pairs = []
    with CSV.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            a = (row.get("shivangi_rating") or "").strip().lower()
            b = (row.get("pegah_rating") or "").strip().lower()
            if not a and not b:
                continue
            if a not in VALID or b not in VALID:
                raise SystemExit(f"Row {row.get('excel_row')}: ratings must be exact/partial/poor, got {a!r}, {b!r}")
            pairs.append((a, b))
    if not pairs:
        print("No ratings yet. Fill shivangi_rating and pegah_rating first.")
        return
    n = len(pairs)
    observed = sum(a == b for a, b in pairs) / n
    ca = Counter(a for a, _ in pairs)
    cb = Counter(b for _, b in pairs)
    expected = sum((ca[k] / n) * (cb[k] / n) for k in VALID)
    kappa = (observed - expected) / (1 - expected) if expected < 1 else 1.0
    print(f"n={n} agreement={observed:.3f} expected={expected:.3f} kappa={kappa:.3f}")
    for k in sorted(VALID):
        print(f"  {k}: A={ca[k]} B={cb[k]}")


if __name__ == "__main__":
    main()
