import unittest
import copy
import json
from pathlib import Path

import pandas as pd

from bench.inject_dirty import dirt_columns
from bench.run_experiments import THRESHOLDS, score, score_case, summarize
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

    def test_numeric_and_nullable_ids_share_the_offset(self):
        tables = {"parent": pd.DataFrame({"id": [-2, 5]}),
                  "child": pd.DataFrame({"parent": pd.array([5, None], dtype="Int64")})}
        columns = [("parent", "id"), ("child", "parent")]
        batch = scaled_batch(tables, columns, key_stride(tables, columns), 0, 2)
        self.assertEqual(list(batch["parent"].id), [-2, 5, 6, 13])
        self.assertEqual(batch["child"].parent.dropna().tolist(), [5, 13])
