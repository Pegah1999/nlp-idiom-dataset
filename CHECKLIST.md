# Dataset review checklist

Use this list before you merge a new dataset file or a pull request.

## 0. Automatic check (runs on every push and pull request)

The file `validate_dataset.py` checks `Dataset_v13.xlsx` and `Dataset_v13.json`. The GitHub Action `.github/workflows/validate-dataset.yml` runs it on every push and every pull request. The check fails when a rule below is broken:

- Sheet name is `Sheet1`. Row 1 has these 10 headers in order: `Hindi`, `English`, `Persian`, `Literal translation`, `Sentiment`, `concept_id`, `context_of_use`, `Hindi meaning`, `English meaning`, `Persian meaning`.
- No blank row.
- No blank cell in the 10 columns. Every row must have Hindi, English, Persian, a literal translation, a sentiment, a `concept_id`, `context_of_use`, and a meaning in Hindi, English and Persian.
- A meaning is one short phrase for the sense of the idiom. It is not a word-by-word repeat of the literal translation. It uses no `|` or `/`. `Hindi meaning` has Devanagari letters, `English meaning` has Latin letters, `Persian meaning` has Persian letters.
- The meanings in the v13 files are model drafts. Spot-check 5 rows in each language before you trust them.
- More than one meaning in one cell is allowed. Write the idioms in the same cell. Separate them with `|` or `/`. No empty part: no `A |`, `| B`, or `A || B`.
- `Sentiment` is `positive`, `negative` or `neutral`.
- `concept_id` looks like `concept_001` and is used by only one row of the Excel file.
- Hindi has Devanagari letters. Persian has Persian letters. English has Latin letters.
- No junk values: `nbsp`, `?`, `n/a`, `na`, `skip`, `none`, `null`.
- No duplicate row (same Hindi and same English).
- In `Dataset_v13.json`: each entry has all 10 keys: `concept_id`, `language`, `text_original`, `literal_translation_en`, `sentiment`, `context_of_use`, `figurative_meaning_hi`, `figurative_meaning_en`, `figurative_meaning_fa`, `equivalents`. `language` is `hindi`, `english` or `persian`. `equivalents` has the other two languages, each a non-empty list with no blank items. No duplicate entry.
- The JSON and the Excel file agree for each `concept_id`: the same idioms in each language, and the same sentiment, literal translation, `context_of_use` and the three meanings.

Warnings do not stop the push. They ask for a look:

- Extra space at the start or end of a cell, or a line break or tab in a cell.
- The same idiom in one language is in two rows. This can be on purpose (two meanings). Check it.

Run the check yourself before you push:

```
python3 validate_dataset.py
```

## 1. File and format

- [ ] The file opens in Excel. It has a sheet named `Sheet1`. Other sheets for review are allowed.
- [ ] Row 1 has the 10 headers named in section 0 (v13 files) or the old 5 headers: `Hindi`, `English`, `Persian`, `Literal translation`, `Sentiment`.
- [ ] Font is Arial. Row 1 height is 24.
- [ ] Column widths match `Dataset.xlsx` (A 35.75, B 28.88, C 39.63, D 23.75, H 50, I 45, J 50).
- [ ] No merged cells, no autofilter.

## 2. Rows and text

- [ ] Count the data rows. Write the number in the PR or commit message.
- [ ] No fully blank rows.
- [ ] No blank cells in the 10 columns (v13 files).
- [ ] Each row has a meaning in Hindi, English and Persian. Check that each meaning matches the idiom and is not only the literal translation.
- [ ] No duplicate rows (same Hindi and same English).
- [ ] Hindi cells use Devanagari script. Persian cells use Persian script.
- [ ] No junk values: `nbsp`, `?`, `n/a`, `skip`.
- [ ] Sentiment is `positive`, `negative`, `neutral`, or blank (old 5-column files only).
- [ ] Rows with Hindi and English also have a literal translation and a sentiment.
- [ ] Multi-idiom cells (with `|` or `/`) are intentional and listed in the PR. No empty part between the separators.
- [ ] If `Dataset_v13.json` changes, it still matches the Excel file (the automatic check tests this).

## 3. Compare with the last version

- [ ] No Persian value from `Dataset_v2.xlsx` is lost.
- [ ] List the new rows.
- [ ] List the removed rows. Check that the content is still in the file under a new Hindi key or a merged row.
- [ ] List the changed cells (Persian, English, literal, sentiment).
- [ ] Check that English and literal translation still match the Hindi idiom. A renamed Hindi key can break the match.

## 4. Before merge

- [ ] The pull request is open and mergeable.
- [ ] Read the PR description.
- [ ] If TSV parts changed, rebuild and check: `cd Dataset_v2 && python3 build_v2.py`.
- [ ] Write down the open issues in the PR or in the review comment.

## 5. After merge

- [ ] Pull `main` to your local folder: `git pull`.
- [ ] Open the new file. Spot-check 5 rows against sources.
- [ ] Check the new file on GitHub with the public link.
