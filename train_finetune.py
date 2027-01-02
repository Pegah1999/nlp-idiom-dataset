#!/usr/bin/env python3
"""Fine-tune intfloat/multilingual-e5-base on a dataset Excel file.

This follows the notebook `e5-base_LaBSE_colab.ipynb`, but it reads the
Excel file directly and runs on the local machine (MPS on Apple Silicon,
CUDA on a GPU, or CPU).

Run from the project folder:
    python3 train_finetune.py Dataset_v12.xlsx

The model is saved to "models results/multilingual-e5-base-finetuned", where app.py
looks for the "e5-base (fine-tuned)" option.
"""

from __future__ import annotations

import json
import math
import os
import random
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import openpyxl
import torch

ROOT = Path(__file__).resolve().parent
LANGS = ("hindi", "english", "persian")
PAIR_CYCLE = (("hindi", "english"), ("english", "persian"), ("persian", "hindi"))
MODEL_NAME = os.environ.get("TRAIN_MODEL", "intfloat/multilingual-e5-base")
SHORT_NAME = os.environ.get("TRAIN_SHORT", "multilingual-e5-base-finetuned")
PREFIX = "query: "


def load_concepts(xlsx_path: Path) -> dict[str, dict[str, list[str]]]:
    """Group the idioms by concept_id. Split multi-idiom cells on | or /."""
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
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


def build_pairs(concepts: dict, ids: list[str]) -> list[tuple[str, str]]:
    pairs = []
    for cid in ids:
        for src, tgt in PAIR_CYCLE:
            pairs.append((concepts[cid][src][0], concepts[cid][tgt][0]))
    return pairs


def evaluate(model, concepts, test_ids, all_ids, prefix: str = PREFIX) -> dict:
    """Top-1 and Top-3 concept retrieval accuracy for all 6 language directions."""
    import numpy as np

    results = {}
    for src in LANGS:
        for tgt in LANGS:
            if src == tgt:
                continue
            query_cids, queries = [], []
            for cid in test_ids:
                for text in concepts[cid][src]:
                    query_cids.append(cid)
                    queries.append(prefix + text)
            cand_cids, candidates = [], []
            for cid in all_ids:
                for text in concepts[cid][tgt]:
                    cand_cids.append(cid)
                    candidates.append(prefix + text)

            q = model.encode(
                queries, batch_size=32, convert_to_numpy=True,
                normalize_embeddings=True, show_progress_bar=False,
            )
            c = model.encode(
                candidates, batch_size=32, convert_to_numpy=True,
                normalize_embeddings=True, show_progress_bar=False,
            )
            sims = q @ c.T
            top3 = np.argsort(-sims, axis=1)[:, :3]
            cand_cids = np.array(cand_cids)
            hits1 = [cand_cids[row[0]] == cid for row, cid in zip(top3, query_cids)]
            hits3 = [cid in cand_cids[row] for row, cid in zip(top3, query_cids)]
            results[f"{src}->{tgt}"] = {"top1": float(np.mean(hits1)), "top3": float(np.mean(hits3))}

    results["macro_avg"] = {
        "top1": float(np.mean([v["top1"] for k, v in results.items() if k != "macro_avg"])),
        "top3": float(np.mean([v["top3"] for k, v in results.items() if k != "macro_avg"])),
    }
    return results


def main() -> None:
    from datasets import Dataset
    from sentence_transformers import (
        SentenceTransformer,
        SentenceTransformerTrainer,
        SentenceTransformerTrainingArguments,
        losses,
    )

    xlsx = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "Dataset_v12.xlsx"
    if not xlsx.is_absolute():
        xlsx = ROOT / xlsx
    out_dir = ROOT / "models results" / SHORT_NAME

    concepts = load_concepts(xlsx)
    rng = random.Random(42)
    concept_ids = list(concepts)
    rng.shuffle(concept_ids)
    n_test = round(0.2 * len(concept_ids))
    test_ids = sorted(concept_ids[:n_test])
    train_ids = sorted(concept_ids[n_test:])
    train_pairs = build_pairs(concepts, train_ids)
    all_ids = list(concepts)

    print(f"File: {xlsx.name}", flush=True)
    print(f"Concepts with 3 languages: {len(concepts)}", flush=True)
    print(f"Train concepts: {len(train_ids)} | Test concepts: {len(test_ids)}", flush=True)
    print(f"Training pairs: {len(train_pairs)}", flush=True)

    # TRAIN_DEVICE=cpu skips MPS/CUDA. TRAIN_BATCH sets the batch size.
    # On a small Apple Silicon machine (8 GB RAM), MPS runs out of memory
    # for e5-base fine-tuning, so the CPU is the safe choice there.
    device = os.environ.get("TRAIN_DEVICE", "").strip()
    if not device:
        device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    print("Device:", device, flush=True)
    if device == "cpu":
        # The Hugging Face Trainer switches to MPS by itself on Apple Silicon.
        # Hide MPS so that TRAIN_DEVICE=cpu really uses the CPU.
        torch.backends.mps.is_available = lambda: False
        torch.backends.mps.is_built = lambda: False

    started = time.time()
    model = SentenceTransformer(MODEL_NAME, device=device)
    model.max_seq_length = 64
    print(f"Loaded base model in {time.time() - started:.1f}s", flush=True)

    print("Evaluating before fine-tuning...", flush=True)
    before = evaluate(model, concepts, test_ids, all_ids)
    print("Before (macro avg):", before["macro_avg"], flush=True)

    train_ds = Dataset.from_dict({
        "anchor": [PREFIX + a for a, _ in train_pairs],
        "positive": [PREFIX + p for _, p in train_pairs],
    })
    loss = losses.MultipleNegativesRankingLoss(model)
    batch_size = int(os.environ.get("TRAIN_BATCH", "32"))
    epochs, lr = 4, 2e-5
    steps_per_epoch = math.ceil(len(train_ds) / batch_size)
    warmup_steps = max(1, int(0.1 * steps_per_epoch * epochs))
    args = SentenceTransformerTrainingArguments(
        output_dir=str(out_dir / "checkpoints"),
        num_train_epochs=epochs,
        per_device_train_batch_size=batch_size,
        learning_rate=lr,
        warmup_steps=warmup_steps,
        fp16=False,
        logging_steps=10,
        save_strategy="no",
        report_to="none",
        seed=42,
        data_seed=42,
        dataloader_num_workers=0,
        disable_tqdm=True,
    )
    trainer = SentenceTransformerTrainer(model=model, args=args, train_dataset=train_ds, loss=loss)
    train_start = time.time()
    trainer.train()
    print(f"Training took {time.time() - train_start:.1f}s", flush=True)

    print("Evaluating after fine-tuning...", flush=True)
    after = evaluate(model, concepts, test_ids, all_ids)
    print("After (macro avg):", after["macro_avg"], flush=True)

    model.save_pretrained(str(out_dir))
    report = {
        "file": xlsx.name,
        "concepts": len(concepts),
        "train_concepts": len(train_ids),
        "test_concepts": len(test_ids),
        "train_pairs": len(train_pairs),
        "device": device,
        "before": before,
        "after": after,
    }
    (out_dir / "eval_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Saved model to:", out_dir, flush=True)


if __name__ == "__main__":
    main()
