"""Idiom Bridge: a small Streamlit app for the Hindi-English-Persian idiom dataset.

Run:
    python3 -m streamlit run app.py
"""

from __future__ import annotations

import difflib
import html
import random
import re
from pathlib import Path

import openpyxl
import streamlit as st

DATA_FILE = Path(__file__).resolve().parent / "Dataset_v9.xlsx"
LANGS = ("Hindi", "English", "Persian")
FIELD = {"Hindi": "hindi", "English": "english", "Persian": "persian"}
SENTIMENT_BADGE = {
    "positive": "🟢 positive",
    "negative": "🔴 negative",
    "neutral": "⚪ neutral",
}

# Arabic letters that look the same as Persian letters.
CHAR_FIX = str.maketrans(
    {"ي": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "آ": "ا", "ؤ": "و", "ئ": "ی", "ى": "ی", "ۀ": "ه"}
)


def normalize(text: str) -> str:
    """Make two spellings of the same idiom compare equal."""
    text = str(text or "").lower().translate(CHAR_FIX)
    # Remove Arabic diacritics, tatweel and zero-width joiners.
    text = re.sub(r"[\u064B-\u0652\u0640\u200c\u200d\u200e\u200f]", "", text)
    text = re.sub(r"[\W_]+", " ", text)
    return " ".join(text.split())


def persian_variants(cell: str) -> list[str]:
    """A Persian cell can hold more than one idiom, separated by | or /."""
    if not cell:
        return []
    return [part.strip() for part in re.split(r"[|/]", cell) if part.strip()]


@st.cache_data(show_spinner=False)
def load_rows(path: str, mtime: float) -> list[dict]:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Sheet1"] if "Sheet1" in wb.sheetnames else wb.active
    rows = []
    for excel_row, values in enumerate(ws.iter_rows(min_row=2, max_col=5, values_only=True), start=2):
        vals = ["" if v is None else str(v).strip() for v in values]
        if not any(vals[:3]):
            continue
        rows.append(
            {
                "excel_row": excel_row,
                "hindi": vals[0],
                "english": vals[1],
                "persian": vals[2],
                "literal": vals[3],
                "sentiment": vals[4].lower(),
            }
        )
    return rows


def build_index(rows: list[dict]) -> list[tuple[str, str, int]]:
    """Return (normalized key, language, row index) for every searchable idiom."""
    index = []
    for i, row in enumerate(rows):
        if row["hindi"]:
            index.append((normalize(row["hindi"]), "Hindi", i))
        if row["english"]:
            index.append((normalize(row["english"]), "English", i))
        for variant in persian_variants(row["persian"]):
            index.append((normalize(variant), "Persian", i))
    return index


def search(query: str, index: list[tuple[str, str, int]], rows: list[dict], limit: int = 5) -> list[dict]:
    """Find matching rows: exact first, then partial, then fuzzy."""
    q = normalize(query)
    if not q:
        return []

    exact, partial, fuzzy = {}, {}, {}
    for key, lang, i in index:
        if not key:
            continue
        if key == q:
            exact.setdefault(i, {"row_idx": i, "lang": lang, "kind": "exact", "score": 1.0})
            continue
        if min(len(q), len(key)) >= 3 and (q in key or key in q):
            score = difflib.SequenceMatcher(None, q, key).ratio()
            bucket = partial.get(i)
            if bucket is None or score > bucket["score"]:
                partial[i] = {"row_idx": i, "lang": lang, "kind": "close", "score": score}
            continue
        ratio = difflib.SequenceMatcher(None, q, key).ratio()
        if ratio >= 0.6:
            bucket = fuzzy.get(i)
            if bucket is None or ratio > bucket["score"]:
                fuzzy[i] = {"row_idx": i, "lang": lang, "kind": "fuzzy", "score": ratio}

    if exact:
        hits = sorted(exact.values(), key=lambda h: (-h["score"], h["row_idx"]))
    else:
        merged = {}
        for h in list(partial.values()) + list(fuzzy.values()):
            old = merged.get(h["row_idx"])
            if old is None or h["score"] > old["score"]:
                merged[h["row_idx"]] = h
        hits = sorted(merged.values(), key=lambda h: (-h["score"], h["row_idx"]))

    for hit in hits[:limit]:
        hit["row"] = rows[hit["row_idx"]]
        hit.pop("row_idx", None)
    return hits[:limit]


def esc(text: str) -> str:
    return html.escape(str(text or ""))


def text_block(label: str, text: str, rtl: bool = False, big: bool = False) -> None:
    if not text:
        body = '<span style="opacity:.5;">—</span>'
    else:
        lines = [line.strip() for line in re.split(r"[|/]", text) if line.strip()] or [text]
        body = "<br>".join(esc(line) for line in lines)
    direction = "rtl" if rtl else "ltr"
    align = "text-align:right;" if rtl else "text-align:left;"
    size = "1.35rem" if big else "1.05rem"
    st.markdown(
        f'<div style="font-size:0.72rem;letter-spacing:.06em;text-transform:uppercase;opacity:.6;">{esc(label)}</div>'
        f'<div dir="{direction}" style="{align}font-size:{size};font-weight:600;line-height:1.9;">{body}</div>',
        unsafe_allow_html=True,
    )


def show_card(row: dict, lang: str | None = None, kind: str | None = None) -> None:
    with st.container(border=True):
        if lang:
            label = {"exact": "exact match", "close": "close match", "fuzzy": "closest match"}.get(kind or "", "")
            st.caption(f"Matched in {lang} · {label}")
        cols = st.columns(3)
        with cols[0]:
            text_block("Hindi", row["hindi"])
        with cols[1]:
            text_block("English", row["english"])
        with cols[2]:
            text_block("Persian", row["persian"], rtl=True)
        st.divider()
        c1, c2 = st.columns([3, 1])
        with c1:
            st.markdown(f"**Literal translation:** {esc(row['literal']) or '—'}")
        with c2:
            badge = SENTIMENT_BADGE.get(row["sentiment"], "⚪ not set")
            st.markdown(f"**Sentiment:** {badge}")
        missing = [name for name in LANGS if not row[FIELD[name]]]
        note = f" · No {', '.join(missing)} yet" if missing else ""
        st.caption(f"Dataset_v4.xlsx · Excel row {row['excel_row']}{note}")


def random_idiom(rows: list[dict]) -> str:
    row = random.choice(rows)
    if row["english"]:
        return row["english"]
    if row["hindi"]:
        return row["hindi"]
    variants = persian_variants(row["persian"])
    return variants[0] if variants else ""


def quiz_pool(rows: list[dict], source_lang: str, target_lang: str) -> list[tuple[dict, str, str]]:
    """Rows that have both languages, as (row, source text, target text)."""
    pool = []
    for row in rows:
        src = row[FIELD[source_lang]]
        tgt = row[FIELD[target_lang]]
        if source_lang == "Persian" and src:
            variants = persian_variants(src)
            src = variants[0] if variants else ""
        if target_lang == "Persian" and tgt:
            variants = persian_variants(tgt)
            tgt = variants[0] if variants else ""
        if src and tgt:
            pool.append((row, src.strip(), tgt.strip()))
    return pool


def new_question(rows: list[dict], source_lang: str, target_lang: str) -> dict | None:
    pool = quiz_pool(rows, source_lang, target_lang)
    if len(pool) < 4:
        return None
    row, src, tgt = random.choice(pool)

    choices: dict[str, None] = {}
    others = [(r, t) for r, _s, t in pool if t != tgt]
    random.shuffle(others)
    for _r, text in others:
        choices.setdefault(text, None)
        if len(choices) == 3:
            break
    if len(choices) < 3:
        return None

    options = [tgt] + list(choices)
    random.shuffle(options)
    return {
        "source_lang": source_lang,
        "target_lang": target_lang,
        "source": src,
        "answer": tgt,
        "options": options,
        "row": row,
    }


def main() -> None:
    st.set_page_config(page_title="Idiom Bridge", page_icon="🌉", layout="centered")

    st.markdown(
        "<style>div[data-testid='stMarkdownContainer'] p { margin-bottom: 0.35rem; }</style>",
        unsafe_allow_html=True,
    )

    if not DATA_FILE.exists():
        st.error(f"Cannot find {DATA_FILE.name} next to app.py.")
        st.stop()

    rows = load_rows(str(DATA_FILE), DATA_FILE.stat().st_mtime)
    index = build_index(rows)

    with st.sidebar:
        st.header("Dataset")
        st.write(f"**{len(rows)}** rows loaded from `{DATA_FILE.name}`.")
        st.write(f"Hindi: {sum(1 for r in rows if r['hindi'])} · English: {sum(1 for r in rows if r['english'])} · Persian: {sum(1 for r in rows if r['persian'])}")
        st.caption("The quiz uses only rows that have both languages.")

    st.title("🌉 Idiom Bridge")
    st.caption("Type an idiom in Hindi, English or Persian and get the match in the other languages. Or play the quiz.")

    lookup_tab, quiz_tab = st.tabs(["🔎 Find an idiom", "🎯 Quiz game"])

    # ---------------- Lookup ----------------
    with lookup_tab:
        c1, c2 = st.columns([4, 1])
        with c1:
            query = st.text_input(
                "Idiom",
                key="query_input",
                placeholder="Type an idiom in Hindi, English or Persian script",
                label_visibility="collapsed",
            )
        with c2:
            st.button(
                "Random idiom",
                on_click=lambda: st.session_state.update(query_input=random_idiom(rows)),
                use_container_width=True,
            )

        st.caption("Examples: बंदर क्या जाने अदरक का स्वाद · To cast pearls before swine · بهر خران چه کاه برند چه زعفران")

        if query.strip():
            hits = search(query, index, rows)
            if not hits:
                st.warning("No idiom found. Check the spelling, or try another language. Use Hindi, English or Persian script, not Roman letters.")
            else:
                first = hits[0]
                if first["kind"] != "exact":
                    st.info("No exact match. Showing the closest matches.")
                show_card(first["row"], first["lang"], first["kind"])
                if len(hits) > 1:
                    with st.expander(f"Other close matches ({len(hits) - 1})"):
                        for hit in hits[1:]:
                            show_card(hit["row"], hit["lang"], hit["kind"])
        else:
            st.caption("The match works in three steps: exact text, part of the text, then spelling similarity.")

    # ---------------- Quiz ----------------
    with quiz_tab:
        for key, default in (("score", 0), ("total", 0), ("streak", 0), ("quiz_q", None), ("answered", False), ("chosen", None), ("quiz_dir", None)):
            st.session_state.setdefault(key, default)

        c1, c2 = st.columns(2)
        source_lang = c1.selectbox("Show this language", LANGS, index=0, key="source_lang")
        target_lang = c2.selectbox("Guess this language", LANGS, index=2, key="target_lang")

        if source_lang == target_lang:
            st.info("Pick two different languages.")
        else:
            direction = (source_lang, target_lang)
            if st.session_state.quiz_dir != direction or st.session_state.quiz_q is None:
                st.session_state.quiz_q = new_question(rows, source_lang, target_lang)
                st.session_state.quiz_dir = direction
                st.session_state.answered = False
                st.session_state.chosen = None

            q = st.session_state.quiz_q
            if q is None:
                st.warning("Not enough rows for this language pair.")
            else:
                c1, c2, c3 = st.columns(3)
                c1.metric("Score", f"{st.session_state.score}/{st.session_state.total}")
                c2.metric("Correct", st.session_state.score)
                c3.metric("Streak", st.session_state.streak)

                st.markdown(f"**Which {q['target_lang']} idiom matches this {q['source_lang']} idiom?**")
                with st.container(border=True):
                    text_block(q["source_lang"], q["source"], rtl=q["source_lang"] == "Persian", big=True)

                cols = st.columns(2)
                for i, option in enumerate(q["options"]):
                    clicked = cols[i % 2].button(
                        option,
                        key=f"opt_{i}_{q['source']}_{q['answer']}",
                        disabled=st.session_state.answered,
                        use_container_width=True,
                    )
                    if clicked and not st.session_state.answered:
                        st.session_state.chosen = option
                        st.session_state.answered = True
                        st.session_state.total += 1
                        if option == q["answer"]:
                            st.session_state.score += 1
                            st.session_state.streak += 1
                        else:
                            st.session_state.streak = 0
                        st.rerun()

                if st.session_state.answered:
                    if st.session_state.chosen == q["answer"]:
                        st.success("Correct!")
                    else:
                        st.error("Not quite. See the correct answer below.")
                    show_card(q["row"])
                    b1, b2 = st.columns([2, 1])
                    if b1.button("Next question", type="primary", use_container_width=True):
                        st.session_state.quiz_q = new_question(rows, source_lang, target_lang)
                        st.session_state.answered = False
                        st.session_state.chosen = None
                        st.rerun()
                    if b2.button("Reset score", use_container_width=True):
                        st.session_state.score = 0
                        st.session_state.total = 0
                        st.session_state.streak = 0
                        st.rerun()


if __name__ == "__main__":
    main()
