"""Tests for the four checks. Run from the repo root: python -m unittest discover tests"""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from erchecker.checks import METHOD_A, VALID, VIOLATED, method_b, run_checks
from erchecker.clean import normalize
from erchecker.diagram import parse_diagram
from erchecker.loader import load_tables

ROOT = Path(__file__).resolve().parents[1]
TOY = ROOT / "data" / "toy"
TOY_DIAGRAM = json.loads((TOY / "diagram.json").read_text(encoding="utf-8"))


def toy_tables():
    return {name: frame.copy() for name, frame in load_tables(TOY).items()}


def diagram(change=None):
    raw = copy.deepcopy(TOY_DIAGRAM)
    if change:
        change(raw)
    return parse_diagram(raw)


def relationship(raw, name):
    return next(r for r in raw["relationships"] if r["name"] == name)


def check(diagram_obj, tables, settings=METHOD_A):
    results, not_ready = run_checks(diagram_obj, tables, settings)
    assert not not_ready, not_ready
    return {r.rule.id: r for r in results}


def violated(results):
    return {rule_id for rule_id, r in results.items() if r.status == VIOLATED}


class CorrectDiagram(unittest.TestCase):
    def test_every_toy_rule_holds(self):
        results = check(diagram(), toy_tables())
        self.assertEqual(len(results), 17)
        self.assertEqual(violated(results), set())

    def test_method_b_agrees_on_clean_data(self):
        self.assertEqual(violated(check(diagram(), toy_tables(), method_b(0.0))), set())


class WrongDiagrams(unittest.TestCase):
    def test_one_to_one_that_is_really_one_to_many(self):
        wrong = diagram(lambda raw: relationship(raw, "places").update(cardinality="1:1"))
        results = check(wrong, toy_tables())
        self.assertEqual(violated(results), {"cardinality:places"})
        result = results["cardinality:places"]
        self.assertIn("change it to 1:N", result.fix)
        self.assertIn({"Customer": "1", "Order partners": 2}, result.evidence)

    def test_many_to_many_marked_one_to_many(self):
        wrong = diagram(lambda raw: relationship(raw, "contains").update(cardinality="1:N"))
        results = check(wrong, toy_tables())
        self.assertEqual(violated(results), {"cardinality:contains"})
        self.assertIn("change it to M:N", results["cardinality:contains"].fix)

    def test_partial_marked_total(self):
        wrong = diagram(lambda raw: relationship(raw, "places")["left"].update(participation="total"))
        results = check(wrong, toy_tables())
        self.assertEqual(violated(results), {"participation:places.left"})
        result = results["participation:places.left"]
        self.assertEqual((result.violating, result.total), (1, 4))
        self.assertEqual(result.evidence, [{"row": 3, "customer_id": "4"}])

    def test_wrong_key_breaks_several_rules(self):
        def change(raw):
            raw["entities"][1]["key"] = ["customer_id"]  # Order's key becomes a repeating column

        results = check(diagram(change), toy_tables())
        self.assertEqual(
            violated(results), {"key:Order", "foreign_key:contains.left", "participation:contains.left"}
        )
        self.assertIn("repeats in 1 row(s)", results["key:Order"].fix)

    def test_foreign_key_pointing_at_the_wrong_entity(self):
        wrong = diagram(lambda raw: relationship(raw, "works_in")["left"].update(entity="Customer"))
        results = check(wrong, toy_tables())
        self.assertIn("foreign_key:works_in", violated(results))
        self.assertEqual(results["foreign_key:works_in"].violating, 6)

    def test_one_to_one_broken_on_the_left_side(self):
        tables = toy_tables()
        tables["departments"].loc[2, "manager_id"] = "E1"  # E1 now manages two departments
        result = check(diagram(), tables)["cardinality:manages"]
        self.assertEqual(result.status, VIOLATED)
        self.assertIn("change it to 1:N", result.fix)


class KeyProblems(unittest.TestCase):
    def test_empty_and_repeated_keys(self):
        tables = toy_tables()
        extra = pd.DataFrame({"customer_id": [None, "2"], "name": ["X", "Y"], "email": ["x", "y"]})
        tables["customers"] = pd.concat([tables["customers"], extra], ignore_index=True)
        result = check(diagram(), tables)["key:Customer"]
        self.assertEqual((result.status, result.violating, result.total), (VIOLATED, 2, 6))
        self.assertIn("repeats in 1 row(s) and is empty in 1 row(s)", result.fix)


class DirtyData(unittest.TestCase):
    def test_unicode_normalization(self):
        self.assertEqual(normalize("  Ｓtra\u200bße\u200c\u200d\u2060\ufeff  "), "strasse")

    def test_whole_floats_match_integers_and_fractions_keep_their_digits(self):
        self.assertEqual(normalize(7.0), normalize(7))
        self.assertEqual(normalize(-0.0), normalize(0))
        self.assertEqual(normalize(7.25), "7.25")
        self.assertEqual(normalize(float("inf")), "inf")
        self.assertEqual(normalize("007"), "007")

    def test_nullable_integer_foreign_key_matches_integer_key(self):
        tables = toy_tables()
        tables["customers"]["customer_id"] = [1, 2, 3, 4]
        tables["orders"]["customer_id"] = pd.array([1, 1, 2, None], dtype="Int64")
        result = check(diagram(), tables, method_b(0))
        self.assertEqual(result["foreign_key:places"].status, VALID)
        self.assertEqual(result["participation:places.right"].violating, 1)

    def test_missing_values_stay_missing(self):
        for value in (None, float("nan"), pd.NA):
            with self.subTest(value=value):
                self.assertIs(normalize(value), value)

    def test_spaces_fool_method_a_in_every_check_but_not_method_b(self):
        tables = toy_tables()
        tables["orders"].loc[0, "customer_id"] = " 1"
        tables["order_items"].loc[3, "order_id"] = "103 "  # order 103's only item
        tables["customers"].loc[1, "customer_id"] = "2 "
        strict = violated(check(diagram(), tables))
        self.assertEqual(
            strict,
            {"foreign_key:places", "foreign_key:contains.left", "participation:contains.left"},
        )
        self.assertEqual(violated(check(diagram(), tables, method_b(0.0))), set())

    def test_case_and_spaces_hide_a_repeated_key_from_method_a(self):
        tables = toy_tables()
        tables["products"].loc[3, "product_id"] = " p1"
        self.assertNotIn("key:Product", violated(check(diagram(), tables)))
        self.assertIn("key:Product", violated(check(diagram(), tables, method_b(0.0))))

    def test_threshold_ignores_a_few_bad_rows(self):
        tables = toy_tables()
        tables["order_items"].loc[5, "product_id"] = "P9"  # 1 of 6 rows: about 17%
        self.assertIn("foreign_key:contains.right", violated(check(diagram(), tables, method_b(0.10))))
        self.assertNotIn("foreign_key:contains.right", violated(check(diagram(), tables, method_b(0.20))))

    def test_numbers_and_text_mixed_in_one_column(self):
        orders = pd.DataFrame({"order_id": [1, 2, 3], "customer_id": [7, " 7", 8]})
        customers = pd.DataFrame({"customer_id": [7, 8]})
        tables = {"orders": orders, "customers": customers}
        raw = {
            "name": "mixed",
            "entities": [
                {"name": "Customer", "table": "customers", "key": ["customer_id"]},
                {"name": "Order", "table": "orders", "key": ["order_id"]},
            ],
            "relationships": [{
                "name": "places",
                "left": {"entity": "Customer", "participation": "total"},
                "right": {"entity": "Order", "participation": "total"},
                "cardinality": "1:1",
                "via": {"type": "foreign_key", "table": "orders", "columns": ["customer_id"]},
            }],
        }
        strict = check(parse_diagram(raw), tables)
        self.assertEqual(strict["foreign_key:places"].evidence, [{"row": 1, "customer_id": " 7"}])
        self.assertEqual(strict["cardinality:places"].status, VALID)
        cleaned = check(parse_diagram(raw), tables, method_b(0.0))
        self.assertEqual(cleaned["foreign_key:places"].status, VALID)
        self.assertEqual(cleaned["cardinality:places"].status, VIOLATED)  # customer 7 now has 2 orders


class CommandLine(unittest.TestCase):
    def run_cli(self, diagram_obj):
        import run

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "diagram.json"
            path.write_text(json.dumps(diagram_obj), encoding="utf-8")
            return run.main(["--data", str(TOY), "--diagram", str(path)])

    def test_exit_codes(self):
        self.assertEqual(self.run_cli(TOY_DIAGRAM), 0)
        wrong = copy.deepcopy(TOY_DIAGRAM)
        relationship(wrong, "places")["cardinality"] = "1:1"
        self.assertEqual(self.run_cli(wrong), 1)


if __name__ == "__main__":
    unittest.main()
