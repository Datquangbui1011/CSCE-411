"""Tests for the error and dirt injectors. Run from the repo root: python -m unittest discover tests"""

from __future__ import annotations

import copy
import json
import sqlite3
import tempfile
import unicodedata
import unittest
from pathlib import Path

import pandas as pd

from bench.inject_dirty import dirt_columns, dirty_copy
from bench.inject_errors import ERROR_TYPES, make_cases, write_cases
from erchecker.checks import METHOD_A, VIOLATED, Settings, run_checks
from erchecker.clean import ZERO_WIDTH
from erchecker.diagram import parse_diagram
from erchecker.loader import load_tables

ROOT = Path(__file__).resolve().parents[1]
TOY = ROOT / "data" / "toy"
TOY_DIAGRAM = json.loads((TOY / "diagram.json").read_text(encoding="utf-8"))


def spec_normalize(value):
    """Stand-in for Nick's clean.normalize, following its docstring, so these tests run before it exists."""
    if pd.isna(value):
        return value
    text = unicodedata.normalize("NFKC", str(value))
    for ch in ZERO_WIDTH:
        text = text.replace(ch, "")
    return text.strip().casefold()


def toy_tables():
    return {name: frame.copy() for name, frame in load_tables(TOY).items()}


def violated(diagram, tables, settings=METHOD_A):
    results, not_ready = run_checks(diagram, tables, settings)
    assert not not_ready, not_ready
    return {r.rule.id for r in results if r.status == VIOLATED}


class ErrorInjector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = toy_tables()
        cls.cases = make_cases(TOY_DIAGRAM, cls.tables)

    def test_every_error_type_has_cases(self):
        self.assertEqual({c["error_type"] for c in self.cases}, set(ERROR_TYPES))

    def test_labels_are_exactly_the_newly_broken_rules(self):
        for case in self.cases:
            with self.subTest(case=case["change"]):
                self.assertTrue(case["rule_ids"])
                self.assertEqual(set(case["rule_ids"]), violated(parse_diagram(case["diagram"]), self.tables))

    def test_one_change_can_break_several_rules(self):
        # Order's key -> customer_id repeats, and order_items.order_id no longer finds its orders.
        case = next(c for c in self.cases if c["change"].startswith("Order: key"))
        self.assertIn("key:Order", case["rule_ids"])
        self.assertIn("foreign_key:contains.left", case["rule_ids"])

    def test_only_one_thing_changes_per_case(self):
        original = parse_diagram(TOY_DIAGRAM)
        for case in self.cases:
            changed = parse_diagram(case["diagram"])
            differences = sum(
                original.entities[name] != changed.entities[name] for name in original.entities
            ) + sum(original.relationships[name] != changed.relationships[name] for name in original.relationships)
            self.assertEqual(differences, 1, case["change"])

    def test_original_diagram_is_not_modified(self):
        before = copy.deepcopy(TOY_DIAGRAM)
        make_cases(TOY_DIAGRAM, toy_tables())
        self.assertEqual(TOY_DIAGRAM, before)

    def test_same_seed_same_cases(self):
        self.assertEqual(make_cases(TOY_DIAGRAM, toy_tables(), seed=0), self.cases)

    def test_rejects_a_correct_diagram_the_data_breaks(self):
        raw = copy.deepcopy(TOY_DIAGRAM)
        raw["relationships"][0]["cardinality"] = "1:1"  # Alice has two orders
        with self.assertRaises(ValueError):
            make_cases(raw, self.tables)

    def test_labels_csv_has_one_row_per_case_and_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_cases(self.cases, Path(tmp), {"data": "data/toy"})
            labels = pd.read_csv(Path(tmp) / "labels.csv")
            self.assertEqual(len(labels), sum(len(c["rule_ids"]) for c in self.cases))
            self.assertEqual(labels["case_id"].nunique(), len(self.cases))
            self.assertEqual(len(list(Path(tmp).glob("case_*.json"))), len(self.cases))


class DirtInjector(unittest.TestCase):
    def setUp(self):
        self.tables = toy_tables()
        self.diagram = parse_diagram(TOY_DIAGRAM)

    def test_originals_unchanged(self):
        before = {n: f.copy() for n, f in self.tables.items()}
        for kind in ("fixable", "unfixable"):
            dirty_copy(self.tables, self.diagram, kind, 0.5)
        for name, frame in before.items():
            pd.testing.assert_frame_equal(self.tables[name], frame)

    def test_fixable_dirt_cleans_back_to_the_original(self):
        dirty = dirty_copy(self.tables, self.diagram, "fixable", 1.0, seed=3)
        changed = 0
        for table, column in dirt_columns(self.diagram):
            for old, new in zip(self.tables[table][column], dirty[table][column]):
                if pd.isna(old):
                    continue
                changed += old != new
                self.assertEqual(spec_normalize(new), spec_normalize(old), (table, column, old, new))
        self.assertGreater(changed, 0)

    def test_fixable_dirt_fools_method_a_but_not_cleaning(self):
        dirty = dirty_copy(self.tables, self.diagram, "fixable", 0.5, seed=1)
        self.assertTrue(violated(self.diagram, dirty))
        self.assertEqual(violated(self.diagram, dirty, Settings(normalize=spec_normalize)), set())

    def test_fixable_dirt_in_integer_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "t.db"
            with sqlite3.connect(db) as con:
                con.executescript(
                    "CREATE TABLE p(id INTEGER PRIMARY KEY); INSERT INTO p VALUES (7), (8);"
                    "CREATE TABLE c(id INTEGER PRIMARY KEY, p_id INTEGER);"
                    "INSERT INTO c VALUES (1, 7), (2, 8), (3, NULL);"
                )
            tables = load_tables(db)
        raw = {
            "name": "ints",
            "entities": [{"name": "P", "table": "p", "key": ["id"]}, {"name": "C", "table": "c", "key": ["id"]}],
            "relationships": [
                {
                    "name": "has",
                    "left": {"entity": "P", "participation": "partial"},
                    "right": {"entity": "C", "participation": "partial"},
                    "cardinality": "1:N",
                    "via": {"type": "foreign_key", "table": "c", "columns": ["p_id"]},
                }
            ],
        }
        dirty = dirty_copy(tables, parse_diagram(raw), "fixable", 1.0)
        self.assertTrue(all(isinstance(v, str) for v in dirty["p"]["id"]))
        self.assertTrue(pd.isna(dirty["c"]["p_id"].iloc[2]))  # empty values stay empty
        self.assertEqual([spec_normalize(v) for v in dirty["c"]["p_id"][:2]], ["7", "8"])

    def test_unfixable_typos_survive_cleaning(self):
        dirty = dirty_copy(self.tables, self.diagram, "unfixable", 1.0, seed=2)
        for table, column in dirt_columns(self.diagram):
            for i, new in dirty[table][column].items():
                old = self.tables[table].at[i, column]
                if not pd.isna(old):
                    self.assertNotEqual(spec_normalize(new), spec_normalize(old), (table, column, old, new))

    def test_unfixable_deletes_rows(self):
        dirty = dirty_copy(self.tables, self.diagram, "unfixable", 0.5, seed=2)
        self.assertEqual(len(dirty["employees"]), 3)
        self.assertEqual(len(dirty["order_items"]), 3)
        self.assertTrue(set(dirty["employees"].index) <= set(self.tables["employees"].index))

    def test_rate_zero_changes_nothing(self):
        for kind in ("fixable", "unfixable"):
            dirty = dirty_copy(self.tables, self.diagram, kind, 0.0)
            for name, frame in self.tables.items():
                pd.testing.assert_frame_equal(dirty[name], frame)

    def test_same_seed_same_dirt(self):
        a = dirty_copy(self.tables, self.diagram, "fixable", 0.5, seed=9)
        b = dirty_copy(self.tables, self.diagram, "fixable", 0.5, seed=9)
        for name in a:
            pd.testing.assert_frame_equal(a[name], b[name])

    def test_bad_arguments(self):
        with self.assertRaises(ValueError):
            dirty_copy(self.tables, self.diagram, "messy", 0.1)
        with self.assertRaises(ValueError):
            dirty_copy(self.tables, self.diagram, "fixable", 1.5)


if __name__ == "__main__":
    unittest.main()
