"""Run Method A and Method B on every test case and score them. Owner: Nick.

Usage, from the repo root:
    python -m bench.run_experiments --cases data/cases --out results

For each case: load its diagram and data (clean and dirty), run the checker with METHOD_A and with
method_b(x) for every x in THRESHOLDS, and compare the rule ids reported VIOLATED with labels.csv.
Write results/metrics.csv (precision, recall and F1 per method, data version and error type, plus
runtime) and the tables and figures for the paper.
"""

from __future__ import annotations

THRESHOLDS = (0.0, 0.01, 0.05)


def score(predicted: set[str], expected: set[str]) -> tuple[int, int, int]:
    """True positives, false positives and false negatives for one case."""
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
