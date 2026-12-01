"""Run Method A and Method B on every test case and score them. Owner: Nick.

Usage, from the repo root:
    python -m bench.run_experiments --cases data/cases --out results

For each case, run the checker with METHOD_A and with method_b(x) for every x in THRESHOLDS, on
each of DATA_VERSIONS: the clean data, a copy with fixable dirt and a copy with unfixable dirt
(bench.inject_dirty). Compare the rule ids reported VIOLATED with the case's set of correct rule
ids (labels.csv has one row per case and rule).

For the runtime figure, also time runs on copies of each database with every table repeated
SCALES times (keys and the foreign keys that point at them renumbered so they stay unique).

Write results/metrics.csv (precision, recall and F1 per method, data version and error type, plus
runtime) and the tables and figures for the paper.
"""

from __future__ import annotations

THRESHOLDS = (0.0, 0.01, 0.05)
DATA_VERSIONS = ("clean", "fixable", "unfixable")
SCALES = (1, 10, 100)


def score(predicted: set[str], expected: set[str]) -> tuple[int, int, int]:
    """True positives, false positives and false negatives for one case."""
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
