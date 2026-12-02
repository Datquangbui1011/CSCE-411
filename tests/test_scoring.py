import tempfile
import unittest
from pathlib import Path

from bench.run_experiments import load_labels, score


class BenchmarkScoring(unittest.TestCase):
    def test_multi_rule_labels_are_scored_per_case(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "labels.csv"
            path.write_text(
                "case_id,error_type,rule_id,change\n"
                "case_0001,key,key:Order,replace order key\n"
                "case_0002,participation,participation:places.left,require customer orders\n"
                "case_0001,key,foreign_key:contains.left,replace order key\n"
                "case_0001,key,key:Order,replace order key\n",
                encoding="utf-8",
            )
            labels = load_labels(path)
        expected = labels["case_0001"]
        self.assertEqual(expected.error_type, "key")
        self.assertEqual(expected.rule_ids, {"key:Order", "foreign_key:contains.left"})
        self.assertEqual(score({"key:Order", "foreign_key:places"}, expected.rule_ids), (1, 1, 1))
        self.assertEqual(score(set(), labels["case_0002"].rule_ids), (0, 0, 1))

    def test_false_alarms_and_misses_are_counted_separately(self):
        self.assertEqual(score({"a", "b", "c"}, {"a"}), (1, 2, 0))
        self.assertEqual(score({"a"}, {"a", "b", "c"}), (1, 0, 2))
        self.assertEqual(score(set(), set()), (0, 0, 0))
