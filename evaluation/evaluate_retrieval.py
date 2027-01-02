#!/usr/bin/env python3
"""Evaluate retrieval on the fixed Dataset_v14 test split.

Models:
  - text baseline (exact text, then fuzzy spelling similarity)
  - e5-small base / fine-tuned
  - e5-base base / fine-tuned
  - LaBSE base / fine-tuned

Metrics for all six language directions: Top-1, Top-3, MRR.
The split is fixed in evaluation/test_set_v14.json (100 test concepts).
Predictions are saved to evaluation/predictions/<model>.json so that error
analysis and threshold tuning can use them.

Run from the project folder:
    .venv/bin/python evaluation/evaluate_retrieval.py            # all models
    .venv/bin/python evaluation/evaluate_retrieval.py e5-small   # one group
"""

from __future__ import annotations

import difflib
import gc
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
XLSX = ROOT / "Dataset_v14.xlsx"
SPLIT = ROOT / "evaluation" / "test_set_v14.json"
PRED_DIR = ROOT / "evaluation" / "predictions"
OUT_JSON = ROOT / "evaluation" / "retrieval_results.json"
LANGS = ("hindi", "english", "persian")
DIRECTIONS = [(s, t) for s in LANGS for t in LANGS if s != t]

CHAR_FIX = str.maketrans(
    {"ي": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "آ": "ا", "ؤ": "و", "ئ": "ی", "ى": "ی", "ۀ": "ه"}
)


def normalize(text: str) -> str:
    text = str(text or "").lower().translate(CHAR_FIX)
    text = re.sub(r"[\u064B-\u0652\u0640\u200c\u200d\u200e\u200f]", "", text)
    text = re.sub(r"[\W_]+", " ", text)
    return " ".join(text.split())


def load_concepts() -> dict[str, dict[str, list[str]]]:
    wb = openpyxl.load_workbook(XLSX, data_only=True)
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


def rank_metrics(cand_cids: list[str], sim_row: np.ndarray, gold_cid: str) -> tuple[int, list[dict]]:
    """Return 1-based rank of the first candidate with gold_cid, plus top-5 list."""
    order = np.argsort(-sim_row, kind="stable")
    rank = None
    top5 = []
    for pos, idx in enumerate(order):
        cid = cand_cids[int(idx)]
        if rank is None and cid == gold_cid:
            rank = pos + 1
        if len(top5) < 5:
            top5.append((int(idx), float(sim_row[int(idx)]), cid))
    return rank or (len(order) + 1), [
        {"rank": i + 1, "cand_idx": idx, "score": score, "concept_id": cid}
        for i, (idx, score, cid) in enumerate(top5)
    ]


def summarize(per_query: list[dict]) -> dict:
    n = len(per_query)
    return {
        "n": n,
        "top1": round(sum(q["rank"] == 1 for q in per_query) / n, 4) if n else 0.0,
        "top3": round(sum(q["rank"] <= 3 for q in per_query) / n, 4) if n else 0.0,
        "mrr": round(sum(1.0 / q["rank"] for q in per_query) / n, 4) if n else 0.0,
    }


def eval_text_baseline(concepts: dict, test_ids: list[str]) -> dict:
    """Exact text match, then fuzzy string similarity, across languages."""
    results = {}
    preds = {}
    for src, tgt in DIRECTIONS:
        cands = [(cid, t) for cid in sorted(concepts) for t in concepts[cid][tgt]]
        cand_keys = [(cid, t, normalize(t)) for cid, t in cands]
        queries = []
        for cid in test_ids:
            for t in concepts[cid][src]:
                queries.append((cid, t))
        per_query = []
        for cid, text in queries:
            q = normalize(text)
            scored = []
            for cid2, t2, k2 in cand_keys:
                ratio = difflib.SequenceMatcher(None, q, k2).ratio() if q and k2 else 0.0
                if q and q == k2:
                    ratio = 1.0
                scored.append((ratio, cid2, t2))
            scored.sort(key=lambda x: -x[0])
            rank = next((i + 1 for i, (_, c2, _) in enumerate(scored) if c2 == cid), len(scored) + 1)
            # Require at least 0.6 fuzzy similarity for a usable rank.
            if scored[0][0] < 0.6:
                rank = len(scored) + 1
            top5 = [
                {"rank": i + 1, "score": round(float(sc), 4), "concept_id": c2, "text": t2}
                for i, (sc, c2, t2) in enumerate(scored[:5])
            ]
            per_query.append({"query": text, "concept_id": cid, "rank": rank, "top5": top5})
        direction = f"{src}->{tgt}"
        results[direction] = summarize(per_query)
        preds[direction] = per_query
    results["macro_avg"] = {
        k: round(sum(v[k] for v in results.values()) / 6, 4) for k in ("top1", "top3", "mrr")
    }
    return {"metrics": results, "predictions": preds}


def eval_model(concepts: dict, test_ids: list[str], model_key: str, source: str, prefix: str) -> dict:
    from sentence_transformers import SentenceTransformer
    import torch

    print(f"loading {model_key} from {source}", flush=True)
    t0 = time.time()
    model = SentenceTransformer(source)
    if hasattr(model, "max_seq_length"):
        model.max_seq_length = 64
    try:
        device = next(model.parameters()).device
    except Exception:
        device = "cpu"
    print(f"loaded on {device} in {time.time() - t0:.1f}s", flush=True)

    all_ids = sorted(concepts)
    emb = {}
    entries = {}
    for lang in LANGS:
        texts, cids = [], []
        for cid in all_ids:
            for t in concepts[cid][lang]:
                texts.append(prefix + t)
                cids.append(cid)
        entries[lang] = {"texts": texts, "cids": cids}
        t1 = time.time()
        emb[lang] = np.asarray(
            model.encode(texts, batch_size=64, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False),
            dtype=np.float32,
        )
        print(f"  encoded {lang}: {len(texts)} in {time.time() - t1:.1f}s", flush=True)

    results = {}
    preds = {}
    for src, tgt in DIRECTIONS:
        queries = []
        for cid in test_ids:
            for t in concepts[cid][src]:
                queries.append((cid, t))
        q_texts = [prefix + t for _, t in queries]
        q_emb = np.asarray(
            model.encode(q_texts, batch_size=64, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False),
            dtype=np.float32,
        )
        sims = q_emb @ emb[tgt].T
        cand_cids = entries[tgt]["cids"]
        cand_texts = entries[tgt]["texts"]
        per_query = []
        for i, (cid, text) in enumerate(queries):
            rank, top5 = rank_metrics(cand_cids, sims[i], cid)
            for item in top5:
                item["text"] = cand_texts[item["cand_idx"]].removeprefix(prefix)
                del item["cand_idx"]
            per_query.append({"query": text, "concept_id": cid, "rank": rank, "top5": top5})
        direction = f"{src}->{tgt}"
        results[direction] = summarize(per_query)
        preds[direction] = per_query
    results["macro_avg"] = {
        k: round(sum(v[k] for v in results.values()) / 6, 4) for k in ("top1", "top3", "mrr")
    }
    print(f"{model_key} macro: {results['macro_avg']}", flush=True)
    del model
    gc.collect()
    try:
        torch.mps.empty_cache()
    except Exception:
        pass
    return {"metrics": results, "predictions": preds}


MODEL_SPECS = {
    "e5-small-base": ("intfloat/multilingual-e5-small", "query: "),
    "e5-small-finetuned": (str(ROOT / "models results" / "multilingual-e5-small-finetuned"), "query: "),
    "e5-base-base": ("intfloat/multilingual-e5-base", "query: "),
    "e5-base-finetuned": (str(ROOT / "models results" / "multilingual-e5-base-finetuned"), "query: "),
    "LaBSE-base": ("sentence-transformers/LaBSE", ""),
    "LaBSE-finetuned": (str(ROOT / "models results" / "LaBSE-finetuned"), ""),
}


def main() -> None:
    PRED_DIR.mkdir(parents=True, exist_ok=True)
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    test_ids = split["test_ids"]
    concepts = load_concepts()
    args = sys.argv[1:]
    which = args if args else ["text"] + list(MODEL_SPECS)

    all_results = json.loads(OUT_JSON.read_text(encoding="utf-8")) if OUT_JSON.exists() else {}
    for key in which:
        if key == "text":
            print("evaluating text baseline", flush=True)
            res = eval_text_baseline(concepts, test_ids)
            name = "text_baseline"
        else:
            if key not in MODEL_SPECS:
                print("unknown key", key)
                continue
            source, prefix = MODEL_SPECS[key]
            res = eval_model(concepts, test_ids, key, source, prefix)
            name = key
        all_results[name] = res["metrics"]
        (PRED_DIR / f"{name}.json").write_text(json.dumps(res["predictions"], ensure_ascii=False, indent=1), encoding="utf-8")
        OUT_JSON.write_text(json.dumps(all_results, ensure_ascii=False, indent=2), encoding="utf-8")
        print("saved", name, flush=True)


if __name__ == "__main__":
    main()
