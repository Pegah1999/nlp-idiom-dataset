# Evaluation report — Dataset_v14 and Idiom Bridge

Date: 30 December 2026. All numbers below come from files in this `evaluation/` folder; rerun the scripts to reproduce them.

## 1. Fixed test set (by concept_id)

- Dataset: `Dataset_v14.xlsx`, **639 concepts** with all three languages.
- **Train: 511 concepts**. These were used to fine-tune the three v14 models (80/20 split by `concept_id`, seed 42).
- **Held-out: 128 concepts** were never used for training. We split them with seed 2026 into:
  - **Validation: 28 concepts** — only for tuning the cosine threshold per model.
  - **Test: 100 concepts** — for the final results table.
- No translation or meaning of a test concept appears in the fine-tuning pairs. The split is saved in `evaluation/test_set_v14.json`.
- Note: the models were already trained before this evaluation, so no new fine-tuning was done. Earlier `eval_report.json` files used all 128 held-out concepts; the numbers here use only the fixed 100-concept test set.

## 2. Retrieval results (Top-1 / Top-3 / MRR, six directions)

Queries are source-language idioms of the 100 test concepts; candidates are target-language idioms of all 639 concepts. n = number of query idioms per direction (103–147, because some cells have several variants).

### Top-1 accuracy (%)

| System | hi→en | hi→fa | en→hi | en→fa | fa→hi | fa→en | Macro |
|---|---:|---:|---:|---:|---:|---:|---:|
| Exact + fuzzy text | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | **0.0** |
| e5-small (before) | 12.6 | 12.6 | 20.9 | 10.5 | 13.6 | 8.8 | **13.2** |
| e5-base (before) | 15.5 | 8.7 | 23.8 | 12.4 | 15.0 | 10.9 | **14.4** |
| LaBSE (before) | 20.4 | 23.3 | 20.9 | 20.0 | 19.1 | 17.7 | **20.2** |
| e5-small (after) | 14.6 | 16.5 | 22.9 | 17.1 | 12.9 | 9.5 | **15.6** |
| e5-base (after) | 18.4 | 19.4 | 20.0 | 22.9 | 13.6 | 12.9 | **17.9** |
| LaBSE (after) | 24.3 | 23.3 | 26.7 | 26.7 | 21.8 | 21.8 | **24.1** |
| LaBSE (after) + Gemini (sample) | 30.0 | 28.6 | 45.0 | 52.4 | 43.3 | 48.0 | **41.6** |

### Top-3 accuracy (%)

| System | hi→en | hi→fa | en→hi | en→fa | fa→hi | fa→en | Macro |
|---|---:|---:|---:|---:|---:|---:|---:|
| Exact + fuzzy text | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | **0.0** |
| e5-small (before) | 23.3 | 20.4 | 24.8 | 15.2 | 19.7 | 15.0 | **19.7** |
| e5-base (before) | 25.2 | 14.6 | 30.5 | 20.9 | 25.9 | 14.3 | **21.9** |
| LaBSE (before) | 31.1 | 34.9 | 34.3 | 30.5 | 31.3 | 23.1 | **30.9** |
| e5-small (after) | 25.2 | 30.1 | 29.5 | 23.8 | 19.1 | 19.1 | **24.5** |
| e5-base (after) | 30.1 | 35.9 | 33.3 | 32.4 | 25.2 | 21.8 | **29.8** |
| LaBSE (after) | 34.0 | 41.8 | 39.1 | 39.1 | 37.4 | 31.3 | **37.1** |
| LaBSE (after) + Gemini (sample) | 30.0 | 28.6 | 50.0 | 52.4 | 43.3 | 52.0 | **43.1** |

### MRR (%)

| System | hi→en | hi→fa | en→hi | en→fa | fa→hi | fa→en | Macro |
|---|---:|---:|---:|---:|---:|---:|---:|
| Exact + fuzzy text | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | **0.1** |
| e5-small (before) | 20.7 | 18.6 | 25.6 | 16.1 | 19.6 | 13.9 | **19.1** |
| e5-base (before) | 22.9 | 14.3 | 28.9 | 19.8 | 22.7 | 16.3 | **20.8** |
| LaBSE (before) | 27.7 | 32.1 | 29.9 | 27.9 | 28.1 | 22.9 | **28.1** |
| e5-small (after) | 22.3 | 25.9 | 28.3 | 23.7 | 19.6 | 17.0 | **22.8** |
| e5-base (after) | 27.5 | 29.7 | 29.0 | 29.1 | 22.7 | 20.7 | **26.5** |
| LaBSE (after) | 32.6 | 35.3 | 35.4 | 34.9 | 32.6 | 28.8 | **33.3** |
| LaBSE (after) + Gemini (sample) | 30.0 | 29.2 | 48.7 | 52.4 | 43.9 | 50.3 | **42.8** |

Full numbers: `evaluation/retrieval_results_per_direction.csv` and `evaluation/retrieval_results.json`.

Key points:

- Exact/fuzzy text matching finds cross-language equivalents only when the two strings are almost the same; it is near 0% because the scripts and languages differ.
- Fine-tuning helps every model. On the fixed 100-concept test set, **LaBSE after fine-tuning is the best model**: macro Top-1 24.1%, Top-3 37.1%, MRR 33.3%.
- The numbers are lower than the earlier `eval_report.json` (for example LaBSE after: 0.260 / 0.392 on all 128 held-out concepts vs 0.241 / 0.371 on this 100-concept test set). This is expected from a different fixed test subset.
- Per direction, **Persian→English and Persian→Hindi are the hardest** for LaBSE after (Top-1 21.8% each). **English→Hindi** and **English→Persian** are the best for LaBSE after (Top-1 26.7% each).
- Best model + Gemini (`gemini-flash-lite-latest`) was run on a fixed sample of 20 test concepts per direction to limit API calls (n=20–30 queries per direction). Gemini reranks the top-5 embedding candidates and can reject all of them. On this sample: embedding macro Top-1 27.7% → Gemini macro Top-1 41.6%, Top-3 39.4% → 43.1%, MRR 35.8% → 42.8%. Null rejections: 68 of 137 queries (mostly when the right idiom is not in the top 5); API failures after retries: 0. Top-1 improves in all six directions; Top-3 and MRR improve or stay close (only hi→fa MRR dips slightly).

## 3. Cosine threshold tuning and detection

- Validation: 84 known-idiom queries + 30 ordinary sentences + 15 missing idioms.
- Test: 120 known-idiom queries + 60 ordinary sentences + 44 missing idioms.
- Search index = same 4758 entries as `app.py` (idioms, literal translations, meanings). A query is accepted when max cosine ≥ threshold. The threshold is tuned per model on validation by the centre of the best-F1 plateau.

### Test results at the tuned threshold

| Model | Tuned T | Val F1 | Test Precision | Test Recall | Test F1 | False accept ordinary | False accept missing | Wrong-match rate (accepted known) | Top-1 concept on known |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| e5-small-base | 0.96 | 1.000 | 0.984 | 1.000 | 0.992 | 0.000 | 0.045 | 0.008 | 0.992 |
| e5-small-finetuned | 0.92 | 1.000 | 0.976 | 1.000 | 0.988 | 0.017 | 0.045 | 0.008 | 0.992 |
| e5-base-base | 0.96 | 1.000 | 0.976 | 1.000 | 0.988 | 0.000 | 0.068 | 0.008 | 0.992 |
| e5-base-finetuned | 0.90 | 1.000 | 0.984 | 1.000 | 0.992 | 0.000 | 0.045 | 0.008 | 0.992 |
| LaBSE-base | 0.86 | 1.000 | 0.992 | 1.000 | 0.996 | 0.000 | 0.023 | 0.008 | 0.992 |
| LaBSE-finetuned | 0.88 | 1.000 | 0.992 | 1.000 | 0.996 | 0.000 | 0.023 | 0.008 | 0.992 |

### Same test at the app's current threshold 0.70

| Model | Precision | Recall | F1 | False accept ordinary | False accept missing |
|---|---:|---:|---:|---:|---:|
| e5-small-base | 0.536 | 1.000 | 0.698 | 1.000 | 1.000 |
| e5-small-finetuned | 0.540 | 1.000 | 0.702 | 0.967 | 1.000 |
| e5-base-base | 0.536 | 1.000 | 0.698 | 1.000 | 1.000 |
| e5-base-finetuned | 0.755 | 1.000 | 0.860 | 0.333 | 0.432 |
| LaBSE-base | 0.923 | 1.000 | 0.960 | 0.017 | 0.204 |
| LaBSE-finetuned | 0.822 | 1.000 | 0.902 | 0.133 | 0.409 |

What this shows:

- **0.70 is too low for the e5 models.** At 0.70, e5-small and e5-base (before fine-tuning) accept 100% of ordinary sentences and 100% of missing idioms as dataset matches; fine-tuned e5 models still accept 33–97% of ordinary sentences. LaBSE scores are spread wider: at 0.70 it accepts only 1.7–13.3% of ordinary sentences but still 20–41% of missing idioms.
- The tuned thresholds differ by model: around **0.90–0.96 for e5** and **0.86–0.88 for LaBSE**. On this test all tuned thresholds reach F1 0.988–0.996.
- **Caveat:** the positive test queries are exact dataset idioms, so their cosine score is 1.0. That makes any threshold near 1.0 work on this set. The threshold should be checked again on paraphrases and meaning-only queries before changing `app.py` (the app currently keeps 0.7 and uses Gemini to reject wrong matches).
- **Caveat on missing idioms:** the "missing idioms" list was drafted by Gemini and filtered only by string similarity. Some of them are word-order variants or semantic equivalents of a dataset idiom (for example «मुख में राम बगल में छुरी» vs dataset «बगल में छुरी, मुँह में राम»), so a few "false accepts" are actually good matches. Also, the ordinary sentence «मुझे भूख लगी है» matched the dataset meaning «बहुत भूख लगना». These need a human decision before counting them as errors.
- **Detection with Gemini (sample):** the app flow (threshold 0.88 + Gemini pick) was run on a fixed sample of 30 known idioms, 15 ordinary sentences and 15 missing idioms. Accepted known: 29/30; accepted ordinary: 0/15; accepted missing: 0/15. Precision 1.000, recall 0.967, F1 0.983, wrong-match rate among accepted known 0.000.

## 4. Error analysis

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

The 50 failures are a stratified random sample of the 541 Top-1 failures of LaBSE-finetuned on the test set. Categories were drafted by Gemini in one pass and are a starting point; Shivangi and Pegah should check the categories with the CSV `error_analysis_50.csv` (columns: query, gold idiom, gold meaning, top-1 idiom, top-1 meaning, draft category, draft reason, review note).

## 5. Dataset quality

# Dataset quality check — Dataset_v14.xlsx

- Sheet1 data rows: **639**
- Blank cells in the 10 main columns: **0**
- Sheets: Sheet1, Review, Possible_duplicates, New_idioms_index

## Exact duplicate values in one column

- **English**: 18 repeated value(s)
  - rows [21, 286]: To blow one's own trumpet
  - rows [23, 272]: To call a spade a spade
  - rows [46, 573]: To shout from the rooftops
  - rows [53, 457]: A wolf in sheep's clothing
  - rows [75, 584]: Set in stone
  - rows [79, 587]: To walk on eggshells
  - rows [164, 325]: To go cap in hand
  - rows [267, 432]: A bitter pill to swallow
  - rows [268, 320]: To pull a fast one
  - rows [289, 466, 583]: To drag someone's name through the mud
  - rows [297, 620]: To break the ice
  - rows [305, 593]: To let the cat out of the bag
  - rows [395, 551]: To throw a wrench in the works
  - rows [399, 564]: To put one's life on the line
  - rows [400, 516]: To ask for trouble
  - rows [415, 636]: Every cloud has a silver lining
  - rows [483, 550]: All bark and no bite
  - rows [503, 517]: To kill two birds with one stone
- **Literal translation**: 2 repeated value(s)
  - rows [117, 359]: To turn the face away
  - rows [184, 188]: To break the heart
- **English meaning**: 2 repeated value(s)
  - rows [179, 513]: to become extremely angry
  - rows [219, 247]: to start something that will grow later
- **Persian meaning**: 1 repeated value(s)
  - rows [179, 513]: به شدت عصبانی شدن

## Duplicate normalized English idioms

- rows [21, 286]
- rows [23, 272]
- rows [46, 573]
- rows [53, 457]
- rows [75, 584]
- rows [79, 587]
- rows [164, 325]
- rows [267, 432]
- rows [268, 320]
- rows [289, 466, 583]
- rows [297, 620]
- rows [305, 593]
- rows [395, 551]
- rows [399, 564]
- rows [400, 516]
- rows [415, 636]
- rows [483, 550]
- rows [503, 517]

## Sheet `Possible_duplicates`: 14 row(s)

Possible duplicate pairs listed by the authors (row A / row B):
- rows 12 and 500: जैसी करनी वैसी भरनी / Like produces like | As you do, so you pay  ||  जैसी करनी, वैसी भरनी / What goes around comes around
- rows 27 and 524: घी के दिये जलाना / To celebrate with great joy  ||  घी के दीये जलाना / To celebrate with great fanfare
- rows 35 and 535: ऊँगली पर नचाना / To twist someone round one's finger  ||  उँगली पर नचाना / To wrap someone around one's little finger
- rows 45 and 540: जले पर नमक छिड़कना / To rub salt in the wound  ||  कटे पर नमक छिड़कना / To add insult to injury
- rows 46 and 571: डंका बजाना / To proclaim far and wide  ||  डंका बजना / To have widespread fame
- rows 48 and 529: दाल में कुछ काला है / There is something fishy here  ||  दाल में कुछ काला होना / Something smells fishy
- rows 69 and 566: टका सा जवाब देना / To answer back sharply  ||  टके सा जवाब देना / To give a flat refusal
- rows 75 and 584: पत्थर पर लकीर / A rule that will never change  ||  पत्थर की लकीर / Set in stone
- rows 79 and 587: फूँक-फूँक कर पैर रखना / To tread with great care  ||  फूँक-फूँक कर कदम रखना / To walk on eggshells
- rows 99 and 543: कुएँ का मेढक / To see only one's own small world  ||  कुएँ का मेंढक / A frog in a well
- rows 101 and 504: अब पछताए होत क्या, जब चिड़ियाँ चुग गईं खेत / Too late to lock the stable door  ||  अब पछताए होत क्या जब चिड़िया चुग गई खेत / It's no use crying over spilled milk
- rows 165 and 546: खून का प्यासा / Thirsty for blood  ||  ख़ून का प्यासा होना / Out for someone's blood
- rows 477 and 522: बिना बुलाए आना / To come uninvited  ||  बिन बुलाए मेहमान / An uninvited guest
- rows 503 and 517: एक तीर से दो शिकार करना / two birds with one stone  ||  एक पंथ दो काज / To kill two birds with one stone

## Sheet `Review`: 41 row(s)

Open review notes listed by the authors (row, language, issue, suggested fix):
- row 5 (Persian, concept_004): Not a recognised idiom -> suggested: کوه کندن
- row 23 (English, concept_022): “Call a spade a spade” means speak plainly, not separate truth from falsehood -> suggested: To separate fact from fiction
- row 46 (Persian, concept_045): Past-tense sentence, not the infinitive form -> suggested: بر سر زبان‌ها انداختن
- row 50 (English, concept_049): Meaning is to undo effort, not ruin a person -> suggested: To undo all the good work
- row 60 (Persian, concept_059): Explanatory note inside the idiom cell -> suggested: آزمون آتش
- row 68 (Persian, concept_067): Past-tense form -> suggested: نفس راحتی کشیدن
- row 72 (Persian, concept_071): Means to threaten, not to dominate -> suggested: حرف اول را زدن
- row 87 (Persian, concept_087): Wrong concept: these are “iron cuts iron” sayings (see row 85) -> suggested: مثل باد رفتن
- row 89 (English, concept_089): Hindi means give and take; English means easy come, easy go -> suggested: Give and take
- row 89 (Persian, concept_089): Same mismatch as the English -> suggested: از هر دست بدهی از همان دست می‌گیری
- row 141 (Persian, concept_142): Means to take a plunge, not to brace for a blow -> suggested: دل قوی داشتن
- row 156 (Persian, concept_157): Means to feel pity -> suggested: دل‌خون بودن
- row 166 (Persian, concept_167): Means “in an instant” -> suggested: با نگاه حرف زدن
- row 175 (Persian, concept_176): Does not mean restraining a desire -> suggested: پا روی دل خود گذاشتن
- row 177 (English, concept_178): Hindi means to panic, not to be exhausted -> suggested: To go to pieces
- row 177 (Persian, concept_178): Should express panic -> suggested: دست و پای خود را گم کردن
- row 180 (English, concept_181): “Catch one’s breath” means to rest -> suggested: To have one’s heart in one’s mouth
- row 181 (Persian, concept_182): Means “was destined to survive”: the opposite -> suggested: نفس‌های آخر را کشیدن
- row 245 (Persian, concept_247): Means “you get what you pay for” -> suggested: دسترنج خود را دیدن
- row 262 (Persian, concept_264): Means to be childless -> suggested: اجاق خاموش بودن
- row 265 (Persian, concept_267): Slang for being in prison -> suggested: جان کندن
- row 284 (Persian, concept_286): Praises concise speech, not silence -> suggested: اگر گفتن نقره است، خاموشی طلاست
- row 296 (Persian, concept_298): Means playing cat and mouse -> suggested: بهانه تراشیدن
- row 304 (Persian, concept_306): Means to speak fluently -> suggested: مُقُر آمدن
- row 322 (Hindi, concept_324): Words missing from the idiom -> suggested: नाम पर बट्टा लगना
- row 340 (Persian, concept_343): Means “to be quits” -> suggested: حساب‌پاک بودن
- row 354 (Hindi, concept_357): Ungrammatical -> suggested: दोस्ती निभाना
- row 355 (Hindi, concept_358): Typo: दुश्मी -> suggested: दुश्मनी मोल लेना
- row 382 (Persian, concept_387): Opposite meaning: it says to sour relations between two people -> suggested: همه را با خود همراه کردن
- row 386 (Hindi, concept_391): Usual form is different -> suggested: बुढ़ापे की लाठी
- row 437 (Persian, concept_444): Means keeping up with the Joneses -> suggested: ترس از حرف مردم
- row 454 (Persian, concept_462): Second saying is unrelated to the concept -> suggested: Delete “خر ما از کرّگی دم نداشت”
- row 461 (Persian, concept_469): “Elephant and teacup” is about a size mismatch -> suggested: ریسمان را مار پنداشتن
- row 467 (Persian, concept_475): Means to give up writing -> suggested: شاهکار آفریدن
- row 491 (English, concept_499): Hindi means to give someone a rough time -> suggested: To give someone a rough time
- row 497 (English, concept_505): Hindi means to discard someone -> suggested: To cast someone aside
- row 500 (Persian, concept_508): Typo: توف should be تف -> suggested: مثل تف سر بالا است
- row 512 (English, concept_523): “I miss you” is not the meaning of the Hindi -> suggested: To wait until one’s eyes grow weary
- row 512 (Persian, concept_523): Should express long waiting -> suggested: چشم به در خشک شدن
- row 516 (Persian, concept_530): Not a recognised idiom -> suggested: با دم شیر بازی کردن
- row 539 (Persian, concept_560): Garbled saying -> suggested: آب که از سر گذشت، چه یک وجب چه صد وجب

## Review fixes status

- Review notes whose suggested text matches Sheet1: **0**
- Review notes still open (suggested text not in Sheet1): **41**

### Inter-annotator agreement (to do by two humans)

- `evaluation/quality_review_v14.csv` has 100 random trios (seed 14) with empty columns `shivangi_rating` and `pegah_rating`.
- Both raters fill `exact`, `partial` or `poor` (definition in `evaluation/make_quality_sheet.py`), then run:
  ```
  .venv/bin/python evaluation/compute_kappa.py
  ```
- Cohen's kappa cannot be computed until both raters fill the sheet.

## 6. Gaps against the proposal

See `evaluation/SCOPE_CHANGES.md` for the full table: transliteration, formality and sample dialogue are not in the 10-column schema and are listed as changed/dropped scope; the separate intent classifier is replaced by threshold + Gemini; the UI shows all three languages at once; outside datasets and the imagery-overlap study were not run.

## 7. What to do next

1. Shivangi and Pegah: fill the two rating columns in `quality_review_v14.csv`, run `compute_kappa.py`, and review `error_analysis_50.csv` (draft labels).
2. Check the high-scoring "missing idiom" matches by hand and separate true false accepts from valid equivalents.
3. Tune the threshold again on non-exact queries (paraphrases / meaning descriptions) before changing `SIMILARITY_THRESHOLD` in `app.py`.
4. Decide whether to add transliteration to the dataset/app (this also enables Roman-script queries such as "baayein haath ka khel").
5. Add outside datasets and imagery overlap only if time remains.

## Files

- `test_set_v14.json` — fixed train / validation / test concept IDs.
- `retrieval_results.json`, `retrieval_results_per_direction.csv`, `predictions/` — retrieval metrics and top-5 predictions.
- `detection_results.json`, `detection_predictions/` — thresholds, validation/test detection metrics and scores.
- `gemini_retrieval_results.json`, `gemini_detection_results.json`, `gemini_cache.json` — Gemini evaluation.
- `error_analysis_50.csv`, `error_analysis_summary.md` — 50 failures and draft error types.
- `detection_queries.json`, `detection_sets.json` — Gemini-drafted ordinary sentences and missing idioms.
- `quality_review_v14.csv`, `compute_kappa.py`, `make_quality_sheet.py` — human quality rating.
- `dataset_quality_report.md`, `check_dataset_quality.py` — duplicate/gap check.
- `SCOPE_CHANGES.md` — proposal gaps and references.

## Reproduce

```
.venv/bin/python evaluation/make_splits.py
.venv/bin/python evaluation/generate_negatives.py
.venv/bin/python evaluation/prepare_detection.py
.venv/bin/python evaluation/evaluate_retrieval.py
.venv/bin/python evaluation/evaluate_detection.py
.venv/bin/python evaluation/tune_thresholds.py
.venv/bin/python evaluation/evaluate_gemini.py
.venv/bin/python evaluation/make_error_analysis.py
.venv/bin/python evaluation/check_dataset_quality.py
.venv/bin/python evaluation/make_quality_sheet.py
.venv/bin/python evaluation/build_report.py
```

