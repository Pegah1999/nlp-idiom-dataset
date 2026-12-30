#!/usr/bin/env python3
"""Check the Colab notebook without training and without downloading models.

Run from the project folder:
    python validate_notebook.py

You can also name the notebook and the dataset file:
    python validate_notebook.py e5-base_LaBSE_colab.ipynb Dataset_v9.json

The checks:
- the notebook is valid JSON and every code cell compiles
- the data cell gives the same split and the same training pairs as before
- evaluate() returns 6 directions + macro_avg, and the numbers match a
  reference calculation with a fake model (no real model is loaded)
- the two run_model() calls keep the agreed model names and settings

Exit code 0 means all checks passed. Exit code 1 means at least one failed.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sys
import types
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
DEFAULT_NOTEBOOK = ROOT / "e5-base_LaBSE_colab.ipynb"
DEFAULT_DATA = ROOT / "Dataset_v9.json"

# Expected results of the data cell. Change these only when you change the
# dataset or the split on purpose.
EXPECTED_RECORDS = 1803
EXPECTED_CONCEPTS = 525
EXPECTED_TRAIN = 420
EXPECTED_TEST = 105
EXPECTED_PAIRS = 1260
EXPECTED_FIRST_PAIR = (
    "अंधों में काना राजा",
    "In the land of the blind, the one-eyed man is king",
)
EXPECTED_LAST_PAIR = ("مگر شش ماهه به دنیا آمدی؟", "क्या तुम कल पैदा हुए हो?")
EXPECTED_TEST_FIRST = "concept_005"
EXPECTED_TEST_LAST = "concept_505"

# Expected settings of the two run_model() calls.
EXPECTED_CALLS = [
    {
        "model_name": "intfloat/multilingual-e5-base",
        "short_name": "multilingual-e5-base-finetuned",
        "prefix": "query: ",
        "batch_size": 32,
        "grad_accum": 1,
        "epochs": 4,
        "lr": 2e-5,
    },
    {
        "model_name": "sentence-transformers/LaBSE",
        "short_name": "LaBSE-finetuned",
        "prefix": "",
        "batch_size": 16,
        "grad_accum": 2,
        "epochs": 4,
        "lr": 2e-5,
    },
]

# Lines that must stay in the evaluation/training cell.
EVAL_MARKERS = (
    "MultipleNegativesRankingLoss",
    "model.max_seq_length = 64",
    "model.save_pretrained",
    "seed=42",
    "warmup_steps",
)

# Output files that the results cell must write.
RESULT_FILES = ("results_summary.csv", "results_per_direction.json")

DIM = 16


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(f"ERROR {message}")

    def check(self, condition: bool, message: str) -> bool:
        if not condition:
            self.error(message)
        return bool(condition)

    def show(self) -> None:
        for line in self.errors:
            print(line)


def cell_source(cell: dict) -> str:
    src = cell.get("source", "")
    return "".join(src) if isinstance(src, list) else str(src)


def strip_magics(source: str) -> str:
    """Remove Colab lines such as !pip install and %matplotlib."""
    lines = []
    for line in source.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("!") or stripped.startswith("%"):
            continue
        lines.append(line)
    return "\n".join(lines)


def find_cell(code_cells: list[tuple[int, str]], test, what: str, report: Report):
    found = [(i, src) for i, src in code_cells if test(src)]
    if not found:
        report.error(f"cannot find the {what}")
        return None
    if len(found) > 1:
        report.error(f"found more than one {what} (cells {[i for i, _ in found]})")
        return None
    return found[0]


def text_vec(text: str) -> np.ndarray:
    """A fixed pseudo-random unit vector for one text."""
    seed = int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16)
    vec = np.random.RandomState(seed).randn(DIM)
    return vec / np.linalg.norm(vec)


class FakeModel:
    """A model that needs no download. It gives each text a fixed vector."""

    def encode(self, texts, **kwargs):
        return np.array([text_vec(text) for text in texts], dtype="float64")


def reference_scores(concepts: dict, test_ids: list, langs: tuple, prefix: str) -> dict:
    """Independent calculation of the Top-1 and Top-3 scores for FakeModel."""
    results = {}
    all_ids = list(concepts)
    for src in langs:
        for tgt in langs:
            if src == tgt:
                continue
            query_cids, queries = [], []
            for cid in test_ids:
                for text in concepts[cid][src]:
                    query_cids.append(cid)
                    queries.append(prefix + text)
            cand_cids, candidates = [], []
            for cid in all_ids:
                for text in concepts[cid][tgt]:
                    cand_cids.append(cid)
                    candidates.append(prefix + text)

            q = np.array([text_vec(t) for t in queries])
            c = np.array([text_vec(t) for t in candidates])
            top3 = np.argsort(-(q @ c.T), axis=1)[:, :3]
            cand_cids = np.array(cand_cids)
            results[f"{src}->{tgt}"] = {
                "top1": float(np.mean([cand_cids[row[0]] == cid for row, cid in zip(top3, query_cids)])),
                "top3": float(np.mean([cid in cand_cids[row] for row, cid in zip(top3, query_cids)])),
            }
    results["macro_avg"] = {
        "top1": float(np.mean([v["top1"] for k, v in results.items() if k != "macro_avg"])),
        "top3": float(np.mean([v["top3"] for k, v in results.items() if k != "macro_avg"])),
    }
    return results


def check_code_cells(nb: dict, report: Report) -> list[tuple[int, str]]:
    cells = nb.get("cells")
    if not isinstance(cells, list) or not cells:
        report.error("the notebook has no cells")
        return []

    code_cells: list[tuple[int, str]] = []
    for i, cell in enumerate(cells):
        if not isinstance(cell, dict):
            report.error(f"cell {i}: must be an object")
            continue
        if cell.get("cell_type") != "code":
            continue
        source = strip_magics(cell_source(cell))
        try:
            compile(source, f"cell {i}", "exec")
        except SyntaxError as exc:
            report.error(f"cell {i}: Python syntax error at line {exc.lineno}: {exc.msg}")
            continue
        code_cells.append((i, source))

    if not code_cells:
        report.error("the notebook has no code cells")
    return code_cells


def check_data_cell(code_cells, data_path: Path, report: Report) -> dict | None:
    """Run the data/split cell with the local dataset and check its output."""
    found = find_cell(
        code_cells,
        lambda s: "def build_pairs" in s and "train_pairs" in s,
        "data/split cell (needs build_pairs and train_pairs)",
        report,
    )
    if found is None:
        return None
    index, source = found

    ns = {"__name__": "__notebook__", "DATA_PATH": data_path}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, f"cell {index}", "exec"), ns)
    except Exception as exc:  # noqa: BLE001 - show any run error to the user
        report.error(f"cell {index}: data/split cell failed: {type(exc).__name__}: {exc}")
        return None
    return ns


def check_split(ns: dict, report: Report) -> None:
    records = ns["records"]
    concepts = ns["concepts"]
    train_ids = ns["train_ids"]
    test_ids = ns["test_ids"]
    train_pairs = ns["train_pairs"]
    pair_cycle = tuple(tuple(p) for p in ns["PAIR_CYCLE"])

    before = len(report.errors)
    report.check(len(records) == EXPECTED_RECORDS,
                 f"records: expected {EXPECTED_RECORDS}, found {len(records)}")
    report.check(len(concepts) == EXPECTED_CONCEPTS,
                 f"concepts: expected {EXPECTED_CONCEPTS}, found {len(concepts)}")
    report.check(len(train_ids) == EXPECTED_TRAIN,
                 f"train concepts: expected {EXPECTED_TRAIN}, found {len(train_ids)}")
    report.check(len(test_ids) == EXPECTED_TEST,
                 f"test concepts: expected {EXPECTED_TEST}, found {len(test_ids)}")
    report.check(len(train_pairs) == EXPECTED_PAIRS,
                 f"training pairs: expected {EXPECTED_PAIRS}, found {len(train_pairs)}")
    if report.errors != report.errors[:before]:
        return

    report.check(not (set(train_ids) & set(test_ids)), "a concept is in both train and test")
    report.check(sorted(train_ids + test_ids) == sorted(concepts),
                 "train_ids + test_ids must cover all concepts")
    report.check(train_pairs[0] == EXPECTED_FIRST_PAIR,
                 f"first training pair changed: {train_pairs[0]!r}")
    report.check(train_pairs[-1] == EXPECTED_LAST_PAIR,
                 f"last training pair changed: {train_pairs[-1]!r}")
    report.check(test_ids[0] == EXPECTED_TEST_FIRST,
                 f"first test concept changed: {test_ids[0]!r}")
    report.check(test_ids[-1] == EXPECTED_TEST_LAST,
                 f"last test concept changed: {test_ids[-1]!r}")

    # Each concept gives one pair per language pair, in the cycle order,
    # using the first idiom of each language.
    bad = 0
    for k, (anchor, positive) in enumerate(train_pairs):
        cid = train_ids[k // len(pair_cycle)]
        src, tgt = pair_cycle[k % len(pair_cycle)]
        if (anchor, positive) != (concepts[cid][src][0], concepts[cid][tgt][0]):
            bad += 1
    report.check(bad == 0, f"{bad} training pair(s) do not follow the pair cycle")


def check_evaluate(eval_ns: dict, report: Report) -> None:
    """Run evaluate() with a fake model and compare it with a reference."""
    evaluate = eval_ns["evaluate"]
    concepts = eval_ns["concepts"]
    test_ids = eval_ns["test_ids"]
    langs = tuple(eval_ns["LANGS"])

    for prefix in ("", "query: "):
        try:
            got = evaluate(FakeModel(), prefix=prefix)
        except Exception as exc:  # noqa: BLE001 - show any run error to the user
            report.error(f"evaluate(prefix={prefix!r}) failed: {type(exc).__name__}: {exc}")
            continue
        want = reference_scores(concepts, test_ids, langs, prefix)

        if not report.check(isinstance(got, dict) and set(got) == set(want),
                            f"evaluate(prefix={prefix!r}): expected keys {sorted(want)}, found {sorted(got) if isinstance(got, dict) else got!r}"):
            continue

        wrong = []
        for key in want:
            for metric in ("top1", "top3"):
                if abs(got[key][metric] - want[key][metric]) > 1e-9:
                    wrong.append(f"{key} {metric}: expected {want[key][metric]:.6f}, found {got[key][metric]:.6f}")
        report.check(not wrong, "evaluate(prefix=" + repr(prefix) + ") differs from the reference: " + "; ".join(wrong[:3]))

        for key, value in got.items():
            report.check(0.0 <= value["top1"] <= value["top3"] <= 1.0,
                         f"evaluate(prefix={prefix!r}) {key}: top1/top3 out of order or range: {value}")


def check_model_calls(code_cells, report: Report) -> None:
    """Run the model cells with a fake run_model() and check the settings."""
    call_cells = [src for _i, src in code_cells if "= run_model(" in src]
    if not call_cells:
        report.error("cannot find the run_model() calls (e5 and LaBSE cells)")
        return

    recorded: list[dict] = []

    def fake_run_model(**kwargs):
        recorded.append(kwargs)
        return {"model": kwargs.get("model_name")}

    ns: dict = {"run_model": fake_run_model}
    for src in call_cells:
        try:
            exec(compile(src, "model cell", "exec"), ns)
        except Exception as exc:  # noqa: BLE001 - show any run error to the user
            report.error(f"model cell failed: {type(exc).__name__}: {exc}")
            return

    if not report.check(len(recorded) == len(EXPECTED_CALLS),
                        f"expected {len(EXPECTED_CALLS)} run_model() calls, found {len(recorded)}"):
        return
    for got, want in zip(recorded, EXPECTED_CALLS):
        for key, value in want.items():
            report.check(got.get(key) == value,
                         f"run_model({want['model_name']}): {key} should be {value!r}, found {got.get(key)!r}")


def check_workflow_cells(code_cells, report: Report) -> None:
    """Light checks on the text of the evaluation and results cells."""
    ev_found = find_cell(
        code_cells,
        lambda s: "def evaluate(" in s and "def run_model(" in s,
        "evaluation/training cell (needs evaluate and run_model)",
        report,
    )
    if ev_found is not None:
        source = ev_found[1]
        for marker in EVAL_MARKERS:
            report.check(marker in source, f"evaluation/training cell: missing {marker!r}")

    report.check(any("Dataset_v9.json" in src for _i, src in code_cells),
                 "no code cell uses Dataset_v9.json")
    report.check(any(all(f in src for f in RESULT_FILES) for _i, src in code_cells),
                 f"no code cell writes {RESULT_FILES}")


def make_fake_modules() -> dict:
    """Fake datasets / sentence_transformers modules, so imports work."""
    modules: dict = {}

    datasets_mod = types.ModuleType("datasets")

    class Dataset:
        @staticmethod
        def from_dict(data):
            return data

    datasets_mod.Dataset = Dataset
    modules["datasets"] = datasets_mod

    st_mod = types.ModuleType("sentence_transformers")
    losses_mod = types.ModuleType("sentence_transformers.losses")

    class MultipleNegativesRankingLoss:
        def __init__(self, model=None):
            self.model = model

    losses_mod.MultipleNegativesRankingLoss = MultipleNegativesRankingLoss

    class Placeholder:
        def __init__(self, *args, **kwargs):
            pass

    st_mod.SentenceTransformer = Placeholder
    st_mod.SentenceTransformerTrainer = Placeholder
    st_mod.SentenceTransformerTrainingArguments = Placeholder
    st_mod.losses = losses_mod
    modules["sentence_transformers"] = st_mod
    modules["sentence_transformers.losses"] = losses_mod
    return modules


def check_eval_cell(code_cells, report: Report) -> None:
    found = find_cell(
        code_cells,
        lambda s: "def evaluate(" in s and "def run_model(" in s,
        "evaluation/training cell (needs evaluate and run_model)",
        report,
    )
    if found is None:
        return
    index, source = found

    fakes = make_fake_modules()
    saved = {name: sys.modules.get(name) for name in fakes}
    sys.modules.update(fakes)
    ns: dict = {"__name__": "__notebook__"}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, f"cell {index}", "exec"), ns)
    except Exception as exc:  # noqa: BLE001 - show any run error to the user
        report.error(f"cell {index}: cannot load the definitions: {type(exc).__name__}: {exc}")
        return
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old
    return ns


def main(argv: list[str]) -> int:
    nb_path = Path(argv[0]) if len(argv) > 0 else DEFAULT_NOTEBOOK
    data_path = Path(argv[1]) if len(argv) > 1 else DEFAULT_DATA
    report = Report()

    if not nb_path.exists():
        print(f"ERROR notebook not found: {nb_path}")
        return 1
    if not data_path.exists():
        print(f"ERROR dataset not found: {data_path}")
        return 1

    try:
        with open(nb_path, encoding="utf-8") as f:
            nb = json.load(f)
    except Exception as exc:  # noqa: BLE001 - show any read error to the user
        print(f"ERROR {nb_path.name}: cannot read the notebook: {exc}")
        return 1

    if not isinstance(nb, dict):
        print(f"ERROR {nb_path.name}: the notebook must be a JSON object")
        return 1
    print(f"{nb_path.name}: valid notebook JSON")

    code_cells = check_code_cells(nb, report)
    print(f"Code cells: {len(code_cells)} checked for Python syntax")

    check_workflow_cells(code_cells, report)

    data_ns = check_data_cell(code_cells, data_path, report)
    if data_ns is not None:
        check_split(data_ns, report)
        print("Data cell: split and training pairs checked")

    eval_ns = check_eval_cell(code_cells, report)
    if eval_ns is not None and data_ns is not None:
        eval_ns.update(
            {
                "concepts": data_ns["concepts"],
                "test_ids": data_ns["test_ids"],
                "LANGS": data_ns["LANGS"],
            }
        )
        check_evaluate(eval_ns, report)
        print("evaluate(): 6 directions + macro_avg checked with a fake model")

    check_model_calls(code_cells, report)
    print("run_model() calls: model names and settings checked")

    report.show()
    errors = len(report.errors)
    print(f"\n{errors} error(s).")
    if errors:
        print("FAILED: fix the notebook before you push.")
        return 1
    print("PASSED: the notebook checks are met.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
