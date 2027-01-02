#!/usr/bin/env python3
"""Evaluate the best fine-tuned model (LaBSE-finetuned) with Gemini.

Two evaluations:
1. Cross-lingual retrieval with Gemini reranking of the top-5 embedding
   candidates (no threshold, to compare with the retrieval table). A fixed
   sample of 20 test concepts per direction is used to limit API calls.
2. Detection with the app flow (threshold + Gemini pick) on a fixed sample of
   test detection queries. The full detection test is already evaluated
   without Gemini in detection_results.json.

Gemini replies are cached in evaluation/gemini_cache.json so the script can
resume after a stop or a rate limit.

Run from the project folder:
    .venv/bin/python evaluation/evaluate_gemini.py
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import app  # noqa: E402

XLSX = ROOT / "Dataset_v14.xlsx"
SPLIT = ROOT / "evaluation" / "test_set_v14.json"
SETS = ROOT / "evaluation" / "detection_sets.json"
PRED = ROOT / "evaluation" / "predictions" / "LaBSE-finetuned.json"
DET = ROOT / "evaluation" / "detection_results.json"
CACHE = ROOT / "evaluation" / "gemini_cache.json"
OUT_RET = ROOT / "evaluation" / "gemini_retrieval_results.json"
OUT_DET = ROOT / "evaluation" / "gemini_detection_results.json"
DIRS = ["hindi->english", "hindi->persian", "english->hindi", "english->persian", "persian->hindi", "persian->english"]
SAMPLE_CONCEPTS = 20


def load_rows() -> tuple[list[dict], dict[str, dict]]:
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    ws = wb["Sheet1"]
    rows, by_cid = [], {}
    for excel_row, values in enumerate(ws.iter_rows(min_row=2, max_col=10, values_only=True), start=2):
        vals = ["" if v is None else str(v).strip() for v in values]
        vals += [""] * (10 - len(vals))
        if not any(vals[:3]):
            continue
        row = {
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
        rows.append(row)
        by_cid[row["concept_id"]] = row
    return rows, by_cid


def load_cache() -> dict:
    if CACHE.exists():
        try:
            return json.loads(CACHE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_cache(cache: dict) -> None:
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")


def pick_with_retry(key: str, query: str, candidates: list[tuple[dict, float]], cfg: dict, cache: dict) -> tuple[dict | None, int]:
    """Return (llm_pick result or None, api_failures). Uses the cache."""
    if key in cache:
        return cache[key], 0
    failures = 0
    for attempt in range(4):
        result = app.llm_pick(query, candidates, cfg)
        if result is not None:
            cache[key] = result
            save_cache(cache)
            return result, failures
        failures += 1
        time.sleep(1.5 + attempt * 2)
    return None, failures


def summarize(ranks: list[int]) -> dict:
    n = len(ranks)
    return {
        "n": n,
        "top1": round(sum(r == 1 for r in ranks) / n, 4),
        "top3": round(sum(r <= 3 for r in ranks) / n, 4),
        "mrr": round(sum(1.0 / r if r < 999 else 0.0 for r in ranks) / n, 4),
    }


def eval_retrieval(by_cid: dict[str, dict], cfg: dict, cache: dict) -> dict:
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    preds = json.loads(PRED.read_text(encoding="utf-8"))
    rng = random.Random(2026)
    out = {"sample_concepts_per_direction": SAMPLE_CONCEPTS, "model": "LaBSE-finetuned", "per_direction": {}}
    all_emb, all_gem = [], []
    api_failures = 0
    null_rejections = 0
    for direction in DIRS:
        chosen = sorted(rng.sample(split["test_ids"], min(SAMPLE_CONCEPTS, len(split["test_ids"]))))
        chosen_set = set(chosen)
        queries = [q for q in preds[direction] if q["concept_id"] in chosen_set]
        emb_ranks, gem_ranks = [], []
        for q in queries:
            gold = q["concept_id"]
            orig_rank = q["rank"]
            emb_ranks.append(orig_rank)
            # Top-5 distinct candidate concepts in embedding order.
            cands, seen = [], set()
            for item in q["top5"]:
                cid = item["concept_id"]
                if cid in seen:
                    continue
                seen.add(cid)
                cands.append((by_cid[cid], item["score"]))
            key = "ret|" + direction + "|" + q["query"] + "|" + ",".join(c[0]["concept_id"] for c in cands)
            result, fails = pick_with_retry(key, q["query"], cands, cfg, cache)
            api_failures += fails
            if result is None:
                gem_ranks.append(orig_rank)  # API failed: keep embedding result
                continue
            choice = result.get("choice")
            cids = [c[0]["concept_id"] for c in cands]
            if choice is None:
                null_rejections += 1
                gem_ranks.append(999)  # Gemini rejected every candidate
                continue
            if gold not in cids:
                gem_ranks.append(orig_rank)
                continue
            picked_cid = cids[choice - 1]
            if picked_cid == gold:
                gem_ranks.append(1)
            else:
                order = [picked_cid] + [c for c in cids if c != picked_cid]
                gem_ranks.append(order.index(gold) + 1)
        out["per_direction"][direction] = {
            "embedding": summarize(emb_ranks),
            "gemini": summarize(gem_ranks),
        }
        all_emb += emb_ranks
        all_gem += gem_ranks
        print(direction, "emb", summarize(emb_ranks), "gemini", summarize(gem_ranks), flush=True)
    out["macro_avg"] = {"embedding": summarize(all_emb), "gemini": summarize(all_gem)}
    out["api_failures_after_retries"] = api_failures
    out["gemini_null_rejections"] = null_rejections
    OUT_RET.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved", OUT_RET, "api_failures", api_failures, "null_rejections", null_rejections, flush=True)
    return out


def eval_detection(rows: list[dict], by_cid: dict[str, dict], cfg: dict, cache: dict, threshold: float) -> dict:
    """Evaluate the app flow (threshold + Gemini pick) on a fixed detection sample."""
    from sentence_transformers import SentenceTransformer
    import torch

    sets = json.loads(SETS.read_text(encoding="utf-8"))
    test = sets["test"]
    # Fixed sample: 10 known per language, 5 ordinary per language, 5 missing per language.
    sample = {"known_idioms": [], "ordinary": [], "missing_idioms": []}
    for lang in ("hindi", "english", "persian"):
        sample["known_idioms"] += [x for x in test["known_idioms"] if x["lang"] == lang][:10]
        sample["ordinary"] += [x for x in test["ordinary"] if x["lang"] == lang][:5]
        sample["missing_idioms"] += [x for x in test["missing_idioms"] if x["lang"] == lang][:5]

    model = SentenceTransformer(str(ROOT / "models results" / "LaBSE-finetuned"))
    if hasattr(model, "max_seq_length"):
        model.max_seq_length = 64
    entries = app.build_search_entries(rows)
    emb = np.asarray(
        model.encode([e["text"] for e in entries], batch_size=64, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False),
        dtype=np.float32,
    )
    # Best entry per row (max score), so we can build row candidates like app.py.
    row_best = {}
    for i, e in enumerate(entries):
        row_best.setdefault(e["row_idx"], []).append(i)

    records = []
    api_failures = 0
    for cls, items in sample.items():
        if not items:
            continue
        q_emb = np.asarray(
            model.encode([x["text"] for x in items], batch_size=64, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False),
            dtype=np.float32,
        )
        sims = q_emb @ emb.T
        for item, sim_row in zip(items, sims):
            # Candidate rows with score >= threshold, top 5 distinct rows, same as app.meaning_search.
            best_per_row = {}
            for row_idx, idxs in row_best.items():
                sc = max(float(sim_row[j]) for j in idxs)
                best_per_row[row_idx] = sc
            top = sorted(best_per_row.items(), key=lambda kv: -kv[1])[:5]
            cands = [(rows[idx], sc) for idx, sc in top if sc >= threshold]
            record = {
                "class": {"known_idioms": "known", "ordinary": "ordinary", "missing_idioms": "missing"}[cls],
                "lang": item["lang"],
                "text": item["text"],
                "concept_id": item.get("concept_id"),
                "max_score": round(float(sim_row.max()), 4),
                "n_candidates": len(cands),
            }
            if not cands:
                record.update({"accepted": False, "picked_concept_id": None, "correct": None, "reason": "below threshold"})
            else:
                key = "det|" + str(threshold) + "|" + item["text"] + "|" + ",".join(c[0]["concept_id"] for c in cands)
                result, fails = pick_with_retry(key, item["text"], cands, cfg, cache)
                api_failures += fails
                if result is None:
                    # API failed: behave like app.py fallback to top candidate.
                    picked = cands[0][0]
                    record.update({"accepted": True, "picked_concept_id": picked["concept_id"], "correct": picked["concept_id"] == item.get("concept_id"), "reason": "api_failed_fallback"})
                elif result.get("choice") is None:
                    record.update({"accepted": False, "picked_concept_id": None, "correct": None, "reason": "gemini_none"})
                else:
                    picked = cands[result["choice"] - 1][0]
                    record.update({"accepted": True, "picked_concept_id": picked["concept_id"], "correct": picked["concept_id"] == item.get("concept_id"), "reason": result.get("reason", "")})
            records.append(record)

    pos = [r for r in records if r["class"] == "known"]
    neg = [r for r in records if r["class"] != "known"]
    accepted_pos = [r for r in pos if r["accepted"]]
    accepted_neg = [r for r in neg if r["accepted"]]
    tp = sum(1 for r in pos if r["accepted"] and r["correct"])
    fp = len(accepted_neg) + sum(1 for r in accepted_pos if not r["correct"])
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = sum(1 for r in pos if r["accepted"]) / len(pos) if pos else 0.0
    summary = {
        "threshold": threshold,
        "sample": {k: len(v) for k, v in sample.items()},
        "accepted_known": len(accepted_pos),
        "accepted_ordinary": sum(1 for r in neg if r["class"] == "ordinary" and r["accepted"]),
        "accepted_missing": sum(1 for r in neg if r["class"] == "missing" and r["accepted"]),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0,
        "wrong_match_rate_among_accepted_known": round(sum(1 for r in accepted_pos if not r["correct"]) / len(accepted_pos), 4) if accepted_pos else 0.0,
        "api_failures_after_retries": api_failures,
    }
    OUT_DET.write_text(json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("detection with Gemini:", summary, flush=True)
    return summary


def main() -> None:
    cfg = app.llm_config()
    if not cfg:
        raise SystemExit("No LLM key in .env")
    rows, by_cid = load_rows()
    cache = load_cache()
    eval_retrieval(by_cid, cfg, cache)
    det = json.loads(DET.read_text(encoding="utf-8"))
    threshold = det["LaBSE-finetuned"]["tuned_threshold"]
    eval_detection(rows, by_cid, cfg, cache, threshold)


if __name__ == "__main__":
    main()
