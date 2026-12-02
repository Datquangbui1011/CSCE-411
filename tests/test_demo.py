"""The booth demo (README, "Booth demo") must keep showing what the README says it shows.

Run from the repo root: python -m unittest discover tests
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from bench import inject_dirty
from erchecker.checks import METHOD_A, VIOLATED, Settings, run_checks
from erchecker.clean import normalize
from erchecker.diagram import load_diagram
from erchecker.loader import load_tables

ROOT = Path(__file__).resolve().parents[1]
TOY = ROOT / "data" / "toy"
TOY_DIRTY = ROOT / "data" / "toy_dirty"
METHOD_B = Settings(normalize=normalize)


def violated(diagram_path: Path, data: Path, settings=METHOD_A) -> set[str]:
    results, not_ready = run_checks(load_diagram(diagram_path), load_tables(data), settings)
    assert not not_ready, not_ready
    return {r.rule.id for r in results if r.status == VIOLATED}


class BoothDemo(unittest.TestCase):
    def test_1_correct_diagram_on_clean_data_is_all_valid(self):
        self.assertEqual(violated(TOY / "diagram.json", TOY), set())

    def test_2_wrong_diagram_shows_exactly_the_two_planted_mistakes(self):
        # Alice has two orders, so "places" is not 1:1; nobody ordered P4 (USB Cable).
        self.assertEqual(
            violated(TOY / "wrong_diagram.json", TOY),
            {"cardinality:places", "participation:contains.right"},
        )

    def test_wrong_diagram_differs_from_the_correct_one_only_in_those_two_places(self):
        right = json.loads((TOY / "diagram.json").read_text(encoding="utf-8"))
        wrong = json.loads((TOY / "wrong_diagram.json").read_text(encoding="utf-8"))
        right["name"] = wrong["name"]
        right["relationships"][0]["cardinality"] = "1:1"
        right["relationships"][1]["right"]["participation"] = "total"
        self.assertEqual(wrong, right)

    def test_3_method_a_raises_false_alarms_on_the_dirty_rows(self):
        self.assertEqual(
            violated(TOY / "diagram.json", TOY_DIRTY),
            {
                "foreign_key:places",
                "foreign_key:contains.left",
                "foreign_key:contains.right",
                "participation:contains.left",
                "foreign_key:works_in",
                "foreign_key:manages",
            },
        )

    def test_4_method_b_cleans_the_dirty_rows_back_to_all_valid(self):
        self.assertEqual(violated(TOY / "diagram.json", TOY_DIRTY, METHOD_B), set())

    def test_dirty_rows_are_what_the_readme_command_makes(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            inject_dirty.main(
                ["--data", str(TOY), "--diagram", str(TOY / "diagram.json"), "--kind", "fixable", "--rate", "0.3", "--out", tmp]
            )
            made = sorted(p.name for p in Path(tmp).glob("*.csv"))
            self.assertEqual(made, sorted(p.name for p in TOY_DIRTY.glob("*.csv")))
            for name in made:
                self.assertEqual((Path(tmp) / name).read_bytes(), (TOY_DIRTY / name).read_bytes(), name)


if __name__ == "__main__":
    unittest.main()
