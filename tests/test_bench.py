"""Tests for the error and dirt injectors. Run from the repo root: python -m unittest discover tests"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import sqlite3
import tempfile
import unicodedata
import unittest
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from bench import inject_errors, make_diagrams
from bench.inject_dirty import _can_typo, _typo, dirt_columns, dirty_copy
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
            with contextlib.closing(sqlite3.connect(db)) as con:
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

    def test_unfixable_typos_in_float_columns_stay_numbers(self):
        tables = {"p": pd.DataFrame({"id": [1.5, 2.25, 3.0, 4.75, float("nan"), 1e-05]})}
        diagram = parse_diagram(
            {"name": "f", "entities": [{"name": "P", "table": "p", "key": ["id"]}], "relationships": []}
        )
        with warnings.catch_warnings():
            warnings.simplefilter("error")  # newer pandas makes the old FutureWarning an error
            dirty = dirty_copy(tables, diagram, "unfixable", 0.5, seed=4)
        self.assertEqual(dirty["p"]["id"].dtype, "float64")
        changed = [i for i in dirty["p"].index if dirty["p"].at[i, "id"] != tables["p"].at[i, "id"]]
        self.assertTrue(all(not pd.isna(tables["p"].at[i, "id"]) for i in changed))

    def test_typo_always_changes_a_value_it_picks(self):
        rng = np.random.default_rng(0)
        for value in [7, -12, 0, 3.0, 1.5, 1e-05, 2.5e300, 0.1 + 0.2, -0.75, "AB12", "x"]:
            for _ in range(20):
                new = _typo(value, rng)
                self.assertNotEqual(spec_normalize(new), spec_normalize(value), value)
                self.assertEqual(type(new), type(value))

    def test_booleans_and_infinities_are_never_picked_for_typos(self):
        self.assertFalse(_can_typo(True))
        self.assertFalse(_can_typo(float("inf")))
        self.assertTrue(_can_typo(1.5))
        self.assertTrue(_can_typo("a"))


def diagram_for(sql: str) -> tuple[dict, dict]:
    """The diagram make_diagrams writes for a small SQLite schema, and its tables."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.db"
        with contextlib.closing(sqlite3.connect(path)) as con:
            con.executescript(sql)
            con.commit()
        with contextlib.redirect_stderr(io.StringIO()):
            raw = make_diagrams.build_diagram("t", make_diagrams.read_schema(path))
        return raw, load_tables(path)


class MakeDiagrams(unittest.TestCase):
    def rel(self, raw, name):
        return next(r for r in raw["relationships"] if r["name"] == name)

    def test_foreign_keys_become_1_to_n_and_not_null_means_total(self):
        raw, _ = diagram_for(
            "CREATE TABLE p(id INTEGER PRIMARY KEY);"
            "CREATE TABLE c(id INTEGER PRIMARY KEY, must INTEGER NOT NULL REFERENCES p(id), may INTEGER REFERENCES p(id));"
        )
        self.assertEqual([e["name"] for e in raw["entities"]], ["c", "p"])
        must, may = self.rel(raw, "c_must"), self.rel(raw, "c_may")
        self.assertEqual((must["cardinality"], must["left"]["entity"], must["right"]["entity"]), ("1:N", "p", "c"))
        self.assertEqual(must["right"]["participation"], "total")
        self.assertEqual(may["right"]["participation"], "partial")
        self.assertEqual(must["left"]["participation"], "partial")

    def test_references_without_a_column_list_means_the_primary_key(self):
        raw, _ = diagram_for(
            "CREATE TABLE p(id INTEGER PRIMARY KEY); CREATE TABLE c(id INTEGER PRIMARY KEY, p_id INTEGER REFERENCES p);"
        )
        self.assertEqual(self.rel(raw, "c_p_id")["via"]["columns"], ["p_id"])

    def test_foreign_key_to_a_non_key_column_is_skipped(self):
        raw, _ = diagram_for(
            "CREATE TABLE p(id INTEGER PRIMARY KEY, code TEXT UNIQUE);"
            "CREATE TABLE c(id INTEGER PRIMARY KEY, p_code TEXT REFERENCES p(code));"
        )
        self.assertEqual(raw["relationships"], [])

    def test_junction_becomes_m_to_n(self):
        raw, _ = diagram_for(
            "CREATE TABLE a(id INTEGER PRIMARY KEY); CREATE TABLE b(id INTEGER PRIMARY KEY);"
            "CREATE TABLE ab(a_id INTEGER REFERENCES a(id), b_id INTEGER REFERENCES b, PRIMARY KEY(a_id, b_id));"
        )
        self.assertEqual(sorted(e["name"] for e in raw["entities"]), ["a", "b"])
        ab = self.rel(raw, "ab")
        self.assertEqual(ab["cardinality"], "M:N")
        self.assertEqual((ab["left"]["entity"], ab["right"]["entity"]), ("a", "b"))
        self.assertEqual((ab["via"]["left_columns"], ab["via"]["right_columns"]), (["a_id"], ["b_id"]))

    def test_junction_shape_pointing_at_a_keyless_table_or_non_key_column_stays_an_entity(self):
        raw, tables = diagram_for(
            "CREATE TABLE a(id INTEGER PRIMARY KEY, code TEXT UNIQUE); CREATE TABLE b(x INTEGER UNIQUE);"
            "CREATE TABLE ab(a_id INTEGER REFERENCES a(id), b_x INTEGER REFERENCES b(x), PRIMARY KEY(a_id, b_x));"
            "CREATE TABLE ac(a_code TEXT REFERENCES a(code), a_id INTEGER REFERENCES a(id), PRIMARY KEY(a_code, a_id));"
            "INSERT INTO a VALUES (1, 'one'); INSERT INTO b VALUES (5); INSERT INTO ab VALUES (1, 5);"
            "INSERT INTO ac VALUES ('one', 1);"
        )
        self.assertEqual(sorted(e["name"] for e in raw["entities"]), ["a", "ab", "ac"])
        self.assertEqual(sorted(r["name"] for r in raw["relationships"]), ["ab_a_id", "ac_a_id"])
        self.assertEqual(make_diagrams.loosen_to_fit(raw, tables), [])

    def test_loosen_to_fit_relaxes_participation_only(self):
        raw, tables = diagram_for(
            "CREATE TABLE p(id INTEGER PRIMARY KEY); CREATE TABLE c(id INTEGER PRIMARY KEY, p_id INTEGER REFERENCES p(id));"
            "INSERT INTO p VALUES (1), (2); INSERT INTO c VALUES (1, 1), (2, NULL);"
        )
        rel = self.rel(raw, "c_p_id")
        rel["right"]["participation"] = "total"  # c 2 has no parent
        changes = make_diagrams.loosen_to_fit(raw, tables)
        self.assertEqual(len(changes), 1)
        self.assertEqual(rel["right"]["participation"], "partial")

        tables["p"].loc[len(tables["p"])] = [1]  # p's key now repeats
        with self.assertRaises(ValueError):
            make_diagrams.loosen_to_fit(raw, tables)

    def test_committed_diagrams_match_the_script(self):
        for name in ("chinook", "northwind", "sakila"):
            db = ROOT / "data" / "databases" / f"{name}.db"
            if not db.exists():
                self.skipTest("databases not downloaded (README, Setup)")
            with self.subTest(name), contextlib.redirect_stderr(io.StringIO()):
                raw = make_diagrams.build_diagram(name, make_diagrams.read_schema(db))
                self.assertEqual(make_diagrams.loosen_to_fit(raw, load_tables(db)), [])
                committed = json.loads((ROOT / "data" / "diagrams" / f"{name}.json").read_text(encoding="utf-8"))
                self.assertEqual(raw, committed)


class InjectErrorsCommand(unittest.TestCase):
    def run_main(self, *args):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            try:
                code = inject_errors.main(list(args))
            except SystemExit as exc:
                code = exc.code
        return code, err.getvalue()

    def test_bad_diagram_file_is_a_one_line_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            for text in ('{"name": 1}', "not json"):
                bad = Path(tmp) / "bad.json"
                bad.write_text(text, encoding="utf-8")
                code, err = self.run_main("--diagram", str(bad), "--data", str(TOY), "--out", str(Path(tmp) / "out"))
                self.assertEqual(code, 2)
                self.assertTrue(err.startswith("error: "), err)
                self.assertNotIn("Traceback", err)

    def test_negative_max_per_target_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, err = self.run_main(
                "--diagram", str(TOY / "diagram.json"), "--data", str(TOY), "--out", tmp, "--max-per-target", "-1"
            )
        self.assertEqual(code, 2)
        self.assertIn("--max-per-target", err)


if __name__ == "__main__":
    unittest.main()
