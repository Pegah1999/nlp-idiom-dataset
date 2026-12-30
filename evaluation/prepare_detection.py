#!/usr/bin/env python3
"""Build the fixed validation and test sets for the detection task.

Queries come from:
  - known idioms in Dataset_v14 (from the fixed val/test concepts)
  - ordinary sentences (not idioms)
  - idioms that are not in Dataset_v14

Run from the project folder:
    .venv/bin/python evaluation/prepare_detection.py
"""

from __future__ import annotations

import difflib
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
import openpyxl  # noqa: E402

XLSX = ROOT / "Dataset_v14.xlsx"
SPLIT = ROOT / "evaluation" / "test_set_v14.json"
POOL = ROOT / "evaluation" / "detection_queries.json"
OUT = ROOT / "evaluation" / "detection_sets.json"
LANGS = ("hindi", "english", "persian")


def load_concepts() -> dict[str, dict[str, list[str]]]:
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    ws = wb["Sheet1"] if "Sheet1" in wb.sheetnames else wb.active
    from collections import defaultdict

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
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    pool = json.loads(POOL.read_text(encoding="utf-8"))
    concepts = load_concepts()

    rows = app.load_rows(str(XLSX), XLSX.stat().st_mtime)
    known_norm = []
    for row in rows:
        for key in ("hindi", "english", "persian", "meaning_hi", "meaning_en", "meaning_fa", "literal"):
            if not row.get(key):
                continue
            for part in re.split(r"[|/]", row[key]):
                part = part.strip()
                if part:
                    known_norm.append(app.normalize(part))

    def near_known(text: str) -> bool:
        q = app.normalize(text)
        if not q:
            return True
        for k in known_norm:
            if not k:
                continue
            if q == k or (len(q) >= 3 and len(k) >= 3 and (q in k or k in q)):
                return True
            if difflib.SequenceMatcher(None, q, k).ratio() >= 0.82:
                return True
        return False

    # Filter idioms that are close variants of dataset entries.
    missing = {}
    for lang in LANGS:
        kept, dropped = [], []
        for item in pool["missing_idioms"][lang]:
            if near_known(item):
                dropped.append(item)
            else:
                kept.append(item)
        missing[lang] = kept
        print(lang, "missing kept", len(kept), "dropped", len(dropped), dropped[:4])

    rng = random.Random(777)
    test_set = {"known_idioms": [], "ordinary": [], "missing_idioms": []}
    val_set = {"known_idioms": [], "ordinary": [], "missing_idioms": []}

    # Positive validation queries: one idiom per val concept per language.
    for lang in LANGS:
        for cid in split["val_ids"]:
            val_set["known_idioms"].append(
                {"lang": lang, "concept_id": cid, "text": concepts[cid][lang][0]}
            )

    # Positive test queries: 40 concepts per language, one idiom each.
    for lang in LANGS:
        chosen = rng.sample(split["test_ids"], min(40, len(split["test_ids"])))
        for cid in sorted(chosen):
            variants = concepts[cid][lang]
            test_set["known_idioms"].append(
                {"lang": lang, "concept_id": cid, "text": rng.choice(variants)}
            )

    # Negatives per language: validation takes 10 ordinary + up to 5 missing idioms;
    # the rest goes to the test set (up to 20 per language).
    for lang in LANGS:
        ordinary = pool["ordinary"][lang]
        val_set["ordinary"] += [{"lang": lang, "text": t} for t in ordinary[:10]]
        test_set["ordinary"] += [{"lang": lang, "text": t} for t in ordinary[10:30]]
        items = missing[lang]
        val_set["missing_idioms"] += [{"lang": lang, "text": t} for t in items[:5]]
        test_set["missing_idioms"] += [{"lang": lang, "text": t} for t in items[5:25]]

    out = {
        "seed": 777,
        "note": "Known idioms use the fixed val/test concepts. Ordinary sentences and missing idioms are Gemini drafts checked against the dataset (exact, substring and fuzzy similarity < 0.82).",
        "validation": val_set,
        "test": test_set,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("val:", {k: len(v) for k, v in val_set.items()})
    print("test:", {k: len(v) for k, v in test_set.items()})
    print("saved", OUT)


if __name__ == "__main__":
    main()
