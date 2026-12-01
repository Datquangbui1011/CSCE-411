"""Check whether an ER diagram's rules hold in real data.

    python run.py --data data/toy --diagram data/toy/diagram.json
    python run.py --data data/databases/chinook.db --diagram data/diagrams/chinook.json --method B --threshold 0.01

Exit code: 0 = every rule valid, 1 = at least one rule violated, 2 = input problem,
3 = a check or Method B cleaning is not implemented yet, so the result is incomplete.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from erchecker.checks import METHOD_A, VIOLATED, method_b, run_checks
from erchecker.diagram import load_diagram, missing_in_data
from erchecker.loader import load_tables
from erchecker.report import format_text, to_dict

INCOMPLETE = 3  # exit code when some rules could not be checked


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check an ER diagram's keys, cardinalities, participation and foreign keys against real data."
    )
    parser.add_argument("--data", required=True, help="SQLite file or folder of CSV files")
    parser.add_argument("--diagram", required=True, help="diagram JSON file (see docs/diagram-format.md)")
    parser.add_argument("--method", choices=("A", "B"), default="A", help="A = strict (default), B = clean + tolerant")
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.0,
        help="Method B only: share of rows allowed to break a rule, e.g. 0.01 for 1%% (default 0)",
    )
    parser.add_argument("--json", metavar="PATH", help="also write the report as JSON")
    parser.add_argument("--draw", metavar="PATH", help="also draw the diagram with broken rules in red (PNG)")
    args = parser.parse_args(argv)
    if args.method == "A" and args.threshold:
        parser.error("--threshold only applies to --method B")
    if not 0 <= args.threshold < 1:
        parser.error("--threshold must be at least 0 and below 1")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        diagram = load_diagram(args.diagram)
        tables = load_tables(args.data)
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    problems = missing_in_data(diagram, tables)
    if problems:
        print("error: the diagram names tables or columns the data does not have:", file=sys.stderr)
        print("  " + "\n  ".join(problems), file=sys.stderr)
        return 2

    settings = METHOD_A if args.method == "A" else method_b(args.threshold)
    if settings.normalize is not None:
        try:
            settings.normalize("x")
        except NotImplementedError:
            print("error: Method B cleaning (erchecker/clean.py) is not implemented yet", file=sys.stderr)
            return INCOMPLETE
    rows = sum(len(t) for t in tables.values())
    method = "A (strict)" if args.method == "A" else f"B (clean + tolerant, threshold {args.threshold:.1%})"
    print(
        f"Diagram '{diagram.name}': {len(diagram.entities)} entities, "
        f"{len(diagram.relationships)} relationships, {len(diagram.rules())} rules"
    )
    print(f"Data {args.data}: {len(tables)} tables, {rows} rows")
    print(f"Method {method}\n")

    results, not_ready = run_checks(diagram, tables, settings)
    print(format_text(results))
    if not_ready:
        print(f"\nerror: not implemented yet: {', '.join(not_ready)} checks; result is incomplete", file=sys.stderr)
        return INCOMPLETE

    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(to_dict(results), indent=2, default=str), encoding="utf-8")
    if args.draw:
        from erchecker.draw import draw_diagram

        try:
            draw_diagram(diagram, results, args.draw)
        except NotImplementedError:
            print("Drawing is not implemented yet.", file=sys.stderr)

    return 1 if any(r.status == VIOLATED for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
