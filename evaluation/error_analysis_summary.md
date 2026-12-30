# Error analysis (draft, 50 failures of LaBSE-finetuned)

Failures were sampled from the 100-concept v14 test set (639 concepts total).
Categories were drafted with Gemini and must be checked by two speakers of the languages.

| Error type | Count | Share |
|---|---:|---:|
| literal_reading | 2 | 4% |
| opposite_sentiment | 3 | 6% |
| near_synonym | 24 | 48% |
| no_real_equivalent | 18 | 36% |
| multi_variant_or_typo | 3 | 6% |
| other | 0 | 0% |

Full list with queries, gold idioms, top-1 predictions and notes: `error_analysis_50.csv`.
