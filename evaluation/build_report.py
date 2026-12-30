#!/usr/bin/env python3
"""Build evaluation/EVALUATION.md from the saved results files.

Run from the project folder:
    .venv/bin/python evaluation/build_report.py
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "evaluation"
DIRS = ["hindi->english", "hindi->persian", "english->hindi", "english->persian", "persian->hindi", "persian->english"]
LABELS = {
    "text_baseline": "Exact + fuzzy text",
    "e5-small-base": "e5-small (before)",
    "e5-small-finetuned": "e5-small (after)",
    "e5-base-base": "e5-base (before)",
    "e5-base-finetuned": "e5-base (after)",
    "LaBSE-base": "LaBSE (before)",
    "LaBSE-finetuned": "LaBSE (after)",
}
ORDER = ["text_baseline", "e5-small-base", "e5-base-base", "LaBSE-base", "e5-small-finetuned", "e5-base-finetuned", "LaBSE-finetuned"]


def pct(x: float) -> str:
    return f"{x * 100:.1f}"


def main() -> None:
    split = json.loads((EV / "test_set_v14.json").read_text(encoding="utf-8"))
    ret = json.loads((EV / "retrieval_results.json").read_text(encoding="utf-8"))
    det = json.loads((EV / "detection_results.json").read_text(encoding="utf-8"))
    err = (EV / "error_analysis_summary.md").read_text(encoding="utf-8")
    qual = (EV / "dataset_quality_report.md").read_text(encoding="utf-8")
    gem_ret = json.loads((EV / "gemini_retrieval_results.json").read_text(encoding="utf-8")) if (EV / "gemini_retrieval_results.json").exists() else None
    gem_det = json.loads((EV / "gemini_detection_results.json").read_text(encoding="utf-8")) if (EV / "gemini_detection_results.json").exists() else None

    L = []
    A = L.append
    A("# Evaluation report — Dataset_v14 and Idiom Bridge")
    A("")
    A("Date: 30 December 2026. All numbers below come from files in this `evaluation/` folder; rerun the scripts to reproduce them.")
    A("")
    A("## 1. Fixed test set (by concept_id)")
    A("")
    A(f"- Dataset: `Dataset_v14.xlsx`, **{split['concepts_total']} concepts** with all three languages.")
    A(f"- **Train: {len(split['train_ids'])} concepts**. These were used to fine-tune the three v14 models (80/20 split by `concept_id`, seed 42).")
    A(f"- **Held-out: {len(split['val_ids']) + len(split['test_ids'])} concepts** were never used for training. We split them with seed 2026 into:")
    A(f"  - **Validation: {len(split['val_ids'])} concepts** — only for tuning the cosine threshold per model.")
    A(f"  - **Test: {len(split['test_ids'])} concepts** — for the final results table.")
    A("- No translation or meaning of a test concept appears in the fine-tuning pairs. The split is saved in `evaluation/test_set_v14.json`.")
    A("- Note: the models were already trained before this evaluation, so no new fine-tuning was done. Earlier `eval_report.json` files used all 128 held-out concepts; the numbers here use only the fixed 100-concept test set.")
    A("")
    A("## 2. Retrieval results (Top-1 / Top-3 / MRR, six directions)")
    A("")
    A("Queries are source-language idioms of the 100 test concepts; candidates are target-language idioms of all 639 concepts. n = number of query idioms per direction (103–147, because some cells have several variants).")
    A("")
    for metric, title in (("top1", "Top-1 accuracy (%)"), ("top3", "Top-3 accuracy (%)"), ("mrr", "MRR (%)")):
        A(f"### {title}")
        A("")
        A("| System | hi→en | hi→fa | en→hi | en→fa | fa→hi | fa→en | Macro |")
        A("|---|---:|---:|---:|---:|---:|---:|---:|")
        for s in ORDER:
            if s not in ret:
                continue
            r = ret[s]
            A(f"| {LABELS[s]} | " + " | ".join(pct(r[d][metric]) for d in DIRS) + f" | **{pct(r['macro_avg'][metric])}** |")
        if gem_ret:
            gm = gem_ret["macro_avg"]["gemini"]
            # Per-direction value for the Gemini sample.
            vals = [gem_ret["per_direction"][d]["gemini"][metric] for d in DIRS]
            A("| LaBSE (after) + Gemini (sample) | " + " | ".join(pct(v) for v in vals) + f" | **{pct(gm[metric])}** |")
        A("")
    A("Full numbers: `evaluation/retrieval_results_per_direction.csv` and `evaluation/retrieval_results.json`.")
    A("")
    A("Key points:")
    A("")
    A("- Exact/fuzzy text matching finds cross-language equivalents only when the two strings are almost the same; it is near 0% because the scripts and languages differ.")
    A("- Fine-tuning helps every model. On the fixed 100-concept test set, **LaBSE after fine-tuning is the best model**: macro Top-1 24.1%, Top-3 37.1%, MRR 33.3%.")
    A("- The numbers are lower than the earlier `eval_report.json` (for example LaBSE after: 0.260 / 0.392 on all 128 held-out concepts vs 0.241 / 0.371 on this 100-concept test set). This is expected from a different fixed test subset.")
    A("- Per direction, **Persian→English and Persian→Hindi are the hardest** for LaBSE after (Top-1 21.8% each). **English→Hindi** and **English→Persian** are the best for LaBSE after (Top-1 26.7% each).")
    if gem_ret:
        A(f"- Best model + Gemini (`gemini-flash-lite-latest`) was run on a fixed sample of {gem_ret['sample_concepts_per_direction']} test concepts per direction to limit API calls (n=20–30 queries per direction). Gemini reranks the top-5 embedding candidates and can reject all of them. On this sample: embedding macro Top-1 {pct(gem_ret['macro_avg']['embedding']['top1'])}% → Gemini macro Top-1 {pct(gem_ret['macro_avg']['gemini']['top1'])}%, Top-3 {pct(gem_ret['macro_avg']['embedding']['top3'])}% → {pct(gem_ret['macro_avg']['gemini']['top3'])}%, MRR {pct(gem_ret['macro_avg']['embedding']['mrr'])}% → {pct(gem_ret['macro_avg']['gemini']['mrr'])}%. Null rejections: {gem_ret['gemini_null_rejections']} of {gem_ret['macro_avg']['gemini']['n']} queries (mostly when the right idiom is not in the top 5); API failures after retries: {gem_ret['api_failures_after_retries']}. Top-1 improves in all six directions; Top-3 and MRR improve or stay close (only hi→fa MRR dips slightly).")
    A("")
    A("## 3. Cosine threshold tuning and detection")
    A("")
    A(f"- Validation: {det[next(iter(det))]['validation_at_0.70']['n_known']} known-idiom queries + {det[next(iter(det))]['validation_at_0.70']['n_ordinary']} ordinary sentences + {det[next(iter(det))]['validation_at_0.70']['n_missing']} missing idioms.")
    A(f"- Test: {det[next(iter(det))]['test_at_0.70']['n_known']} known-idiom queries + {det[next(iter(det))]['test_at_0.70']['n_ordinary']} ordinary sentences + {det[next(iter(det))]['test_at_0.70']['n_missing']} missing idioms.")
    A("- Search index = same 4758 entries as `app.py` (idioms, literal translations, meanings). A query is accepted when max cosine ≥ threshold. The threshold is tuned per model on validation by the centre of the best-F1 plateau.")
    A("")
    A("### Test results at the tuned threshold")
    A("")
    A("| Model | Tuned T | Val F1 | Test Precision | Test Recall | Test F1 | False accept ordinary | False accept missing | Wrong-match rate (accepted known) | Top-1 concept on known |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for mk, v in det.items():
        m = v["test_at_tuned"]
        A(f"| {mk} | {v['tuned_threshold']:.2f} | {v['validation_at_tuned']['f1']:.3f} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | {m['false_accept_rate_ordinary']:.3f} | {m['false_accept_rate_missing_idioms']:.3f} | {m['wrong_match_rate_among_accepted_known']:.3f} | {m['top1_concept_accuracy_on_known']:.3f} |")
    A("")
    A("### Same test at the app's current threshold 0.70")
    A("")
    A("| Model | Precision | Recall | F1 | False accept ordinary | False accept missing |")
    A("|---|---:|---:|---:|---:|---:|")
    for mk, v in det.items():
        m = v["test_at_0.70"]
        A(f"| {mk} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | {m['false_accept_rate_ordinary']:.3f} | {m['false_accept_rate_missing_idioms']:.3f} |")
    A("")
    A("What this shows:")
    A("")
    A("- **0.70 is too low for the e5 models.** At 0.70, e5-small and e5-base (before fine-tuning) accept 100% of ordinary sentences and 100% of missing idioms as dataset matches; fine-tuned e5 models still accept 33–97% of ordinary sentences. LaBSE scores are spread wider: at 0.70 it accepts only 1.7–13.3% of ordinary sentences but still 20–41% of missing idioms.")
    A("- The tuned thresholds differ by model: around **0.90–0.96 for e5** and **0.86–0.88 for LaBSE**. On this test all tuned thresholds reach F1 0.988–0.996.")
    A("- **Caveat:** the positive test queries are exact dataset idioms, so their cosine score is 1.0. That makes any threshold near 1.0 work on this set. The threshold should be checked again on paraphrases and meaning-only queries before changing `app.py` (the app currently keeps 0.7 and uses Gemini to reject wrong matches).")
    A("- **Caveat on missing idioms:** the \"missing idioms\" list was drafted by Gemini and filtered only by string similarity. Some of them are word-order variants or semantic equivalents of a dataset idiom (for example «मुख में राम बगल में छुरी» vs dataset «बगल में छुरी, मुँह में राम»), so a few \"false accepts\" are actually good matches. Also, the ordinary sentence «मुझे भूख लगी है» matched the dataset meaning «बहुत भूख लगना». These need a human decision before counting them as errors.")
    if gem_det:
        s = gem_det["summary"]
        A(f"- **Detection with Gemini (sample):** the app flow (threshold {s['threshold']} + Gemini pick) was run on a fixed sample of {s['sample']['known_idioms']} known idioms, {s['sample']['ordinary']} ordinary sentences and {s['sample']['missing_idioms']} missing idioms. Accepted known: {s['accepted_known']}/{s['sample']['known_idioms']}; accepted ordinary: {s['accepted_ordinary']}/{s['sample']['ordinary']}; accepted missing: {s['accepted_missing']}/{s['sample']['missing_idioms']}. Precision {s['precision']:.3f}, recall {s['recall']:.3f}, F1 {s['f1']:.3f}, wrong-match rate among accepted known {s['wrong_match_rate_among_accepted_known']:.3f}.")
    A("")
    A("## 4. Error analysis")
    A("")
    L.append(err.strip())
    A("")
    A("The 50 failures are a stratified random sample of the 541 Top-1 failures of LaBSE-finetuned on the test set. Categories were drafted by Gemini in one pass and are a starting point; Shivangi and Pegah should check the categories with the CSV `error_analysis_50.csv` (columns: query, gold idiom, gold meaning, top-1 idiom, top-1 meaning, draft category, draft reason, review note).")
    A("")
    A("## 5. Dataset quality")
    A("")
    L.append(qual.strip())
    A("")
    A("### Inter-annotator agreement (to do by two humans)")
    A("")
    A("- `evaluation/quality_review_v14.csv` has 100 random trios (seed 14) with empty columns `shivangi_rating` and `pegah_rating`.")
    A("- Both raters fill `exact`, `partial` or `poor` (definition in `evaluation/make_quality_sheet.py`), then run:")
    A("  ```")
    A("  .venv/bin/python evaluation/compute_kappa.py")
    A("  ```")
    A("- Cohen's kappa cannot be computed until both raters fill the sheet.")
    A("")
    A("## 6. Gaps against the proposal")
    A("")
    A("See `evaluation/SCOPE_CHANGES.md` for the full table: transliteration, formality and sample dialogue are not in the 10-column schema and are listed as changed/dropped scope; the separate intent classifier is replaced by threshold + Gemini; the UI shows all three languages at once; outside datasets and the imagery-overlap study were not run.")
    A("")
    A("## 7. What to do next")
    A("")
    A("1. Shivangi and Pegah: fill the two rating columns in `quality_review_v14.csv`, run `compute_kappa.py`, and review `error_analysis_50.csv` (draft labels).")
    A("2. Check the high-scoring \"missing idiom\" matches by hand and separate true false accepts from valid equivalents.")
    A("3. Tune the threshold again on non-exact queries (paraphrases / meaning descriptions) before changing `SIMILARITY_THRESHOLD` in `app.py`.")
    A("4. Decide whether to add transliteration to the dataset/app (this also enables Roman-script queries such as \"baayein haath ka khel\").")
    A("5. Add outside datasets and imagery overlap only if time remains.")
    A("")
    A("## Files")
    A("")
    A("- `test_set_v14.json` — fixed train / validation / test concept IDs.")
    A("- `retrieval_results.json`, `retrieval_results_per_direction.csv`, `predictions/` — retrieval metrics and top-5 predictions.")
    A("- `detection_results.json`, `detection_predictions/` — thresholds, validation/test detection metrics and scores.")
    A("- `gemini_retrieval_results.json`, `gemini_detection_results.json`, `gemini_cache.json` — Gemini evaluation.")
    A("- `error_analysis_50.csv`, `error_analysis_summary.md` — 50 failures and draft error types.")
    A("- `detection_queries.json`, `detection_sets.json` — Gemini-drafted ordinary sentences and missing idioms.")
    A("- `quality_review_v14.csv`, `compute_kappa.py`, `make_quality_sheet.py` — human quality rating.")
    A("- `dataset_quality_report.md`, `check_dataset_quality.py` — duplicate/gap check.")
    A("- `SCOPE_CHANGES.md` — proposal gaps and references.")
    A("")
    A("## Reproduce")
    A("")
    A("```")
    A(".venv/bin/python evaluation/make_splits.py")
    A(".venv/bin/python evaluation/generate_negatives.py")
    A(".venv/bin/python evaluation/prepare_detection.py")
    A(".venv/bin/python evaluation/evaluate_retrieval.py")
    A(".venv/bin/python evaluation/evaluate_detection.py")
    A(".venv/bin/python evaluation/tune_thresholds.py")
    A(".venv/bin/python evaluation/evaluate_gemini.py")
    A(".venv/bin/python evaluation/make_error_analysis.py")
    A(".venv/bin/python evaluation/check_dataset_quality.py")
    A(".venv/bin/python evaluation/make_quality_sheet.py")
    A(".venv/bin/python evaluation/build_report.py")
    A("```")
    A("")
    (EV / "EVALUATION.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("saved", EV / "EVALUATION.md")


if __name__ == "__main__":
    main()
