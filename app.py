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

HERE = Path(__file__).resolve().parent
DATA_FILE = HERE / "Dataset_v9.xlsx"
FINETUNED_DIR = Path("/content/drive/MyDrive/idiom_finetune")

# The three models of the project. "passage_prefix" is added to each stored
# idiom, "query_prefix" is added to the idiom the user types. Both prefixes
# match the notebook that trained the model.
# "folders": where to find the fine-tuned files. The first folder that exists
# is used. An empty tuple means: download the model from Hugging Face.
MODELS = {
    "e5-small (no fine-tuning)": {
        "name": "intfloat/multilingual-e5-small",
        "query_prefix": "query: ",
        "passage_prefix": "passage: ",
        "folders": (),
    },
    "e5-base (fine-tuned)": {
        "name": "intfloat/multilingual-e5-base",
        "query_prefix": "query: ",
        "passage_prefix": "query: ",
        "folders": (
            HERE / "models" / "multilingual-e5-base-finetuned",
            FINETUNED_DIR / "multilingual-e5-base-finetuned",
        ),
    },
    "LaBSE (fine-tuned)": {
        "name": "sentence-transformers/LaBSE",
        "query_prefix": "",
        "passage_prefix": "",
        "folders": (
            HERE / "models" / "LaBSE-finetuned",
            FINETUNED_DIR / "LaBSE-finetuned",
        ),
    },
}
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


def build_search_entries(rows: list[dict]) -> list[dict]:
    """One entry for each idiom variant, plus one for each literal translation."""
    entries = []
    for i, row in enumerate(rows):
        for lang in ("hindi", "english", "persian"):
            cell = row[lang]
            if not cell:
                continue
            for part in re.split(r"[|/]", cell):
                part = part.strip()
                if part:
                    entries.append({"row_idx": i, "lang": lang.capitalize(), "kind": "idiom", "text": part})
        if row["literal"]:
            entries.append({"row_idx": i, "lang": "English", "kind": "literal", "text": row["literal"]})
    return entries


def model_source(model_key: str) -> str | None:
    """Return the folder or Hub name to load, or None if the files are missing."""
    spec = MODELS[model_key]
    if not spec["folders"]:
        return spec["name"]  # download from Hugging Face
    for folder in spec["folders"]:
        if folder.exists():
            return str(folder)
    return None


@st.cache_resource(show_spinner=False, max_entries=1)
def load_semantic_index(path: str, mtime: float, model_key: str) -> dict | None:
    """Load the chosen model and make a vector for each entry once."""
    try:
        import numpy as np
        from sentence_transformers import SentenceTransformer
    except Exception:
        return None
    source = model_source(model_key)
    if source is None:
        return None
    spec = MODELS[model_key]
    rows = load_rows(path, mtime)
    entries = build_search_entries(rows)
    model = SentenceTransformer(source)
    embeddings = model.encode(
        [spec["passage_prefix"] + e["text"] for e in entries],
        batch_size=64,
        show_progress_bar=False,
        normalize_embeddings=True,
    )
    return {
        "model": model,
        "model_key": model_key,
        "query_prefix": spec["query_prefix"],
        "entries": entries,
        "embeddings": np.asarray(embeddings),
    }


def meaning_search(query: str, semantic: dict | None, limit: int = 5) -> list[dict]:
    """Find rows by cosine similarity between meaning vectors."""
    if not semantic:
        return []
    import numpy as np

    q = semantic["model"].encode([semantic["query_prefix"] + query], normalize_embeddings=True)[0]
    scores = semantic["embeddings"] @ np.asarray(q)  # vectors are normalized, so dot = cosine
    order = np.argsort(-scores)
    hits = []
    seen = set()
    for i in order:
        entry = semantic["entries"][int(i)]
        if entry["row_idx"] in seen:
            continue
        seen.add(entry["row_idx"])
        hits.append(
            {
                "row_idx": entry["row_idx"],
                "lang": entry["lang"],
                "kind": "meaning",
                "score": float(scores[i]),
            }
        )
        if len(hits) == limit:
            break
    return hits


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


def show_card(row: dict, lang: str | None = None, kind: str | None = None, score: float | None = None) -> None:
    with st.container(border=True):
        if lang:
            label = {
                "exact": "exact match",
                "close": "close match",
                "fuzzy": "closest match",
                "meaning": "meaning match",
            }.get(kind or "", "")
            caption = f"Matched in {lang} · {label}"
            if score is not None:
                caption += f" · similarity {score:.2f}"
            st.caption(caption)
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
        st.caption(f"{DATA_FILE.name} · Excel row {row['excel_row']}{note}")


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

    st.title("🌉 Idiom Bridge")
    st.caption("Type an idiom in Hindi, English or Persian and get the match in the other languages. Or play the quiz.")

    lookup_tab, quiz_tab = st.tabs(["🔎 Find an idiom", "🎯 Quiz game"])

    # ---------------- Lookup ----------------
    with lookup_tab:
        model_key = st.selectbox(
            "Model for meaning search",
            list(MODELS),
            format_func=lambda k: k if model_source(k) else f"{k}: files not found",
            key="model_choice",
        )
        with st.spinner("Loading the meaning model and vectors..."):
            semantic = load_semantic_index(str(DATA_FILE), DATA_FILE.stat().st_mtime, model_key)

        if semantic is None:
            if model_source(model_key) is None:
                st.warning(
                    f"Model files not found for {model_key}. Put the folder in "
                    f"`{MODELS[model_key]['folders'][0]}` or in `{FINETUNED_DIR}`. "
                    "Meaning search is off. Exact text match still works."
                )
            else:
                st.caption("Meaning search is off. Install `sentence-transformers` to turn it on.")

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
            text_hits = search(query, index, rows)
            meaning_hits = meaning_search(query, semantic)
            exact_hits = [h for h in text_hits if h["kind"] == "exact"]

            first_row = None
            if exact_hits:
                first = exact_hits[0]
                first_row = first["row"]["excel_row"]
                show_card(first["row"], first["lang"], "exact")
            elif meaning_hits:
                first = meaning_hits[0]
                first["row"] = rows[first["row_idx"]]
                first_row = first["row"]["excel_row"]
                st.info("No exact match. Showing the closest match by meaning.")
                show_card(first["row"], first["lang"], "meaning", first["score"])
            elif text_hits:
                first = text_hits[0]
                first_row = first["row"]["excel_row"]
                st.info("No exact match. Showing the closest matches.")
                show_card(first["row"], first["lang"], first["kind"])
            else:
                st.warning("No idiom found. Check the spelling, or try another language. Use Hindi, English or Persian script, not Roman letters.")

            if first_row is not None:
                others = []
                seen = {first_row}
                for hit in meaning_hits:
                    row = rows[hit["row_idx"]]
                    if row["excel_row"] in seen:
                        continue
                    seen.add(row["excel_row"])
                    others.append((row, hit["lang"], "meaning", hit["score"]))
                for hit in text_hits:
                    if hit["row"]["excel_row"] in seen:
                        continue
                    seen.add(hit["row"]["excel_row"])
                    others.append((hit["row"], hit["lang"], hit["kind"], None))
                if others:
                    with st.expander(f"Other close matches ({len(others)})"):
                        for row, lang, kind, score in others[:7]:
                            show_card(row, lang, kind, score)
        else:
            if semantic:
                st.caption(
                    "The search tries exact text first, then finds the closest meaning with cosine similarity. "
                    "Part-text and spelling matches stay as a backup."
                )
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

    with st.sidebar:
        st.header("Dataset")
        st.write(f"**{len(rows)}** rows loaded from `{DATA_FILE.name}`.")
        st.write(f"Hindi: {sum(1 for r in rows if r['hindi'])} · English: {sum(1 for r in rows if r['english'])} · Persian: {sum(1 for r in rows if r['persian'])}")
        st.caption("The quiz uses only rows that have both languages.")
        if semantic is None:
            st.caption("Meaning search is off.")
        else:
            st.caption(f"Meaning search is on: `{MODELS[model_key]['name']}`.")


if __name__ == "__main__":
    main()
