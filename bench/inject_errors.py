"""Make wrong diagrams from a correct one, changing one rule per case. Owner: Thang.

Usage, from the repo root:
    python -m bench.inject_errors --diagram data/diagrams/chinook.json \
        --data data/databases/chinook.db --out data/cases/chinook

Writes one diagram JSON per case, a labels.csv with one row per case and broken rule:
    case_id, error_type, rule_id, change
and a meta.json naming the database and correct diagram the cases were made from.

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

import argparse
import copy
import csv
import json
import os
import random
import sqlite3
import sys
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

from erchecker.checks import METHOD_A, VIOLATED, run_checks
from erchecker.diagram import DiagramError, load_diagram, missing_in_data, parse_diagram
from erchecker.loader import load_tables

ERROR_TYPES = ("cardinality", "participation", "key", "foreign_key")
MAX_PER_TARGET = 3  # key: candidate columns per entity; foreign_key: wrong targets per relationship


def make_cases(
    diagram_obj: dict[str, Any],
    tables: dict[str, pd.DataFrame],
    seed: int = 0,
    max_per_target: int | None = MAX_PER_TARGET,
) -> list[dict[str, Any]]:
    """Return one dict per case: {"diagram": <changed diagram JSON object>, "error_type": ...,
    "change": <short description>, "rule_ids": <every rule id the change breaks>}.

    Key and foreign-key changes have many candidates (every column, every other entity), so at most
    `max_per_target` are kept per entity or relationship, picked with `seed`. None keeps them all.
    Raises ValueError if the correct diagram is not all VALID on `tables`.
    """
    base_broken = _violated(parse_diagram(diagram_obj), tables)
    if base_broken:
        raise ValueError(
            "the correct diagram must be all VALID on the clean data, but these rules are broken: "
            + ", ".join(sorted(base_broken))
        )
    rng = random.Random(seed)
    cases: list[dict[str, Any]] = []
    for error_type, change, changed in _candidates(diagram_obj, tables, rng, max_per_target):
        try:
            diagram = parse_diagram(changed)
        except DiagramError:
            continue  # not a diagram the format allows, so not a test case
        rule_ids = sorted(_violated(diagram, tables) - base_broken)
        if rule_ids:
            cases.append({"diagram": changed, "error_type": error_type, "change": change, "rule_ids": rule_ids})
    return cases


def _violated(diagram, tables) -> set[str]:
    results, not_ready = run_checks(diagram, tables, METHOD_A)
    if not_ready:
        raise RuntimeError(f"checks not implemented yet: {', '.join(not_ready)}")
    return {r.rule.id for r in results if r.status == VIOLATED}


def _candidates(
    raw: dict[str, Any], tables: dict[str, pd.DataFrame], rng: random.Random, limit: int | None
) -> Iterator[tuple[str, str, dict[str, Any]]]:
    """Every stricter change to the diagram, as (error_type, change, changed diagram)."""
    rels = raw["relationships"]
    entities = raw["entities"]

    for i, rel in enumerate(rels):
        name = rel["name"]
        if rel["cardinality"] == "1:N":
            changed = copy.deepcopy(raw)
            changed["relationships"][i]["cardinality"] = "1:1"
            yield "cardinality", f"{name}: 1:N -> 1:1", changed
        elif rel["cardinality"] == "M:N":
            # The "one" side goes on the left, so try each entity as the "one" side.
            changed = copy.deepcopy(raw)
            changed["relationships"][i]["cardinality"] = "1:N"
            yield "cardinality", f"{name}: M:N -> 1:N ({rel['left']['entity']} is the one side)", changed
            changed = copy.deepcopy(raw)
            swapped = changed["relationships"][i]
            swapped["cardinality"] = "1:N"
            swapped["left"], swapped["right"] = swapped["right"], swapped["left"]
            via = swapped["via"]
            via["left_columns"], via["right_columns"] = via["right_columns"], via["left_columns"]
            yield "cardinality", f"{name}: M:N -> 1:N ({rel['right']['entity']} is the one side)", changed

    for i, rel in enumerate(rels):
        for side in ("left", "right"):
            if rel[side]["participation"] == "partial":
                changed = copy.deepcopy(raw)
                changed["relationships"][i][side]["participation"] = "total"
                yield "participation", f"{rel['name']}.{side} ({rel[side]['entity']}): partial -> total", changed

    for i, entity in enumerate(entities):
        table = tables.get(entity["table"])
        if table is None:
            continue
        key = entity["key"]
        options = [
            (pos, column)
            for pos in range(len(key))
            for column in table.columns
            if column not in key and _has_repeats_or_blanks(table[column])
        ]
        for pos, column in _pick(options, rng, limit):
            changed = copy.deepcopy(raw)
            new_key = list(key)
            new_key[pos] = column
            changed["entities"][i]["key"] = new_key
            yield "key", f"{entity['name']}: key {key} -> {new_key}", changed

    key_length = {e["name"]: len(e["key"]) for e in entities}
    for i, rel in enumerate(rels):
        current = rel["left"]["entity"]
        options = [
            e["name"] for e in entities if e["name"] != current and key_length[e["name"]] == key_length[current]
        ]
        for other in _pick(options, rng, limit):
            changed = copy.deepcopy(raw)
            changed["relationships"][i]["left"]["entity"] = other
            yield "foreign_key", f"{rel['name']}: left entity {current} -> {other}", changed


def _has_repeats_or_blanks(column: pd.Series) -> bool:
    """Whether a column would break the key rule: some value is empty or repeats."""
    try:
        blank = column.isna() | column.map(lambda v: isinstance(v, str) and v == "").astype(bool)
        return bool(blank.any() or column[~blank].duplicated().any())
    except TypeError:  # unhashable values
        return False


def _pick(options: list, rng: random.Random, limit: int | None) -> list:
    if limit is None or len(options) <= limit:
        return options
    return sorted(rng.sample(options, limit), key=options.index)


def write_cases(cases: list[dict[str, Any]], out: Path, meta: dict[str, Any]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("case_*.json"):  # a smaller rerun must not leave stale cases behind
        old.unlink()
    with (out / "labels.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["case_id", "error_type", "rule_id", "change"])
        for n, case in enumerate(cases, start=1):
            case_id = f"case_{n:04d}"
            (out / f"{case_id}.json").write_text(json.dumps(case["diagram"], indent=2) + "\n", encoding="utf-8")
            for rule_id in case["rule_ids"]:
                writer.writerow([case_id, case["error_type"], rule_id, case["change"]])
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make labeled wrong diagrams from a correct one.")
    parser.add_argument("--diagram", required=True, help="correct diagram JSON")
    parser.add_argument("--data", required=True, help="SQLite file or folder of CSV files")
    parser.add_argument("--out", required=True, help="folder for the case diagrams and labels.csv")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--max-per-target",
        type=int,
        default=MAX_PER_TARGET,
        help=f"key and foreign-key changes kept per entity or relationship (default {MAX_PER_TARGET}; 0 = all)",
    )
    args = parser.parse_args(argv)
    if args.max_per_target < 0:
        parser.error("--max-per-target must be 0 (keep all) or more")

    try:
        diagram = load_diagram(args.diagram)  # the format's own error messages
        raw = json.loads(Path(args.diagram).read_text(encoding="utf-8"))
        tables = load_tables(args.data)
    except (OSError, ValueError, sqlite3.Error) as exc:  # same input problems as run.py; DiagramError is a ValueError
        print(f"error: {exc}", file=sys.stderr)
        return 2
    problems = missing_in_data(diagram, tables)
    if problems:
        print("error: " + "; ".join(problems), file=sys.stderr)
        return 2
    try:
        cases = make_cases(raw, tables, seed=args.seed, max_per_target=args.max_per_target or None)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    meta = {
        "path_base": "case_folder",
        "data": os.path.relpath(Path(args.data).resolve(), Path(args.out).resolve()),
        "correct_diagram": os.path.relpath(Path(args.diagram).resolve(), Path(args.out).resolve()),
        "seed": args.seed,
        "max_per_target": args.max_per_target,
        "cases": len(cases),
    }
    write_cases(cases, Path(args.out), meta)
    by_type = {t: sum(c["error_type"] == t for c in cases) for t in ERROR_TYPES}
    labels = sum(len(c["rule_ids"]) for c in cases)
    print(f"{args.out}: {len(cases)} cases, {labels} label rows; " + ", ".join(f"{t} {n}" for t, n in by_type.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
