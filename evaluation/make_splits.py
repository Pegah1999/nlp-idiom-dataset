#!/usr/bin/env python3
"""Make the fixed evaluation split for Dataset_v14.xlsx.

The fine-tuned models were trained on 511 concepts (seed 42, 80/20 split by
concept_id). The remaining 128 concepts were never used for training. We split
those 128 into:
  - 28 validation concepts: used only to tune the cosine threshold per model
  - 100 test concepts: used for the final results table

Run from the project folder:
    .venv/bin/python evaluation/make_splits.py
"""

from __future__ import annotations

import json
import random
import re
from collections import defaultdict
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
XLSX = ROOT / "Dataset_v14.xlsx"
OUT = ROOT / "evaluation" / "test_set_v14.json"
LANGS = ("hindi", "english", "persian")


def load_concepts(path: Path) -> dict[str, dict[str, list[str]]]:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Sheet1"] if "Sheet1" in wb.sheetnames else wb.active
    concepts: dict[str, dict[str, list[str]]] = defaultdict(lambda: {lang: [] for lang in LANGS})
    for values in ws.iter_rows(min_row=2, min_col=1, max_col=6, values_only=True):
        vals = ["" if v is None else str(v).strip() for v in values]
        if len(vals) < 6 or not any(vals[:3]):
            continue
        cid = vals[5]
        if not cid:
            continue
        for col, lang in ((0, "hindi"), (1, "english"), (2, "persian")):
            for part in re.split(r"[|/]", vals[col]):
                part = part.strip()
                if part and part not in concepts[cid][lang]:
                    concepts[cid][lang].append(part)
    return {cid: c for cid, c in sorted(concepts.items()) if all(c[lang] for lang in LANGS)}


def main() -> None:
    concepts = load_concepts(XLSX)
    ids = list(concepts)

    # Same seed and rule as train_finetune.py / the Colab notebook.
    rng = random.Random(42)
    shuffled = list(ids)
    rng.shuffle(shuffled)
    n_test = round(0.2 * len(shuffled))
    held_out = sorted(shuffled[:n_test])
    train_ids = sorted(shuffled[n_test:])

    # Split the held-out concepts into validation and test, fixed seed.
    rng2 = random.Random(2026)
    held = list(held_out)
    rng2.shuffle(held)
    val_ids = sorted(held[:28])
    test_ids = sorted(held[28:])

    out = {
        "dataset": XLSX.name,
        "seed_split_train": 42,
        "seed_split_val_test": 2026,
        "concepts_total": len(ids),
        "train_ids": train_ids,
        "val_ids": val_ids,
        "test_ids": test_ids,
        "note": "Train = 511 concepts used for fine-tuning. Val = 28 held-out concepts for threshold tuning. Test = 100 held-out concepts for the final table. All three sets are split by concept_id, so no idiom of a test concept was used in training.",
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"train={len(train_ids)} val={len(val_ids)} test={len(test_ids)} -> {OUT}")

    # Show one sample idiom per language for a quick sanity check.
    for cid in test_ids[:3]:
        print(cid, {lang: concepts[cid][lang][0] for lang in LANGS})


if __name__ == "__main__":
    main()
