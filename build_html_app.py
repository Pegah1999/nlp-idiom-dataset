#!/usr/bin/env python3
"""Build a standalone HTML copy of the app (Idiom_Bridge_app.html).

Run from the project folder:
    python3 build_html_app.py

The page opens in any browser, with no Python and no server. It has the same
look as app.py and the same text search and quiz. It has no model, so the
meaning search runs only in the Streamlit app.
"""

from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "Dataset_v13.xlsx"
OUT_FILE = ROOT / "Idiom_Bridge_app.html"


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
      <option>e5-small (fine-tuned)</option>
      <option>e5-base (fine-tuned)</option>
      <option>LaBSE (fine-tuned)</option>
    </select>
    <div class="note">This is a static copy of the app. It has no Python, no meaning model and no Gemini, so the meaning search, the explanation step and the Gemini suggestion run only in the Streamlit app (<code>app.py</code>). The exact, close and spelling match below work here.</div>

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
const DATA_NAME = "__DATA_NAME__";
const LANGS = ["Hindi", "English", "Persian"];
const FIELD = {Hindi: "hindi", English: "english", Persian: "persian"};
const SENTIMENT_BADGE = {positive: "🟢 positive", negative: "🔴 negative", neutral: "⚪ neutral"};
const MATCH_LABEL = {exact: "exact match", close: "close match", fuzzy: "closest match"};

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

/* --- Lookup tab --- */
const queryInput = document.getElementById("query");
const resultBox = document.getElementById("result");

/* Explanation step: same screen as app.py, but the search with the model runs only there. */
let explainOpen = false;
let explainText = "";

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
  } else if (words > 0) {
    box.innerHTML = `<div class="box info">In the Streamlit app the meaning model searches the dataset again with this explanation. Gemini answers only if the dataset still has no match. This static copy has no model, so the search does not run here.</div>`;
  } else {
    box.innerHTML = "";
  }
}

function renderLookup() {
  const query = queryInput.value;
  if (!query.trim()) {
    resultBox.innerHTML = `<p class="caption">The search tries exact text first, then part of the text, then spelling similarity. Meaning search, the explanation step and Gemini run only in the Streamlit app.</p>`;
    return;
  }
  const textHits = search(query);
  const exactHits = textHits.filter(h => h.kind === "exact");
  let html = "";
  let firstRow = null;
  let askExplain = false;
  if (exactHits.length) {
    const first = exactHits[0];
    firstRow = ROWS[first.row_idx].excel_row;
    html += card(ROWS[first.row_idx], first.lang, "exact", null);
  } else if (textHits.length) {
    const first = textHits[0];
    firstRow = ROWS[first.row_idx].excel_row;
    html += `<div class="box info">No exact match. Showing the closest matches.</div>`;
    html += card(ROWS[first.row_idx], first.lang, first.kind, null);
    html += `<button type="button" class="btn" id="explain-btn">Wrong answer? Add an explanation</button>`;
    askExplain = explainOpen;
  } else {
    html += `<div class="box info">No dataset match found here. In the Streamlit app the meaning model searches next.</div>`;
    askExplain = true;
  }
  if (askExplain) {
    html += `<label class="field" for="explain" style="margin-top:.75rem">Explain the idiom (50 words or less)</label>`
      + `<input type="text" id="explain" placeholder="Write the meaning of the idiom in one short sentence" autocomplete="off" value="${esc(explainText)}">`
      + `<div id="explain-msg"></div>`;
  }
  if (firstRow !== null) {
    const seen = new Set([firstRow]);
    const others = [];
    for (const hit of textHits) {
      const row = ROWS[hit.row_idx];
      if (seen.has(row.excel_row)) continue;
      seen.add(row.excel_row);
      others.push({row, lang: hit.lang, kind: hit.kind});
    }
    if (others.length) {
      html += `<details class="expander"><summary>Other close matches (${others.length})</summary>` +
        others.slice(0, 7).map(o => card(o.row, o.lang, o.kind, null)).join("") + `</details>`;
    }
  }
  resultBox.innerHTML = html;
  updateExplainMsg();
}

function randomIdiom() {
  const row = ROWS[Math.floor(Math.random() * ROWS.length)];
  if (row.english) return row.english;
  if (row.hindi) return row.hindi;
  const variants = persianVariants(row.persian);
  return variants.length ? variants[0] : "";
}

resultBox.addEventListener("click", event => {
  if (event.target.id === "explain-btn") {
    explainOpen = true;
    renderLookup();
    const input = document.getElementById("explain");
    if (input) input.focus();
  }
});

resultBox.addEventListener("input", event => {
  if (event.target.id === "explain") {
    explainText = event.target.value;
    updateExplainMsg();
  }
});

queryInput.addEventListener("input", () => {
  explainOpen = false;
  explainText = "";
  renderLookup();
});
document.getElementById("random").addEventListener("click", () => {
  queryInput.value = randomIdiom();
  explainOpen = false;
  explainText = "";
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
    html = TEMPLATE.replace("__ROWS_JSON__", data_json).replace("__DATA_NAME__", DATA_FILE.name)
    OUT_FILE.write_text(html, encoding="utf-8")
    print(f"Rows: {len(rows)}")
    print(f"Wrote {OUT_FILE.name} ({OUT_FILE.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
