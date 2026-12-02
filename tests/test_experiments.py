import unittest
import copy
import json
import tempfile
from pathlib import Path

import pandas as pd

from bench.inject_dirty import dirt_columns
from bench.run_experiments import THRESHOLDS, input_path, score, score_case, summarize
from bench.runtime import key_stride, scaled_batch
from erchecker.checks import METHOD_A, method_b, run_checks
from erchecker.diagram import load_diagram, parse_diagram
from erchecker.loader import load_tables

TOY = Path(__file__).resolve().parents[1] / "data" / "toy"


class ExperimentTests(unittest.TestCase):
    def test_pool_counts_before_calculating_f1(self):
        rows = pd.DataFrame({
            "error_type": ["key", "key"], "data_version": ["clean", "unfixable"],
            "method": ["A", "A"], "threshold": [0, 0], "seed": [0, 0], "dirt_rate_setting": [.01, .01],
            "tp": [1, 2], "fp": [0, 3], "fn": [0, 1],
        })
        metrics = summarize(rows)
        overall = metrics[(metrics.error_type == "all") & (metrics.data_version == "all")].iloc[0]
        self.assertAlmostEqual(overall.precision, .5)
        self.assertAlmostEqual(overall.recall, .75)
        self.assertAlmostEqual(overall.f1, .6)

    def test_scaled_keys_stay_unique_and_references_still_match(self):
        diagram = load_diagram(TOY / "diagram.json")
        tables = load_tables(TOY)
        columns = dirt_columns(diagram)
        stride = key_stride(tables, columns)
        scaled = scaled_batch(tables, columns, stride, 0, 3)
        for name, frame in scaled.items():
            self.assertEqual(len(frame), 3 * len(tables[name]))
        for settings in (METHOD_A, method_b(0)):
            original, _ = run_checks(diagram, tables, settings)
            results, skipped = run_checks(diagram, scaled, settings)
            self.assertFalse(skipped)
            for base, bigger in zip(original, results):
                self.assertEqual(bigger.violating, 0)
                self.assertEqual(bigger.total, 3 * base.total)

    def test_shared_rule_counts_match_full_runs_after_a_key_change(self):
        raw = json.loads((TOY / "diagram.json").read_text())
        changed = copy.deepcopy(raw)
        changed["entities"][1]["key"] = ["customer_id"]
        tables = load_tables(TOY)
        expected = {"key:Order", "foreign_key:contains.left", "participation:contains.left"}
        cache = {}
        for diagram in (parse_diagram(raw), parse_diagram(changed)):
            scores = list(score_case(diagram, tables, expected, cache))
            for method, threshold, *counts in scores:
                settings = METHOD_A if method == "A" else method_b(threshold)
                results, _ = run_checks(diagram, tables, settings)
                flagged = {r.rule.id for r in results if r.status == "VIOLATED"}
                self.assertEqual(tuple(counts), score(flagged, expected))
            self.assertEqual(len(scores), 1 + len(THRESHOLDS))

    def test_reusing_a_cache_on_new_data_checks_the_rows_again(self):
        diagram = load_diagram(TOY / "diagram.json")
        clean = load_tables(TOY)
        dirty = load_tables(TOY)
        dirty["orders"].loc[0, "customer_id"] = "missing-customer"
        cache = {}
        list(score_case(diagram, clean, set(), cache))
        scores = list(score_case(diagram, dirty, set(), cache))
        self.assertGreater(scores[0][3], 0)
        self.assertEqual(scores, list(score_case(diagram, dirty, set())))

    def test_no_flags_leaves_precision_undefined(self):
        rows = pd.DataFrame([dict(method="A", threshold=0, seed=0, dirt_rate_setting=.1,
                                  tp=0, fp=0, fn=2, data_version="clean", error_type="key")])
        metrics = summarize(rows)
        self.assertTrue(metrics["precision"].isna().all())
        self.assertTrue(metrics["f1"].eq(0).all())

    def test_paper_tables_select_one_seed_and_rate(self):
        from bench.paper_figures import ERRORS, VERSIONS, accuracy_figures

        rows = []
        for seed in (0, 1):
            for rate in (.01, .05):
                for version in VERSIONS:
                    for error in ERRORS:
                        for method, threshold in [("A", 0), *(("B", t) for t in THRESHOLDS)]:
                            # Only this run has no flags. A different selection would report 1.0.
                            caught = int((seed, rate) != (1, .05))
                            rows.append(dict(method=method, threshold=threshold, seed=seed,
                                             dirt_rate_setting=rate, tp=caught, fp=0, fn=1-caught,
                                             error_type=error, data_version=version))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            summarize(pd.DataFrame(rows)).to_csv(folder / "metrics.csv", index=False)
            accuracy_figures(folder, dirt_rate=.05, seed=1)
            table = pd.read_csv(folder / "table2.csv", header=[0, 1], index_col=0)
            self.assertEqual(table.loc["clean", ("A", "precision")], "–")
            self.assertEqual(table.loc["clean", ("A", "f1")], 0)
            self.assertTrue((folder / "figure3.png").is_file())

    def test_input_paths_follow_case_folder_or_legacy_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            cases = root / "cases" / "nested"
            cases.mkdir(parents=True)
            (root / "tables").mkdir()
            new = {"data": "../../tables", "path_base": "case_folder"}
            old = {"data": "tables"}
            for meta in (new, old):
                self.assertEqual(input_path(cases, meta, "data"), root / "tables")

    def test_numeric_and_nullable_ids_share_the_offset(self):
        tables = {"parent": pd.DataFrame({"id": [-2, 5]}),
                  "child": pd.DataFrame({"parent": pd.array([5, None], dtype="Int64")})}
        columns = [("parent", "id"), ("child", "parent")]
        batch = scaled_batch(tables, columns, key_stride(tables, columns), 0, 2)
        self.assertEqual(list(batch["parent"].id), [-2, 5, 6, 13])
        self.assertEqual(batch["child"].parent.dropna().tolist(), [5, 13])
