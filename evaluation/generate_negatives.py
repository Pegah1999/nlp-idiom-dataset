#!/usr/bin/env python3
"""Generate the negative and positive query pool for the detection test.

Uses Gemini to draft:
  - ordinary sentences (not idioms) in Hindi, English and Persian
  - well-known idioms/proverbs that are NOT in Dataset_v14.xlsx

Every drafted sentence is checked against Dataset_v14.xlsx with the app's
normalize() function. Overlapping idioms are dropped.

Run from the project folder:
    .venv/bin/python evaluation/generate_negatives.py
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app  # noqa: E402

OUT = ROOT / "evaluation" / "detection_queries.json"
XLSX = ROOT / "Dataset_v14.xlsx"
LANG_LABEL = {"hindi": "Hindi (Devanagari script)", "english": "English", "persian": "Persian (Farsi, Persian script)"}


def ask(cfg: dict, prompt: str, key: str) -> list[str]:
    for attempt in range(5):
        reply = app.call_llm(prompt, cfg)
        data = app.parse_json_reply(reply)
        if data and isinstance(data.get(key), list):
            return [str(s).strip() for s in data[key] if str(s).strip()]
        time.sleep(2 + attempt * 2)
    return []


def main() -> None:
    cfg = app.llm_config()
    if not cfg:
        raise SystemExit("No LLM key in .env")

    rows = app.load_rows(str(XLSX), XLSX.stat().st_mtime)
    known = set()
    for row in rows:
        for key in ("hindi", "english", "persian", "meaning_hi", "meaning_en", "meaning_fa", "literal"):
            if not row.get(key):
                continue
            for part in re.split(r"[|/]", row[key]):
                part = part.strip()
                if part:
                    known.add(app.normalize(part))

    out = {"source": "Gemini drafts, checked against Dataset_v14.xlsx", "ordinary": {}, "missing_idioms": {}}
    for lang in ("hindi", "english", "persian"):
        label = LANG_LABEL[lang]
        # Ordinary sentences: aim for 30 unique, non-idiomatic sentences.
        ordinary: list[str] = []
        rounds = 0
        while len(ordinary) < 30 and rounds < 4:
            rounds += 1
            prompt = (
                f"Write 40 short, simple everyday {label} sentences. They must be plain prose, "
                "not idioms, not proverbs, not metaphors. Use normal daily topics (weather, food, "
                "travel, work, study, family). One sentence per line. No numbers, no notes, no translation. "
                'Return JSON only: {"sentences": ["..."]}'
            )
            for s in ask(cfg, prompt, "sentences"):
                if s not in ordinary and app.normalize(s) not in known:
                    ordinary.append(s)
                if len(ordinary) == 30:
                    break
            time.sleep(1)
        out["ordinary"][lang] = ordinary
        print("ordinary", lang, len(ordinary), flush=True)

        # Idioms/proverbs not in the dataset: aim for 25 unique after overlap check.
        missing: list[str] = []
        rounds = 0
        while len(missing) < 25 and rounds < 5:
            rounds += 1
            prompt = (
                f"List 50 well-known idioms or proverbs in {label}. Use only the native script. "
                "Do not include these idioms or close variants of them: piece of cake, spill the beans, "
                "break a leg, see eye to eye, two birds with one stone, wolf in sheep's clothing. "
                "One idiom per line. '\n'. "
                'Return JSON only: {"idioms": ["..."]}'
            )
            for item in ask(cfg, prompt, "idioms"):
                key = app.normalize(item)
                if key and key not in known and item not in missing:
                    missing.append(item)
                if len(missing) == 25:
                    break
            time.sleep(1)
        out["missing_idioms"][lang] = missing
        print("missing", lang, len(missing), flush=True)
        OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print("saved", OUT, flush=True)


if __name__ == "__main__":
    main()
