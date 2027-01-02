#!/usr/bin/env python3
"""Build a standalone HTML copy of the app (Idiom_Bridge_app.html).

Run from the project folder:
    python3 build_html_app.py

The page opens in any browser, with no Python and no server. It has the same
look as app.py and the same text search and quiz. It has no model, so the
meaning search runs only in the Streamlit app.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import tempfile
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "Dataset_v14.xlsx"
OUT_FILE = ROOT / "Idiom_Bridge_app.html"

# Same model and prefixes as "e5-small (no fine-tuning)" in app.py.
EMBED_MODEL = "intfloat/multilingual-e5-small"
PASSAGE_PREFIX = "passage: "
SIMILARITY_THRESHOLD = 0.7
LANGS = ("hindi", "english", "persian")


def load_rows(path: Path) -> list[dict]:
    """Read the columns that app.py reads: A-E and the three meaning columns H-J."""
    wb = load_workbook(path, data_only=True)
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
                "hindi_meaning": vals[7],
                "english_meaning": vals[8],
                "persian_meaning": vals[9],
            }
        )
    return rows


def build_entries(rows: list[dict]) -> list[dict]:
    """One entry for each idiom, literal translation and figurative meaning."""
    entries = []
    for i, row in enumerate(rows):
        for lang in LANGS:
            cell = row[lang]
            if not cell:
                continue
            for part in re.split(r"[|/]", cell):
                part = part.strip()
                if part:
                    entries.append({"row_idx": i, "lang": lang.capitalize(), "kind": "idiom", "text": part})
        if row["literal"]:
            entries.append({"row_idx": i, "lang": "English", "kind": "literal", "text": row["literal"]})
        for lang, key in (("Hindi", "hindi_meaning"), ("English", "english_meaning"), ("Persian", "persian_meaning")):
            if row[key]:
                entries.append({"row_idx": i, "lang": lang, "kind": "meaning", "text": row[key]})
    return entries


def build_semantic(rows: list[dict]) -> dict:
    """Make vectors for every entry with the e5-small model, then pack them small.

    The page needs only the query vector from the model in the browser. The
    entry vectors are made here and stored in the HTML as int8 numbers.
    """
    import numpy as np

    entries = build_entries(rows)
    texts = [PASSAGE_PREFIX + e["text"] for e in entries]
    digest = hashlib.sha256("\n".join(texts).encode("utf-8")).hexdigest()[:16]
    cache = Path(tempfile.gettempdir()) / f"idiom_bridge_emb_{EMBED_MODEL.replace('/', '_')}_{digest}.npz"
    if cache.exists():
        vectors = np.load(cache)["vectors"]
        print(f"Entry vectors loaded from cache: {len(entries)} entries")
    else:
        from sentence_transformers import SentenceTransformer

        print(f"Encoding {len(entries)} entries with {EMBED_MODEL} ...")
        model = SentenceTransformer(EMBED_MODEL)
        vectors = model.encode(texts, batch_size=64, show_progress_bar=False, normalize_embeddings=True)
        vectors = np.asarray(vectors, dtype=np.float32)
        np.savez(cache, vectors=vectors)
    scales = np.maximum(np.abs(vectors).max(axis=1) / 127.0, 1e-8).astype(np.float32)
    quant = np.clip(np.round(vectors / scales[:, None]), -127, 127).astype(np.int8)
    lang_names = ["Hindi", "English", "Persian"]
    kind_names = ["idiom", "literal", "meaning"]
    return {
        "dim": int(vectors.shape[1]),
        "scales": [round(float(x), 7) for x in scales],
        "vecs": base64.b64encode(quant.tobytes()).decode("ascii"),
        "entries": [
            [e["row_idx"], lang_names.index(e["lang"]), kind_names.index(e["kind"])] for e in entries
        ],
    }


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Idiom Bridge</title>
<style>
:root{--primary:#ff4b4b;--text:#31333f;--muted:#5f6673;--border:#e6eaf1;--soft:#f0f2f6}
*{box-sizing:border-box}
body{margin:0;background:#fff;color:var(--text);font-family:"Source Sans Pro","Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:736px;margin:0 auto;padding:3rem 1.25rem 4rem}
h1{font-size:2.25rem;font-weight:700;margin:0 0 .25rem}
.caption{color:var(--muted);font-size:.95rem;margin:.25rem 0}
.tabs{display:flex;gap:1.5rem;border-bottom:1px solid var(--border);margin:1.25rem 0 1rem}
.tab{background:none;border:none;padding:.6rem .1rem;font-size:1rem;color:var(--muted);cursor:pointer;border-bottom:2px solid transparent;margin-bottom:-1px;font-family:inherit}
.tab.active{color:var(--primary);border-bottom-color:var(--primary);font-weight:600}
label.field{display:block;font-size:.8rem;color:var(--muted);margin-bottom:.35rem}
select,input[type=text]{width:100%;padding:.55rem .7rem;border:1px solid var(--border);border-radius:.5rem;font-size:1rem;font-family:inherit;background:#fff;color:var(--text)}
select:focus,input:focus{outline:2px solid #ffd6d6;border-color:var(--primary)}
.row{display:flex;gap:.6rem;align-items:stretch}
.row input{flex:1;min-width:0}
.btn{font-family:inherit;font-size:.95rem;padding:.55rem .9rem;border:1px solid var(--border);border-radius:.5rem;background:#fff;cursor:pointer;color:var(--text);white-space:nowrap}
.btn:hover{border-color:var(--primary);color:var(--primary)}
.btn.primary{background:var(--primary);border-color:var(--primary);color:#fff}
.btn.primary:hover{color:#fff;opacity:.92}
.note{font-size:.85rem;background:var(--soft);border-radius:.5rem;padding:.6rem .75rem;margin:.6rem 0 .9rem}
.card{border:1px solid var(--border);border-radius:.6rem;padding:1rem;margin:.75rem 0;background:#fff}
.card .match{font-size:.8rem;color:var(--muted);margin-bottom:.5rem}
.cols{display:grid;grid-template-columns:repeat(3,1fr);gap:.75rem}
.cell .lab{font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;opacity:.6}
.cell .val{font-size:1.05rem;font-weight:600;line-height:1.9;word-break:break-word}
.cell .val.rtl{text-align:right}
.cell .val.big{font-size:1.35rem}
.cell .val.small{font-size:.9rem;font-weight:400}
.cell .val.empty{opacity:.5;font-weight:400}
hr{border:none;border-top:1px solid var(--border);margin:.8rem 0}
.meta{display:flex;justify-content:space-between;gap:1rem;font-size:.95rem;flex-wrap:wrap}
.meta .sent{white-space:nowrap;color:var(--muted)}
.foot{font-size:.8rem;color:var(--muted);margin-top:.6rem}
.box{border-radius:.5rem;padding:.65rem .8rem;margin:.75rem 0;font-size:.95rem}
.info{background:#e7f2fe;color:#0b4a8f}
.ok{background:#dff5e1;color:#177233}
.err{background:#ffe9e9;color:#a61b1b}
.warn{background:#fff5e0;color:#7a4b00}
details.expander{border:1px solid var(--border);border-radius:.6rem;padding:.6rem .8rem;margin:.75rem 0}
details.expander summary{cursor:pointer;font-weight:600;font-size:.95rem}
.two{display:grid;grid-template-columns:1fr 1fr;gap:.75rem;margin:.25rem 0 .75rem}
.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:.75rem;margin:.75rem 0}
.metric .lab{font-size:.75rem;color:var(--muted)}
.metric .val{font-size:1.6rem;font-weight:600}
.prompt{font-size:1rem;margin:.75rem 0 .5rem}
.opts{display:grid;grid-template-columns:1fr 1fr;gap:.6rem;margin:.75rem 0}
.opts button{padding:.65rem .8rem;font-size:.95rem;line-height:1.6;text-align:center;border:1px solid var(--border);border-radius:.5rem;background:#fff;cursor:pointer;font-family:inherit;color:var(--text);word-break:break-word}
.opts button:hover:not(:disabled){border-color:var(--primary);color:var(--primary)}
.opts button:disabled{opacity:.55;cursor:default}
.opts button.correct{border-color:#2ea043;background:#eaf8ec}
.opts button.wrong{border-color:#d33;background:#ffecec}
.actions{display:grid;grid-template-columns:2fr 1fr;gap:.6rem;margin:.5rem 0}
.actions .btn{padding:.6rem .8rem}
@media (max-width:560px){.cols{grid-template-columns:1fr}.opts{grid-template-columns:1fr}.two{grid-template-columns:1fr}}
</style>
</head>
<body>
<main>
  <h1>🌉 Idiom Bridge</h1>
  <p class="caption">Type an idiom in Hindi, English or Persian and get the match in the other languages. Or play the quiz.</p>

  <div class="tabs" role="tablist">
    <button class="tab active" id="tab-lookup" role="tab" aria-selected="true">🔎 Find an idiom</button>
    <button class="tab" id="tab-quiz" role="tab" aria-selected="false">🎯 Quiz game</button>
  </div>

  <section id="panel-lookup" role="tabpanel">
    <label class="field" for="model">Model for meaning search</label>
    <select id="model">
      <option>e5-small (no fine-tuning)</option>
    </select>
    <div class="note">This page runs the meaning search and the explanation step in your browser with the same e5-small model as the Streamlit app. The first search downloads the model (about 120 MB), then it stays in the browser cache. The fine-tuned models and Gemini run only in the Streamlit app (<code>app.py</code>).</div>

    <div class="row">
      <input type="text" id="query" placeholder="Type an idiom in Hindi, English or Persian script" autocomplete="off">
      <button class="btn" id="random">Random idiom</button>
    </div>
    <p class="caption">Examples: बंदर क्या जाने अदरक का स्वाद · To cast pearls before swine · بهر خران چه کاه برند چه زعفران</p>
    <div id="result"></div>
  </section>

  <section id="panel-quiz" role="tabpanel" hidden>
    <div class="two">
      <div>
        <label class="field" for="src-lang">Show this language</label>
        <select id="src-lang"><option>Hindi</option><option>English</option><option>Persian</option></select>
      </div>
      <div>
        <label class="field" for="tgt-lang">Guess this language</label>
        <select id="tgt-lang"><option>Hindi</option><option>English</option><option>Persian</option></select>
      </div>
    </div>
    <div id="quiz"></div>
  </section>
</main>

<script>
"use strict";
const ROWS = __ROWS_JSON__;
const SEM = __SEM_JSON__;
const DATA_NAME = "__DATA_NAME__";
const SIMILARITY_THRESHOLD = __THRESHOLD__;
const SEM_LANGS = ["Hindi", "English", "Persian"];
const SEM_KINDS = ["idiom", "literal", "meaning"];
const LANGS = ["Hindi", "English", "Persian"];
const FIELD = {Hindi: "hindi", English: "english", Persian: "persian"};
const SENTIMENT_BADGE = {positive: "🟢 positive", negative: "🔴 negative", neutral: "⚪ neutral"};
const MATCH_LABEL = {exact: "exact match", close: "close match", fuzzy: "closest match", meaning: "dataset match"};

/* Arabic letters that look the same as Persian letters. */
const CHAR_FIX = {"ي": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "آ": "ا", "ؤ": "و", "ئ": "ی", "ى": "ی", "ۀ": "ه"};

function normalize(text) {
  let s = String(text == null ? "" : text).toLowerCase();
  s = Array.from(s).map(ch => (CHAR_FIX[ch] || ch)).join("");
  s = s.replace(/[\u064B-\u0652\u0640\u200c\u200d\u200e\u200f]/g, "");
  s = s.replace(/[^\p{L}\p{N}]+/gu, " ");
  return s.trim().split(/\s+/).filter(Boolean).join(" ");
}

function persianVariants(cell) {
  if (!cell) return [];
  return String(cell).split(/[|/]/).map(p => p.trim()).filter(Boolean);
}

function esc(text) {
  return String(text == null ? "" : text).replace(/[&<>"']/g, ch => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[ch]));
}

/* --- difflib.SequenceMatcher(...).ratio(), ported from Python --- */
function longestMatch(a, alo, ahi, b, blo, bhi) {
  let bestI = alo, bestJ = blo, bestSize = 0;
  let prev = new Array(bhi - blo + 1).fill(0);
  for (let i = alo; i < ahi; i++) {
    const cur = new Array(bhi - blo + 1).fill(0);
    const ca = a[i];
    for (let j = blo; j < bhi; j++) {
      if (ca === b[j]) {
        const k = prev[j - blo] + 1;
        cur[j - blo + 1] = k;
        if (k > bestSize) { bestI = i - k + 1; bestJ = j - k + 1; bestSize = k; }
      }
    }
    prev = cur;
  }
  return [bestI, bestJ, bestSize];
}

function matchingSize(a, alo, ahi, b, blo, bhi) {
  const m = longestMatch(a, alo, ahi, b, blo, bhi);
  const i = m[0], j = m[1], size = m[2];
  if (size === 0) return 0;
  let total = size;
  if (alo < i && blo < j) total += matchingSize(a, alo, i, b, blo, j);
  if (i + size < ahi && j + size < bhi) total += matchingSize(a, i + size, ahi, b, j + size, bhi);
  return total;
}

function ratio(a, b) {
  const total = a.length + b.length;
  if (total === 0) return 1;
  return 2 * matchingSize(a, 0, a.length, b, 0, b.length) / total;
}

/* --- text search: exact first, then partial, then fuzzy (same as app.py) --- */
const INDEX = [];
ROWS.forEach((row, i) => {
  if (row.hindi) INDEX.push([normalize(row.hindi), "Hindi", i]);
  if (row.english) INDEX.push([normalize(row.english), "English", i]);
  for (const variant of persianVariants(row.persian)) INDEX.push([normalize(variant), "Persian", i]);
});

function search(query, limit) {
  const q = normalize(query);
  if (!q) return [];
  limit = limit || 5;
  const exact = new Map(), partial = new Map(), fuzzy = new Map();
  for (const [key, lang, i] of INDEX) {
    if (!key) continue;
    if (key === q) {
      if (!exact.has(i)) exact.set(i, {row_idx: i, lang, kind: "exact", score: 1});
      continue;
    }
    if (Math.min(q.length, key.length) >= 3 && (key.includes(q) || q.includes(key))) {
      const score = ratio(q, key);
      const bucket = partial.get(i);
      if (!bucket || score > bucket.score) partial.set(i, {row_idx: i, lang, kind: "close", score});
      continue;
    }
    const r = ratio(q, key);
    if (r >= 0.6) {
      const bucket = fuzzy.get(i);
      if (!bucket || r > bucket.score) fuzzy.set(i, {row_idx: i, lang, kind: "fuzzy", score: r});
    }
  }
  let hits;
  if (exact.size) {
    hits = Array.from(exact.values()).sort((x, y) => (y.score - x.score) || (x.row_idx - y.row_idx));
  } else {
    const merged = new Map();
    for (const h of [...partial.values(), ...fuzzy.values()]) {
      const old = merged.get(h.row_idx);
      if (!old || h.score > old.score) merged.set(h.row_idx, h);
    }
    hits = Array.from(merged.values()).sort((x, y) => (y.score - x.score) || (x.row_idx - y.row_idx));
  }
  return hits.slice(0, limit);
}

/* --- HTML pieces --- */
function textBlock(label, text, rtl, big, small) {
  if (!text) {
    return `<div class="cell"><div class="lab">${esc(label)}</div><div class="val empty">—</div></div>`;
  }
  const lines = String(text).split(/[|/]/).map(l => l.trim()).filter(Boolean);
  const body = (lines.length ? lines : [text]).map(esc).join("<br>");
  const cls = "val" + (rtl ? " rtl" : "") + (big ? " big" : "") + (small ? " small" : "");
  return `<div class="cell"><div class="lab">${esc(label)}</div><div class="${cls}">${body}</div></div>`;
}

function card(row, lang, kind, score) {
  let caption = "";
  if (lang) {
    caption += `<div class="match">Matched in ${esc(lang)} · ${esc(MATCH_LABEL[kind] || "")}`;
    if (score != null) caption += ` · similarity ${score.toFixed(2)}`;
    caption += "</div>";
  }
  const badge = SENTIMENT_BADGE[row.sentiment] || "⚪ not set";
  const missing = LANGS.filter(name => !row[FIELD[name]]);
  const note = missing.length ? " · No " + missing.join(", ") + " yet" : "";
  return `<div class="card">${caption}
    <div class="cols">${textBlock("Hindi", row.hindi, false, false)}${textBlock("English", row.english, false, false)}${textBlock("Persian", row.persian, true, false)}</div>
    <div class="cols" style="margin-top:.5rem">${textBlock("Meaning", row.hindi_meaning, false, false, true)}${textBlock("Meaning", row.english_meaning, false, false, true)}${textBlock("Meaning", row.persian_meaning, true, false, true)}</div>
    <hr>
    <div class="meta"><div><b>Literal translation:</b> ${row.literal ? esc(row.literal) : "—"}</div><div class="sent"><b>Sentiment:</b> ${badge}</div></div>
    <div class="foot">${esc(DATA_NAME)} · Excel row ${esc(row.excel_row)}${esc(note)}</div>
  </div>`;
}

/* --- Meaning search: e5-small model runs in the browser, all at once --- */
const THRESHOLD = SIMILARITY_THRESHOLD;
let semVecs = null;
let extractorPromise = null;
let modelReady = false;

function decodeVecs() {
  if (semVecs) return semVecs;
  const bin = atob(SEM.vecs);
  const u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  semVecs = new Int8Array(u8.buffer);
  return semVecs;
}

async function queryVector(text) {
  if (!extractorPromise) {
    extractorPromise = (async () => {
      const transformers = await import("https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.7.5");
      return await transformers.pipeline("feature-extraction", "Xenova/multilingual-e5-small", {dtype: "q8"});
    })();
  }
  try {
    const extractor = await extractorPromise;
    modelReady = true;
    const out = await extractor("query: " + text, {pooling: "mean", normalize: true});
    return Array.from(out.data);
  } catch (err) {
    extractorPromise = null;
    throw err;
  }
}

async function meaningLookup(text) {
  const q = await queryVector(text);
  const vecs = decodeVecs();
  const dim = SEM.dim;
  const candidates = [];
  for (let e = 0; e < SEM.entries.length; e++) {
    const base = e * dim;
    let dot = 0;
    for (let d = 0; d < dim; d++) dot += q[d] * vecs[base + d];
    const score = dot * SEM.scales[e];
    if (score >= THRESHOLD) candidates.push({idx: e, score});
  }
  candidates.sort((a, b) => b.score - a.score);
  const hits = [];
  const seen = new Set();
  for (const c of candidates) {
    const entry = SEM.entries[c.idx];
    if (seen.has(entry[0])) continue;
    seen.add(entry[0]);
    hits.push({row_idx: entry[0], lang: SEM_LANGS[entry[1]], matched: SEM_KINDS[entry[2]], kind: "meaning", score: c.score});
    if (hits.length === 5) break;
  }
  if (!hits.length) return {hits, row: null};
  return {hits, row: ROWS[hits[0].row_idx], score: hits[0].score, lang: hits[0].lang};
}

/* --- Gemini suggestion: needs the user's own API key, kept in this browser --- */
const GEMINI_MODEL = "gemini-flash-lite-latest";
const GEMINI_KEY_STORE = "idiom_bridge_gemini_key";

function parseJsonReply(text) {
  if (!text) return null;
  const start = text.indexOf("{");
  const end = text.lastIndexOf("}");
  if (start === -1 || end <= start) return null;
  try {
    const data = JSON.parse(text.slice(start, end + 1));
    return data && typeof data === "object" && !Array.isArray(data) ? data : null;
  } catch (err) {
    return null;
  }
}

async function geminiSuggestion(query, explanation, key) {
  const userText = explanation ? `${query} (meaning: ${explanation})` : query;
  const prompt = "You are a linguistic researcher on Hindi, English and Persian idioms. " +
    `User's idiom: '${userText}'. It can be in Hindi, English, Persian or Roman letters. ` +
    "Give the idiom with the same meaning in Hindi, English and Persian. " +
    "If you do not know an idiom in one language, leave that field empty. Do not guess.\n" +
    'Answer with JSON only: {"hindi": "...", "english": "...", "persian": "...", "meaning": "short English meaning"}';
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(GEMINI_MODEL)}:generateContent`;
  const res = await fetch(url, {
    method: "POST",
    headers: {"Content-Type": "application/json", "x-goog-api-key": key},
    body: JSON.stringify({contents: [{parts: [{text: prompt}]}], generationConfig: {temperature: 0.0}}),
  });
  if (!res.ok) throw new Error("HTTP " + res.status);
  const data = await res.json();
  const text = (data.candidates?.[0]?.content?.parts || []).map(p => p.text || "").join("").trim();
  const reply = parseJsonReply(text);
  if (!reply) return null;
  const out = {};
  for (const field of ["hindi", "english", "persian", "meaning"]) out[field] = String(reply[field] || "").trim();
  if (!out.hindi && !out.english && !out.persian) return null;
  return out;
}

function suggestionCard(s) {
  return `<div class="card"><div class="match">Suggested by Gemini (${esc(GEMINI_MODEL)}) · not in the dataset · check before you trust it</div>
    <div class="cols">${textBlock("Hindi", s.hindi, false, false)}${textBlock("English", s.english, false, false)}${textBlock("Persian", s.persian, true, false)}</div>
    ${s.meaning ? `<div class="meta" style="margin-top:.5rem"><div><b>Meaning:</b> ${esc(s.meaning)}</div></div>` : ""}
  </div>`;
}

/* --- Lookup tab --- */
const queryInput = document.getElementById("query");
const resultBox = document.getElementById("result");

/* Lookup: exact text first, then meaning in the browser, then the explanation step. */
let explainOpen = false;
let explainText = "";
let explainTimer = null;
let queryTimer = null;
let renderSeq = 0;
let currentFirstRow = null;
let currentTextHits = [];

function explainWords(text) {
  const t = String(text || "").trim();
  return t ? t.split(/\s+/).length : 0;
}

function updateExplainMsg() {
  const box = document.getElementById("explain-msg");
  if (!box) return;
  const words = explainWords(explainText);
  if (words > 50) {
    box.innerHTML = `<div class="box err">The explanation is too long. Use 50 words or less.</div>`;
  } else {
    box.innerHTML = "";
  }
}

function otherMatchesHtml(meaningHits, textHits) {
  if (currentFirstRow === null) return "";
  const seen = new Set([currentFirstRow]);
  const others = [];
  for (const hit of meaningHits) {
    const row = ROWS[hit.row_idx];
    if (seen.has(row.excel_row)) continue;
    seen.add(row.excel_row);
    others.push({row, lang: hit.lang, kind: "meaning", score: hit.score});
  }
  for (const hit of textHits) {
    const row = ROWS[hit.row_idx];
    if (seen.has(row.excel_row)) continue;
    seen.add(row.excel_row);
    others.push({row, lang: hit.lang, kind: hit.kind, score: null});
  }
  if (!others.length) return "";
  return `<details class="expander"><summary>Other close matches (${others.length})</summary>` +
    others.slice(0, 7).map(o => card(o.row, o.lang, o.kind, o.score)).join("") + `</details>`;
}

function restoreFocus() {
  const active = document.activeElement;
  const explain = document.getElementById("explain");
  if (explain && active && active.id === "explain") {
    explain.focus();
    explain.setSelectionRange(explain.value.length, explain.value.length);
  }
}

async function runExplanation(seq) {
  const box = document.getElementById("explain-result");
  if (!box) return;
  const text = explainText.trim();
  const words = explainWords(text);
  if (!text || words > 50) { box.innerHTML = ""; return; }
  box.innerHTML = `<div class="box info">Searching the dataset again with your explanation...</div>`;
  let found;
  try {
    found = await meaningLookup(text);
  } catch (err) {
    if (seq === renderSeq) box.innerHTML = `<div class="box err">The meaning model could not load. Check your internet connection and try again.</div>`;
    return;
  }
  if (seq !== renderSeq) return;
  let html = "";
  if (found.row) {
    if (currentFirstRow === null) {
      currentFirstRow = found.row.excel_row;
      html += `<div class="box info">No exact match. Showing the closest match from the dataset by cosine similarity for your explanation.</div>`;
      html += card(found.row, found.lang, "meaning", found.score);
    } else if (found.row.excel_row !== currentFirstRow) {
      html += `<div class="box info">Found another dataset match with your explanation:</div>`;
      html += card(found.row, found.lang, "meaning", found.score);
    } else {
      html += `<div class="box info">With your explanation, the model found the same match as above.</div>`;
    }
  } else if (currentFirstRow === null) {
    html += `<div class="box warn">No dataset match for your explanation at cosine similarity ${THRESHOLD} or more.</div>`;
    if (currentTextHits.length) {
      const first = currentTextHits[0];
      currentFirstRow = ROWS[first.row_idx].excel_row;
      html += `<div class="box info">No meaning match. Showing the closest matches by text.</div>`;
      html += card(ROWS[first.row_idx], first.lang, first.kind, null);
    } else {
      html += `<div class="box warn">No idiom found. Check the spelling, or try another language. Use Hindi, English or Persian script, not Roman letters. Gemini suggestions run only in the Streamlit app.</div>`;
    }
  } else {
    html += `<div class="box warn">No other dataset match for your explanation at cosine similarity ${THRESHOLD} or more. The match above is still the closest.</div>`;
  }
  box.innerHTML = html;
  restoreFocus();
}

async function renderLookup() {
  const seq = ++renderSeq;
  const query = queryInput.value.trim();
  currentFirstRow = null;
  currentTextHits = [];
  if (!query) {
    resultBox.innerHTML = `<p class="caption">The search tries exact text first, then finds the closest meaning in the dataset by cosine similarity (score at least ${THRESHOLD}). If nothing matches, the app asks for a short explanation and searches again. Part-text and spelling matches stay as a backup.</p>`;
    return;
  }
  const textHits = search(query);
  const exactHits = textHits.filter(h => h.kind === "exact");
  let meaningHits = [];
  let html = "";
  let askExplain = false;
  let semError = "";

  if (exactHits.length) {
    const first = exactHits[0];
    currentFirstRow = ROWS[first.row_idx].excel_row;
    html += card(ROWS[first.row_idx], first.lang, "exact", null);
  } else {
    currentTextHits = textHits;
    resultBox.innerHTML = `<div class="box info">Searching the dataset by meaning...${modelReady ? "" : " The first search downloads the model (about 120 MB)."}</div>`;
    let found = null;
    try {
      found = await meaningLookup(query);
    } catch (err) {
      semError = String((err && err.message) || err);
    }
    if (seq !== renderSeq) return;
    if (semError) {
      html += `<div class="box err">The meaning model could not load. Check your internet connection and try again.</div>`;
      if (textHits.length) {
        const first = textHits[0];
        currentFirstRow = ROWS[first.row_idx].excel_row;
        html += `<div class="box info">Showing the closest matches by text.</div>`;
        html += card(ROWS[first.row_idx], first.lang, first.kind, null);
      }
    } else {
      meaningHits = found.hits;
      if (found.row) {
        currentFirstRow = found.row.excel_row;
        html += `<div class="box info">No exact match. Showing the closest match from the dataset by cosine similarity (e5-small, in your browser).</div>`;
        html += card(found.row, found.lang, "meaning", found.score);
        html += `<button type="button" class="btn" id="explain-btn">Wrong answer? Add an explanation</button>`;
        askExplain = explainOpen;
      } else {
        if (!explainText.trim()) {
          html += `<div class="box info">No dataset match at cosine similarity ${THRESHOLD} or more. Add a short explanation of the idiom (50 words or less). The model will search the dataset again with it.</div>`;
        }
        askExplain = true;
      }
    }
  }

  if (askExplain) {
    html += `<label class="field" for="explain" style="margin-top:.75rem">Explain the idiom (50 words or less)</label>`
      + `<input type="text" id="explain" placeholder="Write the meaning of the idiom in one short sentence" autocomplete="off" value="${esc(explainText)}">`
      + `<div id="explain-msg"></div><div id="explain-result"></div>`;
  }
  html += otherMatchesHtml(meaningHits, textHits);
  if (!exactHits.length && !semError) {
    const used = explainText.trim() ? " and your explanation" : "";
    html += `<details class="expander" id="gemini-box" style="margin-top:.75rem"><summary>Gemini suggestion (not in the dataset)</summary>`
      + `<p class="caption">If the dataset match is wrong or missing, Gemini can suggest idioms in the three languages. It reads your idiom${used}. It needs your own free Gemini API key; the key stays in this browser.</p>`
      + `<label class="field" for="gemini-key">Gemini API key</label>`
      + `<input type="password" id="gemini-key" placeholder="Paste your Gemini API key" autocomplete="off">`
      + `<div class="actions" style="margin-top:.5rem"><button type="button" class="btn primary" id="gemini-btn">Ask Gemini for idioms with this meaning</button></div>`
      + `<div id="gemini-result"></div></details>`;
  }
  resultBox.innerHTML = html;
  const keyInput = document.getElementById("gemini-key");
  if (keyInput) {
    try { keyInput.value = localStorage.getItem(GEMINI_KEY_STORE) || ""; } catch (err) {}
  }
  updateExplainMsg();
  const words = explainWords(explainText);
  if (askExplain && explainText.trim() && words <= 50) {
    await runExplanation(seq);
  }
}

function randomIdiom() {
  const row = ROWS[Math.floor(Math.random() * ROWS.length)];
  if (row.english) return row.english;
  if (row.hindi) return row.hindi;
  const variants = persianVariants(row.persian);
  return variants.length ? variants[0] : "";
}

resultBox.addEventListener("click", async event => {
  if (event.target.id === "explain-btn") {
    explainOpen = true;
    renderLookup();
    setTimeout(() => {
      const input = document.getElementById("explain");
      if (input) input.focus();
    }, 0);
  } else if (event.target.id === "gemini-btn") {
    const keyInput = document.getElementById("gemini-key");
    let key = (keyInput ? keyInput.value : "").trim();
    if (!key) {
      try { key = (localStorage.getItem(GEMINI_KEY_STORE) || "").trim(); } catch (err) {}
    }
    const box = document.getElementById("gemini-result");
    if (!key) {
      box.innerHTML = `<div class="box err">Paste your Gemini API key first. You can get a free key from Google AI Studio (aistudio.google.com).</div>`;
      return;
    }
    try { localStorage.setItem(GEMINI_KEY_STORE, key); } catch (err) {}
    const query = queryInput.value.trim();
    const explanation = explainText.trim();
    box.innerHTML = `<div class="box info">Asking Gemini for idioms with this meaning...</div>`;
    try {
      const suggestion = await geminiSuggestion(query, explanation, key);
      if (suggestion) {
        box.innerHTML = `<div class="box info">Gemini answered. These idioms are not checked by the dataset.</div>` + suggestionCard(suggestion);
      } else {
        box.innerHTML = `<div class="box warn">Gemini gave no idiom for this meaning.</div>`;
      }
    } catch (err) {
      const msg = String((err && err.message) || err);
      box.innerHTML = `<div class="box err">Gemini request failed (${esc(msg)}). Check the key and your internet connection, or try again later.</div>`;
    }
  }
});

resultBox.addEventListener("input", event => {
  if (event.target.id === "gemini-key") {
    try { localStorage.setItem(GEMINI_KEY_STORE, event.target.value.trim()); } catch (err) {}
    return;
  }
  if (event.target.id === "explain") {
    explainText = event.target.value;
    updateExplainMsg();
    clearTimeout(explainTimer);
    const words = explainWords(explainText);
    const box = document.getElementById("explain-result");
    if (!explainText.trim() || words > 50) {
      if (box) box.innerHTML = "";
      return;
    }
    const seq = renderSeq;
    explainTimer = setTimeout(() => runExplanation(seq), 600);
  }
});

queryInput.addEventListener("input", () => {
  explainOpen = false;
  explainText = "";
  clearTimeout(explainTimer);
  clearTimeout(queryTimer);
  renderSeq++;
  queryTimer = setTimeout(renderLookup, 350);
});
document.getElementById("random").addEventListener("click", () => {
  queryInput.value = randomIdiom();
  explainOpen = false;
  explainText = "";
  clearTimeout(explainTimer);
  clearTimeout(queryTimer);
  renderLookup();
});

/* --- Quiz tab --- */
const srcSelect = document.getElementById("src-lang");
const tgtSelect = document.getElementById("tgt-lang");
const quizBox = document.getElementById("quiz");
const quizState = {score: 0, total: 0, streak: 0, q: null, answered: false, chosen: null, dir: ""};

function shuffle(list) {
  for (let i = list.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [list[i], list[j]] = [list[j], list[i]];
  }
  return list;
}

function quizPool(sourceLang, targetLang) {
  const pool = [];
  for (const row of ROWS) {
    let src = row[FIELD[sourceLang]];
    let tgt = row[FIELD[targetLang]];
    if (sourceLang === "Persian" && src) {
      const variants = persianVariants(src);
      src = variants.length ? variants[0] : "";
    }
    if (targetLang === "Persian" && tgt) {
      const variants = persianVariants(tgt);
      tgt = variants.length ? variants[0] : "";
    }
    if (src && tgt) pool.push({row, src: src.trim(), tgt: tgt.trim()});
  }
  return pool;
}

function newQuestion(sourceLang, targetLang) {
  const pool = quizPool(sourceLang, targetLang);
  if (pool.length < 4) return null;
  const pick = pool[Math.floor(Math.random() * pool.length)];
  const choices = [];
  const seen = new Set([pick.tgt]);
  const others = shuffle(pool.filter(p => p.tgt !== pick.tgt));
  for (const o of others) {
    if (seen.has(o.tgt)) continue;
    seen.add(o.tgt);
    choices.push(o.tgt);
    if (choices.length === 3) break;
  }
  if (choices.length < 3) return null;
  const options = shuffle([pick.tgt, ...choices]);
  return {sourceLang, targetLang, source: pick.src, answer: pick.tgt, options, row: pick.row};
}

function renderQuiz() {
  const sourceLang = srcSelect.value;
  const targetLang = tgtSelect.value;
  if (sourceLang === targetLang) {
    quizBox.innerHTML = `<div class="box info">Pick two different languages.</div>`;
    return;
  }
  const direction = sourceLang + ">" + targetLang;
  if (quizState.dir !== direction || quizState.q === null) {
    quizState.q = newQuestion(sourceLang, targetLang);
    quizState.dir = direction;
    quizState.answered = false;
    quizState.chosen = null;
  }
  const q = quizState.q;
  if (q === null) {
    quizBox.innerHTML = `<div class="box warn">Not enough rows for this language pair.</div>`;
    return;
  }
  let html = `<div class="metrics">
    <div class="metric"><div class="lab">Score</div><div class="val">${quizState.score}/${quizState.total}</div></div>
    <div class="metric"><div class="lab">Correct</div><div class="val">${quizState.score}</div></div>
    <div class="metric"><div class="lab">Streak</div><div class="val">${quizState.streak}</div></div>
  </div>`;
  html += `<div class="prompt"><b>Which ${esc(targetLang)} idiom matches this ${esc(sourceLang)} idiom?</b></div>`;
  html += `<div class="card"><div class="cols" style="grid-template-columns:1fr">${textBlock(sourceLang, q.source, sourceLang === "Persian", true)}</div></div>`;
  html += `<div class="opts">`;
  q.options.forEach((option, i) => {
    let cls = "";
    if (quizState.answered) {
      if (option === q.answer) cls = " correct";
      else if (option === quizState.chosen) cls = " wrong";
    }
    html += `<button type="button" data-opt="${i}"${quizState.answered ? " disabled" : ""} class="${cls.trim()}">${esc(option)}</button>`;
  });
  html += `</div>`;
  if (quizState.answered) {
    html += quizState.chosen === q.answer
      ? `<div class="box ok">Correct!</div>`
      : `<div class="box err">Not quite. See the correct answer below.</div>`;
    html += card(q.row, null, null, null);
    html += `<div class="actions">
      <button type="button" class="btn primary" id="quiz-next">Next question</button>
      <button type="button" class="btn" id="quiz-reset">Reset score</button>
    </div>`;
  }
  quizBox.innerHTML = html;
}

quizBox.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  const q = quizState.q;
  if (button.dataset.opt !== undefined && !quizState.answered) {
    const option = q.options[Number(button.dataset.opt)];
    quizState.chosen = option;
    quizState.answered = true;
    quizState.total += 1;
    if (option === q.answer) {
      quizState.score += 1;
      quizState.streak += 1;
    } else {
      quizState.streak = 0;
    }
    renderQuiz();
  } else if (button.id === "quiz-next") {
    quizState.q = newQuestion(srcSelect.value, tgtSelect.value);
    quizState.answered = false;
    quizState.chosen = null;
    renderQuiz();
  } else if (button.id === "quiz-reset") {
    quizState.score = 0;
    quizState.total = 0;
    quizState.streak = 0;
    quizState.answered = false;
    quizState.chosen = null;
    renderQuiz();
  }
});

srcSelect.addEventListener("change", renderQuiz);
tgtSelect.addEventListener("change", renderQuiz);
tgtSelect.value = "Persian";  // same start as app.py (Hindi -> Persian)

/* --- Tabs --- */
const tabLookup = document.getElementById("tab-lookup");
const tabQuiz = document.getElementById("tab-quiz");
const panelLookup = document.getElementById("panel-lookup");
const panelQuiz = document.getElementById("panel-quiz");

function showTab(which) {
  const lookup = which === "lookup";
  tabLookup.classList.toggle("active", lookup);
  tabQuiz.classList.toggle("active", !lookup);
  tabLookup.setAttribute("aria-selected", String(lookup));
  tabQuiz.setAttribute("aria-selected", String(!lookup));
  panelLookup.hidden = !lookup;
  panelQuiz.hidden = lookup;
  if (lookup) renderLookup();
  else renderQuiz();
}

tabLookup.addEventListener("click", () => showTab("lookup"));
tabQuiz.addEventListener("click", () => showTab("quiz"));

renderLookup();
</script>
</body>
</html>
"""


def main() -> int:
    rows = load_rows(DATA_FILE)
    data_json = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    semantic = build_semantic(rows)
    sem_json = json.dumps(semantic, ensure_ascii=False, separators=(",", ":"))
    html = (
        TEMPLATE.replace("__ROWS_JSON__", data_json)
        .replace("__SEM_JSON__", sem_json)
        .replace("__THRESHOLD__", str(SIMILARITY_THRESHOLD))
        .replace("__DATA_NAME__", DATA_FILE.name)
    )
    OUT_FILE.write_text(html, encoding="utf-8")
    print(f"Rows: {len(rows)}, meaning entries: {len(semantic['entries'])}")
    print(f"Wrote {OUT_FILE.name} ({OUT_FILE.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
