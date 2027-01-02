"""Idiom Bridge: a small Streamlit app for the Hindi-English-Persian idiom dataset.

Run:
    python3 -m streamlit run app.py
"""

from __future__ import annotations

import difflib
import hashlib
import html
import json
import os
import random
import re
import urllib.parse
import urllib.request
from pathlib import Path

import openpyxl
import streamlit as st

HERE = Path(__file__).resolve().parent
DATA_FILE = HERE / "Dataset_v14.xlsx"
FINETUNED_DIR = Path("/content/drive/MyDrive/idiom_finetune")
CACHE_DIR = HERE / ".cache" / "embeddings"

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
    "e5-small (fine-tuned)": {
        "name": "intfloat/multilingual-e5-small",
        "query_prefix": "query: ",
        "passage_prefix": "query: ",
        "folders": (
            HERE / "models results" / "multilingual-e5-small-finetuned",
            FINETUNED_DIR / "multilingual-e5-small-finetuned",
        ),
    },
    "e5-base (fine-tuned)": {
        "name": "intfloat/multilingual-e5-base",
        "query_prefix": "query: ",
        "passage_prefix": "query: ",
        "folders": (
            HERE / "models results" / "multilingual-e5-base-finetuned",
            FINETUNED_DIR / "multilingual-e5-base-finetuned",
        ),
    },
    "LaBSE (fine-tuned)": {
        "name": "sentence-transformers/LaBSE",
        "query_prefix": "",
        "passage_prefix": "",
        "folders": (
            HERE / "models results" / "LaBSE-finetuned",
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

# A meaning match must reach this cosine score (from the SIA method of the
# LoResLM 2025 paper "Improving LLM Abilities in Idiomatic Translation").
SIMILARITY_THRESHOLD = 0.7

# Optional LLM for the SIA pick step and the LIA suggestion step.
# Set one env var before you start the app:
#   GEMINI_API_KEY   (free tier)  GEMINI_MODEL   default gemini-flash-lite-latest
#   DEEPSEEK_API_KEY (paid)       DEEPSEEK_MODEL default deepseek-flash
LLM_PROVIDERS = {
    "gemini": {
        "env": "GEMINI_API_KEY",
        "model_env": "GEMINI_MODEL",
        "model": "gemini-flash-lite-latest",
    },
    "deepseek": {
        "env": "DEEPSEEK_API_KEY",
        "model_env": "DEEPSEEK_MODEL",
        "model": "deepseek-flash",
    },
}

# How each LLM provider is named on the screen.
LLM_LABELS = {"gemini": "Gemini", "deepseek": "DeepSeek"}


def llm_label(config: dict) -> str:
    """Name the LLM and its model for the screen, e.g. 'Gemini (gemini-flash-lite-latest)'."""
    name = LLM_LABELS.get(config["provider"], config["provider"].title())
    return f"{name} ({config['model']})"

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
    for excel_row, values in enumerate(ws.iter_rows(min_row=2, max_col=10, values_only=True), start=2):
        vals = ["" if v is None else str(v).strip() for v in values]
        vals += [""] * (10 - len(vals))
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
                "meaning_hi": vals[7],
                "meaning_en": vals[8],
                "meaning_fa": vals[9],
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
    """One entry for each idiom, literal translation and figurative meaning."""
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
        for lang, key in (("Hindi", "meaning_hi"), ("English", "meaning_en"), ("Persian", "meaning_fa")):
            if row[key]:
                entries.append({"row_idx": i, "lang": lang, "kind": "meaning", "text": row[key]})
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


def embeddings_cache_path(model_key: str, path: str, mtime: float, source: str, entries: list[dict]) -> Path:
    """Return a cache file name for these model files and these entry texts."""
    digest = hashlib.sha256()
    for part in (model_key, path, str(mtime)):
        digest.update(part.encode("utf-8"))
        digest.update(b"\0")
    weights = Path(source) / "model.safetensors"
    if weights.exists():
        digest.update(str(weights.stat().st_mtime).encode("utf-8"))
    for entry in entries:
        digest.update(entry["text"].encode("utf-8"))
        digest.update(b"\0")
    return CACHE_DIR / f"{digest.hexdigest()[:20]}.npy"


@st.cache_resource(show_spinner=False, max_entries=1)
def load_semantic_index(path: str, mtime: float, model_key: str) -> dict | None:
    """Load the chosen model and make a vector for each entry once."""
    try:
        import numpy as np
        import torch
        from sentence_transformers import SentenceTransformer
    except Exception:
        return None
    source = model_source(model_key)
    if source is None:
        return None
    spec = MODELS[model_key]
    rows = load_rows(path, mtime)
    entries = build_search_entries(rows)
    # LaBSE is large. On a Mac it is much faster on CPU than on MPS, and it
    # uses less memory. Use all CPU cores to cut the one-time vector build.
    use_cpu = model_key.startswith("LaBSE")
    if use_cpu:
        torch.set_num_threads(max(1, os.cpu_count() or 4))
        model = SentenceTransformer(source, device="cpu")
    else:
        model = SentenceTransformer(source)
    cache_file = embeddings_cache_path(model_key, path, mtime, source, entries)
    cached = None
    if cache_file.exists():
        try:
            cached = np.load(cache_file)
            if cached.shape[0] != len(entries):
                cached = None
        except Exception:
            cached = None
    if cached is None:
        embeddings = model.encode(
            [spec["passage_prefix"] + e["text"] for e in entries],
            batch_size=64,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        cached = np.asarray(embeddings)
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            temp_file = cache_file.with_suffix(".tmp.npy")
            np.save(temp_file, cached)
            os.replace(temp_file, cache_file)
        except Exception:
            pass
    return {
        "model": model,
        "model_key": model_key,
        "query_prefix": spec["query_prefix"],
        "entries": entries,
        "embeddings": cached,
    }


def meaning_search(query: str, semantic: dict | None, limit: int = 5) -> list[dict]:
    """Find rows by cosine similarity. Keep only scores at or above the threshold."""
    if not semantic:
        return []
    import numpy as np

    q = semantic["model"].encode([semantic["query_prefix"] + query], normalize_embeddings=True)[0]
    scores = semantic["embeddings"] @ np.asarray(q)  # vectors are normalized, so dot = cosine
    order = np.argsort(-scores)
    hits = []
    seen = set()
    for i in order:
        score = float(scores[i])
        if score < SIMILARITY_THRESHOLD:
            break
        entry = semantic["entries"][int(i)]
        if entry["row_idx"] in seen:
            continue
        seen.add(entry["row_idx"])
        hits.append(
            {
                "row_idx": entry["row_idx"],
                "lang": entry["lang"],
                "matched": entry["kind"],
                "kind": "meaning",
                "score": score,
            }
        )
        if len(hits) == limit:
            break
    return hits


def load_env_file() -> None:
    """Read KEY=VALUE lines from .env next to app.py. Real env vars win."""
    path = HERE / ".env"
    if not path.exists():
        return
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    except Exception:
        pass


def llm_config() -> dict | None:
    """Return the LLM settings from the env vars, or None if no key is set."""
    load_env_file()
    for provider, spec in LLM_PROVIDERS.items():
        key = os.environ.get(spec["env"], "").strip()
        if key:
            model = os.environ.get(spec["model_env"], "").strip() or spec["model"]
            return {"provider": provider, "key": key, "model": model}
    return None


def _post_json(url: str, headers: dict, payload: dict, timeout: int = 40) -> dict | None:
    """Send one JSON POST request. Return the JSON reply, or None on any error."""
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception:
        return None


def call_llm(prompt: str, config: dict) -> str | None:
    """Send one prompt to Gemini or DeepSeek. Return the reply text, or None."""
    if config["provider"] == "gemini":
        model = urllib.parse.quote(config["model"], safe="")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.0},
        }
        data = _post_json(url, {"x-goog-api-key": config["key"]}, payload)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(part.get("text", "") for part in parts).strip()
        except Exception:
            return None

    # DeepSeek uses the OpenAI chat format.
    url = "https://api.deepseek.com/chat/completions"
    payload = {
        "model": config["model"],
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.0,
        "stream": False,
    }
    data = _post_json(url, {"Authorization": "Bearer " + config["key"]}, payload)
    try:
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return None


def parse_json_reply(text: str | None) -> dict | None:
    """Find the first JSON object in a model reply."""
    if not text:
        return None
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def llm_pick(query: str, candidates: list[tuple[dict, float]], config: dict) -> dict | None:
    """SIA step: ask the LLM to pick the best option, or choose null for none."""
    lines = []
    for n, (row, score) in enumerate(candidates, start=1):
        lines.append(
            f"{n}. Hindi: {row['hindi']} | English: {row['english']} | Persian: {row['persian']} "
            f"| English meaning: {row['meaning_en']} | similarity: {score:.2f}"
        )
    prompt = (
        "You are a linguistic researcher on Hindi, English and Persian idioms. "
        "Choose the option that has the same meaning as the user's idiom. "
        "If none of the options has the same meaning, choose null. Do not guess.\n"
        f"User's idiom: '{query}'\n"
        "Options:\n" + "\n".join(lines) + "\n"
        'Answer with JSON only: {"choice": <option number or null>, "reason": "<short reason>"}'
    )
    data = parse_json_reply(call_llm(prompt, config))
    if data is None:
        return None
    choice = data.get("choice")
    if isinstance(choice, str) and choice.strip().isdigit():
        choice = int(choice.strip())
    if not isinstance(choice, int) or isinstance(choice, bool) or not (1 <= choice <= len(candidates)):
        choice = None
    return {"choice": choice, "reason": str(data.get("reason") or "").strip()}


def llm_suggest(query: str, config: dict) -> dict | None:
    """LIA step: ask the LLM for idioms with the same meaning (not in the dataset)."""
    prompt = (
        "You are a linguistic researcher on Hindi, English and Persian idioms. "
        f"User's idiom: '{query}'. It can be in Hindi, English, Persian or Roman letters. "
        "Give the idiom with the same meaning in Hindi, English and Persian. "
        "If you do not know an idiom in one language, leave that field empty. Do not guess.\n"
        'Answer with JSON only: {"hindi": "...", "english": "...", "persian": "...", "meaning": "short English meaning"}'
    )
    data = parse_json_reply(call_llm(prompt, config))
    if data is None:
        return None
    out = {key: str(data.get(key) or "").strip() for key in ("hindi", "english", "persian", "meaning")}
    if not any(out[key] for key in ("hindi", "english", "persian")):
        return None
    return out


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
                "exact": "exact text match from the dataset",
                "close": "part-text match from the dataset",
                "fuzzy": "spelling match from the dataset",
                "meaning": "dataset match",
            }.get(kind or "", "")
            caption = f"Matched in {lang} · {label}"
            if score is not None:
                caption += f" · cosine similarity {score:.2f}"
            st.caption(caption)
        cols = st.columns(3)
        with cols[0]:
            text_block("Hindi", row["hindi"])
        with cols[1]:
            text_block("English", row["english"])
        with cols[2]:
            text_block("Persian", row["persian"], rtl=True)
        meanings = (row.get("meaning_hi", ""), row.get("meaning_en", ""), row.get("meaning_fa", ""))
        if any(meanings):
            st.divider()
            mcols = st.columns(3)
            for col, label, text, rtl in zip(mcols, LANGS, meanings, (False, False, True)):
                with col:
                    text_block(f"{label} meaning", text, rtl=rtl)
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


def show_suggestion(suggestion: dict, model: str) -> None:
    """Show an idiom pair from the LLM, clearly marked as not checked."""
    with st.container(border=True):
        st.caption(f"Suggested by {model} · not in the dataset · check before you trust it")
        cols = st.columns(3)
        with cols[0]:
            text_block("Hindi", suggestion["hindi"])
        with cols[1]:
            text_block("English", suggestion["english"])
        with cols[2]:
            text_block("Persian", suggestion["persian"], rtl=True)
        if suggestion.get("meaning"):
            st.markdown(f"**Meaning:** {esc(suggestion['meaning'])}")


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

        llm = llm_config()

        def dataset_lookup(text: str) -> dict:
            """Search the dataset by meaning. Return the best row at the threshold, or None."""
            hits = meaning_search(text, semantic)
            if not hits:
                return {"hits": hits, "row": None}
            first = hits[0]
            row = rows[first["row_idx"]]
            return {"hits": hits, "row": row, "score": first["score"], "lang": first["lang"]}

        if query.strip():
            query_clean = query.strip()
            text_hits = search(query, index, rows)
            exact_hits = [h for h in text_hits if h["kind"] == "exact"]

            first_row = None
            meaning_hits = []
            explanation_used = False

            # A new idiom starts with an empty explanation box and button off.
            if st.session_state.get("explain_for") != query_clean:
                st.session_state["explain_for"] = query_clean
                st.session_state["explain_text"] = ""
                st.session_state["explain_open"] = False

            if exact_hits:
                first = exact_hits[0]
                first_row = first["row"]["excel_row"]
                show_card(first["row"], first["lang"], "exact")
            else:
                found = dataset_lookup(query_clean)
                meaning_hits = found["hits"]

                if found["row"] is not None:
                    row, score, lang = found["row"], found["score"], found["lang"]
                    first_row = row["excel_row"]
                    st.info("No exact match. Showing the closest match from the dataset by cosine similarity.")
                    show_card(row, lang, "meaning", score)
                    if st.button("Wrong answer? Add an explanation", key="wrong_answer_btn"):
                        st.session_state["explain_open"] = True
                        st.rerun()

                # Ask for an explanation when nothing matched, or when the user says the match is wrong.
                ask_explain = found["row"] is None or st.session_state.get("explain_open")
                if ask_explain:
                    explanation = st.text_input(
                        "Explain the idiom (50 words or less)",
                        key="explain_text",
                        placeholder="Write the meaning of the idiom in one short sentence",
                    )
                    comments = explanation.strip()
                    if comments and len(comments.split()) > 50:
                        st.error("The explanation is too long. Use 50 words or less.")
                        comments = ""

                    if comments:
                        explanation_used = True
                        with st.spinner("Searching the dataset again with your explanation..."):
                            again = dataset_lookup(comments)
                        if again["row"] is not None:
                            arow, ascore, alang = again["row"], again["score"], again["lang"]
                            if first_row is None:
                                meaning_hits = again["hits"]
                                first_row = arow["excel_row"]
                                st.info(
                                    "No exact match. Showing the closest match from the dataset "
                                    "by cosine similarity for your explanation."
                                )
                                show_card(arow, alang, "meaning", ascore)
                            elif arow["excel_row"] != first_row:
                                st.info("Found another dataset match with your explanation:")
                                show_card(arow, alang, "meaning", ascore)
                            else:
                                st.info("With your explanation, the model found the same match as above.")
                        elif first_row is None:
                            st.warning(
                                f"No dataset match for your explanation at cosine similarity "
                                f"{SIMILARITY_THRESHOLD} or more."
                            )
                        else:
                            st.warning(
                                f"No other dataset match for your explanation at cosine similarity "
                                f"{SIMILARITY_THRESHOLD} or more. The match above is still the closest."
                            )
                    elif first_row is None:
                        st.info(
                            f"No dataset match at cosine similarity {SIMILARITY_THRESHOLD} or more. "
                            "Add a short explanation of the idiom (50 words or less). "
                            "The model will search the dataset again with it."
                        )

                # Last step: close text matches, then a Gemini suggestion (only when nothing matched).
                if first_row is None and explanation_used:
                    if text_hits:
                        first = text_hits[0]
                        first_row = first["row"]["excel_row"]
                        st.info("No meaning match. Showing the closest matches by text.")
                        show_card(first["row"], first["lang"], first["kind"])
                    elif llm:
                        with st.spinner("Asking the model for idioms with this meaning..."):
                            suggestion = llm_suggest(f"{query_clean} (meaning: {comments})", llm)
                        if suggestion:
                            st.info(
                                f"No dataset match at cosine similarity {SIMILARITY_THRESHOLD} or more, "
                                f"even with your explanation. Showing a suggestion from {llm_label(llm)}."
                            )
                            show_suggestion(suggestion, llm_label(llm))
                        else:
                            st.warning(
                                "No idiom found, and the model has no suggestion. "
                                "Check the spelling or try another language."
                            )
                    else:
                        st.warning(
                            "No idiom found. Check the spelling, or try another language. "
                            "Use Hindi, English or Persian script, not Roman letters."
                        )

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

            if llm:
                used_explain = str(st.session_state.get("explain_text", "")).strip()
                if len(used_explain.split()) > 50:
                    used_explain = ""
                st.caption(
                    "If the dataset match is wrong or missing, Gemini can suggest idioms in the three languages."
                )
                if st.button("Ask Gemini for idioms with this meaning", key="gemini_btn"):
                    prompt_text = f"{query_clean} (meaning: {used_explain})" if used_explain else query_clean
                    with st.spinner("Asking Gemini for idioms with this meaning..."):
                        gemini_reply = llm_suggest(prompt_text, llm)
                    st.session_state["gemini_result"] = {
                        "query": query_clean,
                        "suggestion": gemini_reply,
                        "label": llm_label(llm),
                    }
                saved = st.session_state.get("gemini_result")
                if saved and saved["query"] == query_clean:
                    if saved["suggestion"]:
                        st.info("Gemini answered. These idioms are not checked by the dataset.")
                        show_suggestion(saved["suggestion"], saved["label"])
                    else:
                        st.warning("Gemini gave no suggestion. Check the spelling or try another language.")
        else:
            if semantic:
                if llm:
                    check = (
                        f"{llm_label(llm)} is used only as a last step: it suggests an idiom when the dataset "
                        "has no match, even after an explanation. "
                    )
                else:
                    check = (
                        "Gemini is off. Set `GEMINI_API_KEY` to let Gemini suggest an idiom when the "
                        "dataset has no match. "
                    )
                st.caption(
                    "The search tries exact text first, then finds the closest meaning in the dataset by cosine similarity "
                    f"(score at least {SIMILARITY_THRESHOLD}). If nothing matches, the app asks for a short explanation "
                    "and searches again. "
                    + check
                    + "Part-text and spelling matches stay as a backup."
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
        if llm:
            name = LLM_LABELS.get(llm["provider"], llm["provider"].title())
            st.caption(f"{name} check is on: `{llm['model']}`.")
        else:
            st.caption("Gemini check is off. Set `GEMINI_API_KEY` (or `DEEPSEEK_API_KEY`) to turn it on.")


if __name__ == "__main__":
    main()
