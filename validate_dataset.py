#!/usr/bin/env python3
"""Check the idiom dataset against the project rules.

Run from the project folder:
    python3 validate_dataset.py

By default this checks Dataset_v13.xlsx and Dataset_v13.json.
You can also name the files:
    python3 validate_dataset.py Dataset_v13.xlsx Dataset_v13.json

Exit code 0 means no errors. Exit code 1 means at least one rule failed.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent
DEFAULT_FILES = (ROOT / "Dataset_v13.xlsx", ROOT / "Dataset_v13.json")

SHEET = "Sheet1"
COLUMNS = (
    "Hindi",
    "English",
    "Persian",
    "Literal translation",
    "Sentiment",
    "concept_id",
    "context_of_use",
    "Hindi meaning",
    "English meaning",
    "Persian meaning",
)
IDIOM_COLUMNS = ("Hindi", "English", "Persian")
COLUMN_LANG = {"Hindi": "hindi", "English": "english", "Persian": "persian"}
MEANING_COLUMNS = (
    ("Hindi meaning", "hindi"),
    ("English meaning", "english"),
    ("Persian meaning", "persian"),
)
MEANING_JSON_KEYS = (
    ("Hindi meaning", "figurative_meaning_hi"),
    ("English meaning", "figurative_meaning_en"),
    ("Persian meaning", "figurative_meaning_fa"),
)
SENTIMENTS = {"positive", "negative", "neutral"}
JUNK_VALUES = {"nbsp", "?", "n/a", "na", "skip", "none", "null"}
CONCEPT_RE = re.compile(r"^concept_\d{3}$")
SEPARATORS = re.compile(r"[|/]")
SCRIPT_RE = {
    "hindi": re.compile(r"[\u0900-\u097F]"),
    "english": re.compile(r"[A-Za-z]"),
    "persian": re.compile(r"[\u0600-\u06FF]"),
}
SCRIPT_NAME = {"hindi": "Devanagari", "english": "Latin", "persian": "Persian"}

JSON_REQUIRED = (
    "concept_id",
    "language",
    "text_original",
    "literal_translation_en",
    "sentiment",
    "context_of_use",
    "figurative_meaning_hi",
    "figurative_meaning_en",
    "figurative_meaning_fa",
    "equivalents",
)
LANGS = ("hindi", "english", "persian")

# Arabic letters that look the same as Persian letters.
CHAR_FIX = str.maketrans(
    {"ي": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "آ": "ا", "ؤ": "و", "ئ": "ی", "ى": "ی", "ۀ": "ه"}
)


def clean(text: str) -> str:
    """Normalize text so that two spellings compare equal."""
    text = unicodedata.normalize("NFC", str(text or "")).translate(CHAR_FIX)
    text = re.sub(r"[\u064B-\u0652\u0640\u200c\u200d\u200e\u200f]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def split_meanings(text: str) -> list[str]:
    """A cell can hold more than one idiom, separated by | or /."""
    return [part.strip() for part in SEPARATORS.split(str(text or ""))]


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, source: str, message: str) -> None:
        self.errors.append(f"ERROR {source}: {message}")

    def warn(self, source: str, message: str) -> None:
        self.warnings.append(f"WARN  {source}: {message}")

    def show(self, max_warnings: int = 15) -> None:
        for line in self.errors:
            print(line)
        for line in self.warnings[:max_warnings]:
            print(line)
        if len(self.warnings) > max_warnings:
            print(f"... and {len(self.warnings) - max_warnings} more warnings")


def check_xlsx(path: Path, report: Report) -> dict[str, dict] | None:
    """Check one Excel file. Return its rows by concept_id, or None."""
    name = path.name
    try:
        wb = load_workbook(path, data_only=True)
    except Exception as exc:  # noqa: BLE001 - report any open error to the user
        report.error(name, f"cannot open the file: {exc}")
        return None

    if SHEET not in wb.sheetnames:
        report.error(name, f"sheet '{SHEET}' not found. Sheets: {wb.sheetnames}")
        return None
    ws = wb[SHEET]

    header = tuple(
        "" if c is None else str(c).strip()
        for c in next(ws.iter_rows(min_row=1, max_row=1, max_col=len(COLUMNS), values_only=True))
    )
    if header != COLUMNS:
        report.error(name, f"row 1 headers must be {list(COLUMNS)}, found {list(header)}")
        return None

    rows: list[tuple[int, list[str]]] = []
    for excel_row, values in enumerate(
        ws.iter_rows(min_row=2, max_col=len(COLUMNS), values_only=True), start=2
    ):
        vals = ["" if v is None else str(v) for v in values]
        if not any(v.strip() for v in vals):
            report.error(name, f"row {excel_row}: blank row")
            continue
        rows.append((excel_row, vals))

    by_concept: dict[str, dict] = {}
    seen_pair: dict[tuple[str, str], int] = {}
    seen_concept: dict[str, int] = {}
    seen_text: dict[str, dict[str, int]] = {col: {} for col in IDIOM_COLUMNS}

    for excel_row, vals in rows:
        row = dict(zip(COLUMNS, vals))
        label = f"row {excel_row}"

        for col in COLUMNS:
            raw = row[col]
            if not raw.strip():
                report.error(name, f"{label}: blank {col}")
                continue
            if raw.strip().lower() in JUNK_VALUES:
                report.error(name, f"{label}: junk value {raw.strip()!r} in {col}")
            if raw != raw.strip():
                report.warn(name, f"{label}: extra space at the start or end of {col}")
            if any(ch in raw for ch in ("\n", "\r", "\t")):
                report.warn(name, f"{label}: line break or tab in {col}")

        for col in IDIOM_COLUMNS:
            raw = row[col]
            if not raw.strip():
                continue
            parts = split_meanings(raw)
            if SEPARATORS.search(raw) and any(not part for part in parts):
                report.error(name, f"{label}: empty idiom between | or / in {col}")
            lang = COLUMN_LANG[col]
            if not SCRIPT_RE[lang].search(raw):
                report.error(name, f"{label}: {col} has no {SCRIPT_NAME[lang]} text")

        for col, lang in MEANING_COLUMNS:
            raw = row[col]
            if not raw.strip():
                continue
            if SEPARATORS.search(raw):
                report.error(name, f"{label}: {col} must be one short phrase, no | or /")
            if not SCRIPT_RE[lang].search(raw):
                report.error(name, f"{label}: {col} has no {SCRIPT_NAME[lang]} text")

        sentiment = row["Sentiment"].strip()
        if sentiment and sentiment.lower() not in SENTIMENTS:
            report.error(name, f"{label}: Sentiment must be positive, negative or neutral (found {sentiment!r})")

        concept = row["concept_id"].strip()
        if concept and not CONCEPT_RE.match(concept):
            report.error(name, f"{label}: concept_id must look like concept_001 (found {concept!r})")

        hindi, english = clean(row["Hindi"]), clean(row["English"])
        if hindi and english:
            pair = (hindi, english)
            if pair in seen_pair:
                report.error(name, f"{label}: duplicate row, same Hindi and English as row {seen_pair[pair]}")
            else:
                seen_pair[pair] = excel_row

        if concept:
            if concept in seen_concept:
                report.error(name, f"{label}: concept_id {concept} is also used in row {seen_concept[concept]}")
            else:
                seen_concept[concept] = excel_row
            by_concept[concept] = {"excel_row": excel_row, "row": row}

        for col in IDIOM_COLUMNS:
            if not row[col].strip():
                continue
            for part in split_meanings(row[col]):
                key = clean(part)
                if not key:
                    continue
                first = seen_text[col].get(key)
                if first is not None and first != excel_row:
                    report.warn(name, f"{label}: {col} idiom is also in row {first}")
                else:
                    seen_text[col][key] = excel_row

    print(f"{name}: {len(rows)} data rows, {len(by_concept)} concepts checked")
    return by_concept


def check_json(path: Path, xlsx: dict[str, dict] | None, report: Report) -> None:
    name = path.name
    try:
        with open(path, encoding="utf-8") as f:
            entries = json.load(f)
    except Exception as exc:  # noqa: BLE001 - report any read error to the user
        report.error(name, f"cannot read the file: {exc}")
        return

    if not isinstance(entries, list):
        report.error(name, "the JSON must be a list of entries")
        return

    seen_entry: dict[tuple, int] = {}
    json_langs: dict[str, dict[str, Counter]] = defaultdict(dict)

    for i, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            report.error(name, f"entry {i}: must be an object")
            continue
        concept = str(entry.get("concept_id") or "").strip()
        label = f"entry {i} ({concept or 'no concept_id'})"

        for key in JSON_REQUIRED:
            if key not in entry:
                report.error(name, f"{label}: missing key {key}")
                continue
            value = entry[key]
            if key == "equivalents":
                continue
            if not isinstance(value, str) or not value.strip():
                report.error(name, f"{label}: blank {key}")

        if concept and not CONCEPT_RE.match(concept):
            report.error(name, f"{label}: concept_id must look like concept_001")

        language = str(entry.get("language") or "").strip().lower()
        if language and language not in LANGS:
            report.error(name, f"{label}: language must be hindi, english or persian (found {language!r})")

        sentiment = str(entry.get("sentiment") or "").strip().lower()
        if sentiment and sentiment not in SENTIMENTS:
            report.error(name, f"{label}: sentiment must be positive, negative or neutral (found {sentiment!r})")

        text = str(entry.get("text_original") or "").strip()
        if text and language in LANGS:
            key = (concept, language, clean(text))
            if key in seen_entry:
                report.error(name, f"{label}: duplicate entry, same as entry {seen_entry[key]}")
            else:
                seen_entry[key] = i
            json_langs[concept].setdefault(language, Counter())[clean(text)] += 1

        eq = entry.get("equivalents")
        if not isinstance(eq, dict) or not eq:
            report.error(name, f"{label}: equivalents must be a non-empty object")
        elif language in LANGS:
            expected = set(LANGS) - {language}
            for lang in sorted(expected - set(eq)):
                report.error(name, f"{label}: equivalents has no {lang}")
            for lang in sorted(set(eq) - expected):
                report.error(name, f"{label}: equivalents has unexpected {lang}")
            for lang in sorted(expected & set(eq)):
                values = eq[lang]
                if not isinstance(values, list) or not values:
                    report.error(name, f"{label}: equivalents.{lang} must be a non-empty list")
                    continue
                if any(not isinstance(v, str) or not v.strip() for v in values):
                    report.error(name, f"{label}: equivalents.{lang} has a blank item")

    if xlsx is not None:
        xlsx_concepts = set(xlsx)
        json_concepts = set(json_langs) | {
            str(e.get("concept_id") or "").strip() for e in entries if isinstance(e, dict)
        }
        for concept in sorted(json_concepts - xlsx_concepts - {""}):
            report.error(name, f"concept_id {concept} is in JSON but not in the Excel file")
        for concept in sorted(xlsx_concepts - json_concepts):
            report.error(name, f"concept_id {concept} is in the Excel file but not in JSON")

        for concept, info in xlsx.items():
            row = info["row"]
            lang_entries = json_langs.get(concept, {})
            for lang in LANGS:
                col = {"hindi": "Hindi", "english": "English", "persian": "Persian"}[lang]
                xlsx_texts = Counter(
                    clean(part) for part in split_meanings(row[col]) if clean(part)
                )
                json_texts = lang_entries.get(lang, Counter())
                if xlsx_texts != json_texts:
                    report.error(
                        name,
                        f"{concept} ({lang}): JSON text does not match Excel {col} "
                        f"(Excel: {sorted(xlsx_texts.elements())}, JSON: {sorted(json_texts.elements())})",
                    )

            for entry in entries:
                if not isinstance(entry, dict) or str(entry.get("concept_id") or "").strip() != concept:
                    continue
                if str(entry.get("sentiment") or "").strip().lower() != row["Sentiment"].strip().lower():
                    report.error(name, f"{concept}: JSON sentiment does not match Excel row {info['excel_row']}")
                if str(entry.get("literal_translation_en") or "").strip() != row["Literal translation"].strip():
                    report.error(name, f"{concept}: JSON literal translation does not match Excel row {info['excel_row']}")
                if str(entry.get("context_of_use") or "").strip() != row["context_of_use"].strip():
                    report.error(name, f"{concept}: JSON context_of_use does not match Excel row {info['excel_row']}")
                for col, key in MEANING_JSON_KEYS:
                    if str(entry.get(key) or "").strip() != row[col].strip():
                        report.error(name, f"{concept}: JSON {key} does not match Excel {col} in row {info['excel_row']}")

    print(f"{name}: {len(entries)} entries checked")


def main(argv: list[str]) -> int:
    files = [Path(arg) for arg in argv] if argv else list(DEFAULT_FILES)
    report = Report()
    xlsx_by_path: dict[Path, dict[str, dict] | None] = {}

    for path in files:
        if path.suffix.lower() == ".xlsx":
            xlsx_by_path[path] = check_xlsx(path, report)

    xlsx_data: dict[str, dict] | None = None
    for result in xlsx_by_path.values():
        if result is not None:
            xlsx_data = result
            break

    for path in files:
        if path.suffix.lower() == ".json":
            check_json(path, xlsx_data, report)

    for path in files:
        if path.suffix.lower() not in (".xlsx", ".json"):
            report.error(path.name, "only .xlsx and .json files can be checked")
        elif not path.exists():
            report.error(path.name, "file not found")

    report.show()

    errors = len(report.errors)
    warnings = len(report.warnings)
    print(f"\n{errors} error(s), {warnings} warning(s).")
    if errors:
        print("FAILED: fix the errors above before you push.")
        return 1
    print("PASSED: all dataset rules are met.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
