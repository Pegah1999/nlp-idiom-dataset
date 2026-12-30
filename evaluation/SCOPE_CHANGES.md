# Changes in scope from the Project Proposal

The proposal describes a chatbot with a JSON record per *language*, including
fields that are not in the Dataset_v14.xlsx schema. This file records the
differences so the report can explain them.

| Proposal item | In Dataset_v14 / app now | Status |
|---|---|---|
| `transliteration` (Roman spelling, e.g. "baayein haath ka khel") | No column. The app asks for native script. | Changed in scope. Search works only in Hindi, English or Persian script. |
| `formality` (formal/informal) | No column. `Sentiment` and `context_of_use` exist. | Dropped from scope for now. |
| `sample_dialogue` (two-line pragmatic example) | No column. The app shows idiom, literal translation, meaning, sentiment and context of use. | Dropped from scope for now. |
| Separate idiom-detection classifier | No classifier. The app uses exact text match, then cosine similarity (threshold) and Gemini check/suggest. | Replaced by threshold + Gemini detection check, evaluated in `evaluation/detection_results.json`. |
| Requested target language | The result card shows all three languages at once, not one chosen target. | Simplified in the UI. |
| Modular support for more languages | Code is tied to Hindi, English and Persian fields. | Future work. |

## Not done (extra suggestions)

- Imagery-overlap study (same image across languages) was not run.
- Outside datasets (PersianIdioms ~2,200 entries, Mediom ~3,533 idioms) were not downloaded or checked for licence and overlap.
- The dataset's own `Review` sheet still has 41 open notes and `Possible_duplicates` has 14 pairs; see `dataset_quality_report.md`.

## References to cite

- IdioLink: Retrieving Meaning Beyond Words Across Idiomatic and Literal Expressions (EMNLP 2026; arXiv:2605.22247): https://arxiv.org/abs/2605.22247 — idiom-to-meaning retrieval benchmark with 24 embedding models. It is close to our matching task.
- Donthi et al. (2025), Improving LLM Abilities in Idiomatic Translation, LoResLM 2025: https://aclanthology.org/2025.loreslm-1.13/ — the SIA + LIA paper that our app follows. The arXiv link https://arxiv.org/abs/2407.03518 is the v4 preprint of the same paper (same title and authors), so cite the ACL version only, not both.
