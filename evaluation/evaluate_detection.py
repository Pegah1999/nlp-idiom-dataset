#!/usr/bin/env python3
"""Tune the cosine threshold per model and test idiom detection.

Validation set: 28 held-out concepts (positive idiom queries) plus ordinary
sentences and idioms missing from the dataset (negative queries).
Test set: 100 held-out concepts plus separate ordinary and missing idioms.

For every model, compute max cosine similarity between the query and the
dataset search entries (idioms, literal translations and meanings, same as
app.py). A query is accepted when max cosine >= threshold.

Metrics:
  precision, recall, F1 (positive class = known dataset idiom)
  false accept rate on ordinary sentences and on missing idioms
  wrong-match rate = accepted known idioms whose top-1 concept is wrong
  top-1 accuracy = correct top-1 concept over all known idiom queries

Run from the project folder:
    .venv/bin/python evaluation/evaluate_detection.py
"""

from __future__ import annotations

import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import app  # noqa: E402

XLSX = ROOT / "Dataset_v14.xlsx"
SETS = ROOT / "evaluation" / "detection_sets.json"
SPLIT = ROOT / "evaluation" / "test_set_v14.json"
OUT = ROOT / "evaluation" / "detection_results.json"
PRED_DIR = ROOT / "evaluation" / "detection_predictions"
LANGS = ("hindi", "english", "persian")


def load_rows_with_ids() -> list[dict]:
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    ws = wb["Sheet1"] if "Sheet1" in wb.sheetnames else wb.active
    rows = []
    for excel_row, values in enumerate(ws.iter_rows(min_row=2, max_col=10, values_only=True), start=2):
        vals = ["" if v is None else str(v).strip() for v in values]
        vals += [""] * (10 - len(vals))
        if not any(vals[:3]):
            continue
        rows.append(
            {
                "excel_row": excel_row,
                "hindi": vals[0],
                "english": vals[1],
                "persian": vals[2],
                "literal": vals[3],
                "sentiment": vals[4].lower(),
                "concept_id": vals[5],
                "meaning_hi": vals[7],
                "meaning_en": vals[8],
                "meaning_fa": vals[9],
            }
        )
    return rows


MODEL_SPECS = {
    "e5-small-base": ("intfloat/multilingual-e5-small", "query: "),
    "e5-small-finetuned": (str(ROOT / "models results" / "multilingual-e5-small-finetuned"), "query: "),
    "e5-base-base": ("intfloat/multilingual-e5-base", "query: "),
    "e5-base-finetuned": (str(ROOT / "models results" / "multilingual-e5-base-finetuned"), "query: "),
    "LaBSE-base": ("sentence-transformers/LaBSE", ""),
    "LaBSE-finetuned": (str(ROOT / "models results" / "LaBSE-finetuned"), ""),
}


def metrics_at(records: list[dict], threshold: float) -> dict:
    pos = [r for r in records if r["class"] == "known"]
    neg = [r for r in records if r["class"] != "known"]
    tp = sum(1 for r in pos if r["score"] >= threshold)
    fn = len(pos) - tp
    fp = sum(1 for r in neg if r["score"] >= threshold)
    tn = len(neg) - fp
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    accepted_pos = [r for r in pos if r["score"] >= threshold]
    wrong_match = sum(1 for r in accepted_pos if r["top1_concept_id"] != r["concept_id"])
    ordinary = [r for r in records if r["class"] == "ordinary"]
    missing = [r for r in records if r["class"] == "missing"]
    return {
        "threshold": round(threshold, 2),
        "n_known": len(pos),
        "n_ordinary": len(ordinary),
        "n_missing": len(missing),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_accept_rate_all_negatives": round(fp / (fp + tn), 4) if fp + tn else 0.0,
        "false_accept_rate_ordinary": round(sum(1 for r in ordinary if r["score"] >= threshold) / len(ordinary), 4) if ordinary else 0.0,
        "false_accept_rate_missing_idioms": round(sum(1 for r in missing if r["score"] >= threshold) / len(missing), 4) if missing else 0.0,
        "known_accept_rate": round(tp / len(pos), 4) if pos else 0.0,
        "wrong_match_rate_among_accepted_known": round(wrong_match / len(accepted_pos), 4) if accepted_pos else 0.0,
        "top1_concept_accuracy_on_known": round(sum(1 for r in pos if r["top1_concept_id"] == r["concept_id"]) / len(pos), 4) if pos else 0.0,
    }


def main() -> None:
    PRED_DIR.mkdir(parents=True, exist_ok=True)
    sets = json.loads(SETS.read_text(encoding="utf-8"))
    model_keys = sys.argv[1:] or list(MODEL_SPECS)
    results = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}

    rows = load_rows_with_ids()
    entries = app.build_search_entries(rows)
    print("search entries:", len(entries), flush=True)

    from sentence_transformers import SentenceTransformer
    import torch

    for model_key in model_keys:
        if model_key not in MODEL_SPECS:
            print("unknown model", model_key)
            continue
        source, prefix = MODEL_SPECS[model_key]
        print("loading", model_key, source, flush=True)
        t0 = time.time()
        model = SentenceTransformer(source)
        if hasattr(model, "max_seq_length"):
            model.max_seq_length = 64
        entry_texts = [prefix + e["text"] for e in entries]
        emb = np.asarray(
            model.encode(entry_texts, batch_size=64, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False),
            dtype=np.float32,
        )
        print(f"  entries encoded in {time.time() - t0:.1f}s", flush=True)

        records = {"validation": [], "test": []}
        for split_name in ("validation", "test"):
            for cls, items in sets[split_name].items():
                if not items:
                    continue
                texts = [item["text"] for item in items]
                q_emb = np.asarray(
                    model.encode([prefix + t for t in texts], batch_size=64, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False),
                    dtype=np.float32,
                )
                sims = q_emb @ emb.T
                for item, sim_row in zip(items, sims):
                    idx = int(np.argmax(sim_row))
                    e = entries[idx]
                    row = rows[e["row_idx"]]
                    records[split_name].append(
                        {
                            "class": {"known_idioms": "known", "ordinary": "ordinary", "missing_idioms": "missing"}[cls],
                            "text": item["text"],
                            "lang": item.get("lang"),
                            "concept_id": item.get("concept_id"),
                            "score": round(float(sim_row[idx]), 4),
                            "top1_concept_id": row["concept_id"],
                            "top1_excel_row": row["excel_row"],
                            "top1_text": e["text"],
                            "top1_entry_kind": e["kind"],
                        }
                    )

        # Tune threshold on validation; pick the centre of the best-F1 plateau.
        grid = [round(x, 2) for x in np.arange(0.50, 0.991, 0.01)]
        scored = [(t, metrics_at(records["validation"], t)) for t in grid]
        best_f1 = max(m["f1"] for _, m in scored)
        plateau = [t for t, m in scored if abs(m["f1"] - best_f1) < 1e-9]
        tuned_t = round((plateau[0] + plateau[-1]) / 2, 2)
        best = (None, tuned_t, metrics_at(records["validation"], tuned_t))
        model_res = {
            "tuned_threshold": tuned_t,
            "validation_at_tuned": metrics_at(records["validation"], tuned_t),
            "test_at_tuned": metrics_at(records["test"], tuned_t),
            "validation_at_0.70": metrics_at(records["validation"], 0.70),
            "test_at_0.70": metrics_at(records["test"], 0.70),
            "best_validation_grid": best[2],
        }
        results[model_key] = model_res
        (PRED_DIR / f"{model_key}.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
        OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{model_key}: tuned={tuned_t} val F1={model_res['validation_at_tuned']['f1']} "
              f"test P={model_res['test_at_tuned']['precision']} R={model_res['test_at_tuned']['recall']} "
              f"F1={model_res['test_at_tuned']['f1']} top1={model_res['test_at_tuned']['top1_concept_accuracy_on_known']}",
              flush=True)
        del model, emb
        import gc

        gc.collect()
        try:
            torch.mps.empty_cache()
        except Exception:
            pass


if __name__ == "__main__":
    main()
