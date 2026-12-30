#!/usr/bin/env python3
"""Recompute tuned thresholds from saved detection predictions.

This does not load any model. It reads evaluation/detection_predictions/*.json
and picks the centre of the best-F1 plateau on the validation set for each
model, then writes evaluation/detection_results.json.

Run from the project folder:
    .venv/bin/python evaluation/tune_thresholds.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evaluation"))

from evaluate_detection import metrics_at, MODEL_SPECS  # noqa: E402

PRED_DIR = ROOT / "evaluation" / "detection_predictions"
OUT = ROOT / "evaluation" / "detection_results.json"


def main() -> None:
    results = {}
    grid = [round(x, 2) for x in np.arange(0.50, 0.991, 0.01)]
    for mk in MODEL_SPECS:
        path = PRED_DIR / f"{mk}.json"
        if not path.exists():
            continue
        records = json.loads(path.read_text(encoding="utf-8"))
        scored = [(t, metrics_at(records["validation"], t)) for t in grid]
        best_f1 = max(m["f1"] for _, m in scored)
        plateau = [t for t, m in scored if abs(m["f1"] - best_f1) < 1e-9]
        tuned_t = round((plateau[0] + plateau[-1]) / 2, 2)
        results[mk] = {
            "tuned_threshold": tuned_t,
            "validation_at_tuned": metrics_at(records["validation"], tuned_t),
            "test_at_tuned": metrics_at(records["test"], tuned_t),
            "validation_at_0.70": metrics_at(records["validation"], 0.70),
            "test_at_0.70": metrics_at(records["test"], 0.70),
            "best_validation_f1": best_f1,
            "f1_plateau": [plateau[0], plateau[-1]],
        }
        t = results[mk]["test_at_tuned"]
        print(f"{mk:20s} tuned={tuned_t:.2f} plateau={plateau[0]:.2f}..{plateau[-1]:.2f} "
              f"test P={t['precision']:.3f} R={t['recall']:.3f} F1={t['f1']:.3f} "
              f"wrong={t['wrong_match_rate_among_accepted_known']:.3f}")
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved", OUT)


if __name__ == "__main__":
    main()
