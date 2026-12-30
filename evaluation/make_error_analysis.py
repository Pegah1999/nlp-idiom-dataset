#!/usr/bin/env python3
"""Collect 50 retrieval failures of the best model and assign error types.

Input: evaluation/predictions/LaBSE-finetuned.json (100 held-out test concepts).
Output:
  evaluation/error_analysis_50.csv  — 50 failures with an automatic draft category
  evaluation/error_analysis_summary.md — counts by category

The categories are a first draft for the two human reviewers to check:
  literal_reading        – the model matches the literal/image words, not the meaning
  opposite_sentiment     – the matched idiom has the opposite tone or polarity
  near_synonym           – the match is close in meaning but not the same concept
  no_real_equivalent     – the dataset has no idiom with this meaning
  multi_variant_or_typo  – the query/matched text is a variant or has a typo
  other                  – does not fit the above

Run from the project folder:
    .venv/bin/python evaluation/make_error_analysis.py
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import app  # noqa: E402
import openpyxl  # noqa: E402

XLSX = ROOT / "Dataset_v14.xlsx"
PRED = ROOT / "evaluation" / "predictions" / "LaBSE-finetuned.json"
OUT_CSV = ROOT / "evaluation" / "error_analysis_50.csv"
OUT_MD = ROOT / "evaluation" / "error_analysis_summary.md"
DIRS = ["hindi->english", "hindi->persian", "english->hindi", "english->persian", "persian->hindi", "persian->english"]


def load_rows() -> dict[str, dict]:
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    ws = wb["Sheet1"]
    rows = {}
    for values in ws.iter_rows(min_row=2, max_col=10, values_only=True):
        vals = ["" if v is None else str(v).strip() for v in values]
        if not any(vals[:3]):
            continue
        rows[vals[5]] = {
            "concept_id": vals[5],
            "hindi": vals[0],
            "english": vals[1],
            "persian": vals[2],
            "literal": vals[3],
            "sentiment": vals[4],
            "meaning_en": vals[8],
            "meaning_hi": vals[7],
            "meaning_fa": vals[9],
        }
    return rows


def main() -> None:
    concepts = load_rows()
    preds = json.loads(PRED.read_text(encoding="utf-8"))
    failures = []
    for direction in DIRS:
        src, tgt = direction.split("->")
        for q in preds[direction]:
            if q["rank"] != 1:
                top = q["top5"][0]
                failures.append(
                    {
                        "direction": direction,
                        "query_lang": src,
                        "query": q["query"],
                        "gold_concept_id": q["concept_id"],
                        "gold_idiom_in_target": concepts[q["concept_id"]][tgt],
                        "gold_english_meaning": concepts[q["concept_id"]]["meaning_en"],
                        "gold_sentiment": concepts[q["concept_id"]]["sentiment"],
                        "gold_rank": q["rank"],
                        "top1_concept_id": top["concept_id"],
                        "top1_idiom_in_target": concepts[top["concept_id"]][tgt],
                        "top1_english_meaning": concepts[top["concept_id"]]["meaning_en"],
                        "top1_sentiment": concepts[top["concept_id"]]["sentiment"],
                        "top1_score": top["score"],
                    }
                )
    # Fixed, balanced sample: take up to 9 per direction in a fixed shuffled order.
    import random
    rng = random.Random(14)
    rng.shuffle(failures)
    by_dir = {d: [] for d in DIRS}
    for f in failures:
        by_dir[f["direction"]].append(f)
    picked = []
    idx = 0
    while len(picked) < 50 and any(by_dir.values()):
        d = DIRS[idx % len(DIRS)]
        if by_dir[d]:
            picked.append(by_dir[d].pop())
        idx += 1
    picked = picked[:50]

    # One Gemini call to draft a category and a short reason for all 50.
    cfg = app.llm_config()
    cats = ["literal_reading", "opposite_sentiment", "near_synonym", "no_real_equivalent",
            "multi_variant_or_typo", "other"]
    prompt = (
        "You are a linguist on Hindi, English and Persian idioms. For each failed retrieval case, "
        "choose ONE error type from: literal_reading, opposite_sentiment, near_synonym, "
        "no_real_equivalent, multi_variant_or_typo, other. Explain in one short sentence. "
        "The query should match the gold idiom. The system returned the top-1 idiom shown. "
        "Return JSON only: {\"items\": [{\"id\": 1, \"category\": \"...\", \"reason\": \"...\"}]}\n\n"
        "Cases:\n" + json.dumps(
            [
                {
                    "id": i + 1,
                    "query": f["query"],
                    "gold_idiom_target": f["gold_idiom_in_target"],
                    "gold_meaning": f["gold_english_meaning"],
                    "top1_idiom_target": f["top1_idiom_in_target"],
                    "top1_meaning": f["top1_english_meaning"],
                }
                for i, f in enumerate(picked)
            ],
            ensure_ascii=False,
        )
    )
    result = None
    for _ in range(3):
        data = app.parse_json_reply(app.call_llm(prompt, cfg)) if cfg else None
        if data and isinstance(data.get("items"), list):
            result = data["items"]
            break
    labels = {}
    if result:
        for item in result:
            try:
                labels[int(item["id"])] = (str(item.get("category") or "other"), str(item.get("reason") or ""))
            except Exception:
                pass
    for i, f in enumerate(picked, start=1):
        cat, reason = labels.get(i, ("unlabelled", ""))
        if cat not in cats:
            cat = "other"
        f["draft_category"] = cat
        f["draft_reason"] = reason
        f["review_note"] = ""

    fieldnames = list(picked[0].keys())
    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(picked)
    counts = Counter(f["draft_category"] for f in picked)
    lines = [
        "# Error analysis (draft, 50 failures of LaBSE-finetuned)",
        "",
        f"Failures were sampled from the 100-concept v14 test set ({len(concepts)} concepts total).",
        "Categories were drafted with Gemini and must be checked by two speakers of the languages.",
        "",
        "| Error type | Count | Share |",
        "|---|---:|---:|",
    ]
    for c in cats:
        lines.append(f"| {c} | {counts.get(c, 0)} | {counts.get(c, 0) / len(picked):.0%} |")
    if counts.get("unlabelled"):
        lines.append(f"| unlabelled | {counts['unlabelled']} | {counts['unlabelled'] / len(picked):.0%} |")
    lines += ["", f"Full list with queries, gold idioms, top-1 predictions and notes: `{OUT_CSV.name}`."]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("failures total:", len(failures), "picked:", len(picked))
    print("labels:", len(labels), counts)
    print("saved", OUT_CSV, OUT_MD)


if __name__ == "__main__":
    main()
