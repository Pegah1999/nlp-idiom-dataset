"""Smoke and logic tests for the Idiom Bridge app.

Run:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402


class NormalizeTests(unittest.TestCase):
    def test_case_and_spaces(self):
        self.assertEqual(app.normalize("  To   CAST Pearls "), "to cast pearls")

    def test_arabic_letters_become_persian(self):
        self.assertEqual(app.normalize("كتاب"), app.normalize("کتاب"))

    def test_diacritics_and_joiners_removed(self):
        self.assertEqual(app.normalize("زبان‌ها"), app.normalize("زبانها"))

    def test_punctuation_removed(self):
        self.assertEqual(app.normalize("जैसी करनी, वैसी भरनी"), app.normalize("जैसी करनी वैसी भरनी"))

    def test_empty(self):
        self.assertEqual(app.normalize(None), "")


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = app.load_rows(str(app.DATA_FILE), app.DATA_FILE.stat().st_mtime)
        cls.index = app.build_index(cls.rows)

    def test_dataset_has_rows(self):
        self.assertGreater(len(self.rows), 0)

    def test_every_row_has_all_three_languages(self):
        for row in self.rows:
            self.assertTrue(row["hindi"], row)
            self.assertTrue(row["english"], row)
            self.assertTrue(row["persian"], row)

    def test_excel_row_count_matches(self):
        wb = openpyxl.load_workbook(app.DATA_FILE, data_only=True)
        ws = wb["Sheet1"]
        expected = sum(1 for r in ws.iter_rows(min_row=2, values_only=True) if any(r[:3]))
        self.assertEqual(len(self.rows), expected)

    def test_concept_ids_unique(self):
        wb = openpyxl.load_workbook(app.DATA_FILE, data_only=True)
        ws = wb["Sheet1"]
        ids = [r[5] for r in ws.iter_rows(min_row=2, values_only=True) if any(r[:3])]
        self.assertEqual(len(ids), len(set(ids)))

    def test_persian_variants_split(self):
        self.assertEqual(app.persian_variants("یک | دو / سه"), ["یک", "دو", "سه"])
        self.assertEqual(app.persian_variants(""), [])
        self.assertEqual(app.persian_variants(None), [])

    def test_index_has_all_languages(self):
        langs = {lang for _key, lang, _i in self.index}
        self.assertEqual(langs, {"Hindi", "English", "Persian"})


class SearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = app.load_rows(str(app.DATA_FILE), app.DATA_FILE.stat().st_mtime)
        cls.index = app.build_index(cls.rows)

    def test_exact_english(self):
        row = next(r for r in self.rows if "pearls before swine" in r["english"].lower())
        hits = app.search(row["english"], self.index, self.rows)
        self.assertTrue(hits)
        self.assertEqual(hits[0]["kind"], "exact")
        self.assertEqual(hits[0]["row"]["excel_row"], row["excel_row"])

    def test_exact_hindi(self):
        row = next(r for r in self.rows if r["hindi"])
        hits = app.search(row["hindi"], self.index, self.rows)
        self.assertEqual(hits[0]["kind"], "exact")
        self.assertEqual(hits[0]["row"]["excel_row"], row["excel_row"])

    def test_empty_query(self):
        self.assertEqual(app.search("   ", self.index, self.rows), [])

    def test_close_and_fuzzy_do_not_crash(self):
        row = next(r for r in self.rows if r["english"])
        text = row["english"]
        for query in (text[: max(3, len(text) // 2)], text + "x"):
            hits = app.search(query, self.index, self.rows)
            self.assertIsInstance(hits, list)

    def test_unrelated_query_has_no_exact(self):
        hits = app.search("zzzz qqqq xxxx", self.index, self.rows)
        self.assertTrue(all(h["kind"] != "exact" for h in hits))


class FakeModel:
    def __init__(self, vector):
        self.vector = np.asarray(vector, dtype=float)
        self.vector = self.vector / np.linalg.norm(self.vector)

    def encode(self, _texts, **_kwargs):
        return [self.vector]


class MeaningSearchTests(unittest.TestCase):
    def make_semantic(self, query_vec, emb_vec):
        return {
            "model": FakeModel(query_vec),
            "query_prefix": "query: ",
            "entries": [
                {"row_idx": 0, "lang": "English", "kind": "meaning"},
                {"row_idx": 1, "lang": "Hindi", "kind": "idiom"},
            ],
            "embeddings": np.asarray(emb_vec, dtype=float),
        }

    def test_match_above_threshold(self):
        semantic = self.make_semantic([1.0, 0.0], [[1.0, 0.0], [0.0, 1.0]])
        hits = app.meaning_search("some meaning", semantic)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["row_idx"], 0)
        self.assertGreaterEqual(hits[0]["score"], app.SIMILARITY_THRESHOLD)

    def test_match_below_threshold_is_dropped(self):
        # Orthogonal vectors give score 0, below the threshold.
        semantic = self.make_semantic([1.0, 0.0], [[0.0, 1.0], [0.0, -1.0]])
        self.assertEqual(app.meaning_search("some meaning", semantic), [])

    def test_no_semantic(self):
        self.assertEqual(app.meaning_search("anything", None), [])

    def test_same_row_shown_once(self):
        semantic = self.make_semantic(
            [1.0, 0.0], [[1.0, 0.0], [0.9, 0.1]]
        )
        semantic["entries"][1]["row_idx"] = 0
        hits = app.meaning_search("some meaning", semantic)
        self.assertEqual(len(hits), 1)


class LlmParsingTests(unittest.TestCase):
    def test_parse_json_reply(self):
        self.assertEqual(app.parse_json_reply('{"choice": 1, "reason": "ok"}')["choice"], 1)
        self.assertEqual(app.parse_json_reply('Here: {"choice": null} done')["choice"], None)
        self.assertIsNone(app.parse_json_reply("no json"))
        self.assertIsNone(app.parse_json_reply(None))
        self.assertIsNone(app.parse_json_reply("{bad json}"))

    def test_llm_pick_valid(self):
        candidates = [({"hindi": "a", "english": "b", "persian": "c", "meaning_en": "d"}, 0.8)]
        with mock.patch.object(app, "call_llm", return_value='{"choice": 1, "reason": "same"}'):
            out = app.llm_pick("q", candidates, {"provider": "gemini", "model": "m", "key": "k"})
        self.assertEqual(out, {"choice": 1, "reason": "same"})

    def test_llm_pick_none_and_bad_choice(self):
        candidates = [({"hindi": "a", "english": "b", "persian": "c", "meaning_en": "d"}, 0.8)]
        for reply in ('{"choice": null, "reason": "no"}', '{"choice": 5}', '{"choice": true}'):
            with mock.patch.object(app, "call_llm", return_value=reply):
                out = app.llm_pick("q", candidates, {"provider": "gemini", "model": "m", "key": "k"})
            self.assertIsNotNone(out)
            self.assertIsNone(out["choice"], reply)
        with mock.patch.object(app, "call_llm", return_value="garbage"):
            self.assertIsNone(app.llm_pick("q", candidates, {"provider": "gemini", "model": "m", "key": "k"}))

    def test_llm_pick_string_digit(self):
        candidates = [({"hindi": "a", "english": "b", "persian": "c", "meaning_en": "d"}, 0.8)]
        with mock.patch.object(app, "call_llm", return_value='{"choice": "1", "reason": "x"}'):
            out = app.llm_pick("q", candidates, {"provider": "gemini", "model": "m", "key": "k"})
        self.assertEqual(out["choice"], 1)

    def test_llm_suggest(self):
        reply = '{"hindi": "ह", "english": "E", "persian": "پ", "meaning": "m"}'
        with mock.patch.object(app, "call_llm", return_value=reply):
            out = app.llm_suggest("q", {"provider": "gemini", "model": "m", "key": "k"})
        self.assertEqual(out["english"], "E")
        with mock.patch.object(app, "call_llm", return_value='{"hindi": "", "english": "", "persian": ""}'):
            self.assertIsNone(app.llm_suggest("q", {"provider": "gemini", "model": "m", "key": "k"}))

    def test_llm_config_reads_env(self):
        keys = []
        for spec in app.LLM_PROVIDERS.values():
            keys += [spec["env"], spec["model_env"]]
        clean = {k: v for k, v in os.environ.items() if k not in keys}
        with mock.patch.object(app, "load_env_file"), mock.patch.dict(os.environ, clean, clear=True):
            self.assertIsNone(app.llm_config())
        with mock.patch.object(app, "load_env_file"), mock.patch.dict(os.environ, {**clean, "GEMINI_API_KEY": "test-key"}, clear=True):
            cfg = app.llm_config()
        self.assertEqual(cfg["provider"], "gemini")
        self.assertEqual(cfg["key"], "test-key")


class QuizTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = app.load_rows(str(app.DATA_FILE), app.DATA_FILE.stat().st_mtime)

    def test_all_directions_have_pool(self):
        for src in app.LANGS:
            for tgt in app.LANGS:
                if src != tgt:
                    self.assertGreaterEqual(len(app.quiz_pool(self.rows, src, tgt)), 4, (src, tgt))

    def test_new_question_shape(self):
        for _ in range(20):
            q = app.new_question(self.rows, "Hindi", "Persian")
            self.assertIsNotNone(q)
            self.assertIn(q["answer"], q["options"])
            self.assertEqual(len(q["options"]), 4)
            self.assertEqual(len(set(q["options"])), 4)
            self.assertTrue(q["source"])

    def test_model_source(self):
        self.assertEqual(
            app.model_source("e5-small (no fine-tuning)"),
            "intfloat/multilingual-e5-small",
        )

    def test_random_idiom_not_empty(self):
        for _ in range(20):
            self.assertTrue(app.random_idiom(self.rows))


class AppSmokeTests(unittest.TestCase):
    """Run app.py with Streamlit's test runner. No model and no LLM are used."""

    @classmethod
    def setUpClass(cls):
        # Make sentence-transformers look missing, so meaning search is off in tests.
        cls.patcher = mock.patch.dict(sys.modules, {"sentence_transformers": None})
        cls.patcher.start()
        cls.clean_env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "DEEPSEEK_API_KEY")}
        # Empty values block the .env file, so tests never call a real LLM.
        cls.clean_env["GEMINI_API_KEY"] = ""
        cls.clean_env["DEEPSEEK_API_KEY"] = ""
        app.load_rows.clear()
        app.load_semantic_index.clear()

    @classmethod
    def tearDownClass(cls):
        cls.patcher.stop()
        app.load_rows.clear()
        app.load_semantic_index.clear()

    def new_app(self):
        with mock.patch.dict(os.environ, self.clean_env, clear=True):
            at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
            at.run()
        return at

    def test_app_starts(self):
        at = self.new_app()
        self.assertFalse(at.exception, at.exception)
        self.assertTrue(any("Idiom Bridge" in t.value for t in at.title))
        sidebar_text = " ".join(str(m.value) for m in at.sidebar.markdown)
        self.assertIn(str(len(app.load_rows(str(app.DATA_FILE), app.DATA_FILE.stat().st_mtime))), sidebar_text)
        sidebar_caption = " ".join(str(c.value) for c in at.sidebar.caption)
        self.assertIn("Meaning search is off", sidebar_caption)
        # No query yet: the page shows the help text.
        self.assertTrue(at.caption)

    def test_exact_match_shows_card(self):
        at = self.new_app()
        at.text_input(key="query_input").set_value("To cast pearls before swine")
        at.run()
        self.assertFalse(at.exception, at.exception)
        texts = " ".join(str(c.value) for c in at.caption) + " ".join(str(m.value) for m in at.markdown)
        self.assertIn("exact text match from the dataset", texts)
        self.assertIn("To cast pearls before swine", texts)

    def test_no_match_asks_for_explanation(self):
        at = self.new_app()
        at.text_input(key="query_input").set_value("zzzz qqqq xxxx")
        at.run()
        self.assertFalse(at.exception, at.exception)
        labels = [ti.label for ti in at.text_input]
        self.assertIn("Explain the idiom (50 words or less)", labels)
        infos = " ".join(str(i.value) for i in at.info)
        self.assertIn("No dataset match", infos)

    def test_long_explanation_is_rejected(self):
        at = self.new_app()
        at.text_input(key="query_input").set_value("zzzz qqqq xxxx")
        at.run()
        at.text_input(key="explain_text").set_value("word " * 51)
        at.run()
        self.assertFalse(at.exception, at.exception)
        errors = " ".join(str(e.value) for e in at.error)
        self.assertIn("too long", errors.lower())

    def test_quiz_question_and_answer(self):
        at = self.new_app()
        q = at.session_state["quiz_q"]
        self.assertIsNotNone(q)
        self.assertEqual(len(q["options"]), 4)
        # Click the correct option button.
        clicked = False
        for btn in at.button:
            if btn.label == q["answer"] and not btn.disabled:
                btn.click().run()
                clicked = True
                break
        self.assertTrue(clicked)
        self.assertFalse(at.exception, at.exception)
        self.assertEqual(at.session_state["total"], 1)
        self.assertEqual(at.session_state["score"], 1)
        self.assertTrue(any("Correct!" in str(s.value) for s in at.success))
        # Reset score works.
        reset = next(b for b in at.button if b.label == "Reset score")
        reset.click().run()
        self.assertEqual(at.session_state["score"], 0)
        self.assertEqual(at.session_state["total"], 0)


if __name__ == "__main__":
    unittest.main()
