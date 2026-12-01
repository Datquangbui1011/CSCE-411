"""Make wrong diagrams from a correct one, changing one rule per case. Owner: Thang.

Usage, from the repo root:
    python -m bench.inject_errors --diagram data/diagrams/chinook.json \
        --data data/databases/chinook.db --out data/cases/chinook

Writes one diagram JSON per case and a labels.csv with one row per case and broken rule:
    case_id, error_type, rule_id, change

One change often breaks several rules (a new key also breaks every foreign key pointing at that
entity), so a case's correct answer is a set: every rule that is VIOLATED on the changed diagram
but VALID on the correct one, both checked with erchecker.checks.run_checks(..., METHOD_A) on the
clean data. Drop a case whose set is empty. The correct diagram itself must be all VALID on the
clean data. Details: docs/diagram-format.md, "Correct answers for test cases".

Changes that make a rule stricter (the only ones the data can catch):
    cardinality    1:N to 1:1, or M:N to 1:N
    participation  partial to total
    key            key replaced by a column that has repeated values
    foreign_key    left entity replaced by another entity whose key has the same number of columns
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def make_cases(diagram_obj: dict[str, Any], tables: dict[str, pd.DataFrame]) -> list[dict[str, Any]]:
    """Return one dict per case: {"diagram": <changed diagram JSON object>, "error_type": ...,
    "change": <short description>, "rule_ids": <every rule id the change breaks>}."""
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
