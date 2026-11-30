"""Make wrong diagrams from a correct one, changing one rule per case. Owner: Thang.

Usage, from the repo root:
    python -m bench.inject_errors --diagram data/diagrams/chinook.json \
        --data data/databases/chinook.db --out data/cases/chinook

Writes one diagram JSON per case and a labels.csv with the columns
    case_id, error_type, rule_id, change
where rule_id is the rule the change breaks (rule ids: docs/diagram-format.md).

Only changes that make a rule stricter can be caught by the data:
    cardinality    1:N to 1:1, or M:N to 1:N
    participation  partial to total
    key            key replaced by a column that has repeated values
    foreign_key    left entity replaced by another entity whose key has the same number of columns
Keep a case only if the clean data really breaks the changed rule. Check that with
erchecker.checks.run_checks(..., METHOD_A) on the clean data.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def make_cases(diagram_obj: dict[str, Any], tables: dict[str, pd.DataFrame]) -> list[dict[str, Any]]:
    """Return one dict per case: {"diagram": <changed diagram JSON object>, "error_type": ...,
    "rule_id": ..., "change": <short description>}."""
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
