"""Add dirt to the data, in two kinds. Owner: Thang.

  - "fixable": extra spaces, letter case changes, invisible characters. Method B's cleaning
    removes these; Method A is fooled by them.
  - "unfixable": typos in key and foreign-key values, and deleted rows. No cleaning undoes these,
    so both methods see broken rows; only Method B's threshold can ignore a few of them.

Having both kinds keeps the comparison fair: with fixable dirt alone, Method B wins by design.

Dirt never changes the correct answers, which come from the diagram change on the clean data
(docs/diagram-format.md, "Correct answers for test cases"). dirty_copy() returns new tables and
leaves the originals unchanged.

Usage, from the repo root, to write a dirty copy as CSV files (for example for the booth demo):
    python -m bench.inject_dirty --data data/toy --diagram data/toy/diagram.json \
        --kind fixable --rate 0.3 --out data/toy_dirty
"""

from __future__ import annotations

import argparse
import string
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

from erchecker.clean import ZERO_WIDTH
from erchecker.diagram import Diagram, load_diagram
from erchecker.loader import load_tables

KINDS = ("fixable", "unfixable")
TYPO_CHARS = string.ascii_lowercase + string.digits


def dirty_copy(
    tables: dict[str, pd.DataFrame], diagram: Diagram, kind: str, rate: float, seed: int = 0
) -> dict[str, pd.DataFrame]:
    """Return copies of `tables` where a `rate` share of the values in the diagram's key and
    foreign-key columns get `kind` dirt. For "unfixable", also delete a `rate` share of rows.
    Use `seed` so every run makes the same dirt."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}, not {kind!r}")
    if not 0 <= rate <= 1:
        raise ValueError(f"rate must be between 0 and 1, not {rate}")
    rng = np.random.default_rng(seed)
    out = {name: frame.copy() for name, frame in tables.items()}
    add_dirt = _fixable if kind == "fixable" else _typo

    for table, column in dirt_columns(diagram):
        if table not in out or column not in out[table].columns:
            continue
        frame = out[table]
        filled = frame.index[~_is_empty(frame[column])]
        picked = _choose(filled, rate, rng)
        if not len(picked):
            continue
        dirty = [add_dirt(frame.at[i, column], rng) for i in picked]
        if kind == "fixable" and not pd.api.types.is_object_dtype(frame[column]):
            frame[column] = frame[column].astype(object)  # " 7" cannot live in an integer column
        frame.loc[picked, column] = pd.Series(dirty, index=picked, dtype=object if kind == "fixable" else None)

    if kind == "unfixable":
        for table in sorted(diagram_tables(diagram)):
            if table in out:
                frame = out[table]
                out[table] = frame.drop(index=_choose(frame.index, rate, rng))  # row numbers stay the original ones
    return out


def dirt_columns(diagram: Diagram) -> list[tuple[str, str]]:
    """Every (table, column) the checks compare: entity keys and relationship columns."""
    columns: set[tuple[str, str]] = set()
    for entity in diagram.entities.values():
        columns.update((entity.table, c) for c in entity.key)
    for rel in diagram.relationships.values():
        via = rel.via
        columns.update((via.table, c) for c in via.columns + via.left_columns + via.right_columns)
    return sorted(columns)


def diagram_tables(diagram: Diagram) -> set[str]:
    return {e.table for e in diagram.entities.values()} | {r.via.table for r in diagram.relationships.values()}


def _choose(index: pd.Index, rate: float, rng: np.random.Generator) -> pd.Index:
    count = int(round(rate * len(index)))
    if count == 0:
        return index[:0]
    return index[np.sort(rng.choice(len(index), size=count, replace=False))]


def _is_empty(column: pd.Series) -> pd.Series:
    return column.isna() | column.map(lambda v: isinstance(v, str) and v == "").astype(bool)


def _text(value: Any) -> str:
    """The value as the checks' cleaning would see it before cleaning: 7, 7.0 and "7" all give "7"."""
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


# --- fixable dirt: after cleaning (trim, casefold, NFKC, drop zero-width), equal to the original ---


def _fixable(value: Any, rng: np.random.Generator) -> str:
    text = _text(value)
    kinds: list[Callable[[str, np.random.Generator], str]] = [_spaces, _hidden]
    if text.upper() != text or text.lower() != text:
        kinds.append(_case)
    return kinds[rng.integers(len(kinds))](text, rng)


def _spaces(text: str, rng: np.random.Generator) -> str:
    where = rng.integers(3)  # before, after or both
    before = " " * int(rng.integers(1, 3)) if where in (0, 2) else ""
    after = " " * int(rng.integers(1, 3)) if where in (1, 2) else ""
    return before + text + after


def _hidden(text: str, rng: np.random.Generator) -> str:
    pos = int(rng.integers(len(text) + 1))
    return text[:pos] + ZERO_WIDTH[rng.integers(len(ZERO_WIDTH))] + text[pos:]


def _case(text: str, rng: np.random.Generator) -> str:
    return text.upper() if text.upper() != text else text.lower()


# --- unfixable dirt: a one-character typo that no cleaning can undo ---


def _typo(value: Any, rng: np.random.Generator) -> Any:
    if isinstance(value, (bool, np.bool_)):
        return value
    if isinstance(value, (int, np.integer)):
        digits = str(abs(int(value)))
        pos = int(rng.integers(len(digits)))
        choices = [d for d in "0123456789" if d != digits[pos] and not (pos == 0 and d == "0" and len(digits) > 1)]
        new = digits[:pos] + choices[rng.integers(len(choices))] + digits[pos + 1 :]
        return int(new) * (-1 if int(value) < 0 else 1)
    text = _text(value)
    if not text:
        return value
    pos = int(rng.integers(len(text)))
    old = text[pos].casefold()
    choices = [c for c in TYPO_CHARS if c != old]
    return text[:pos] + choices[rng.integers(len(choices))] + text[pos + 1 :]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write a dirty copy of the data as CSV files.")
    parser.add_argument("--data", required=True, help="SQLite file or folder of CSV files")
    parser.add_argument("--diagram", required=True, help="diagram JSON (decides which columns get dirt)")
    parser.add_argument("--kind", choices=KINDS, required=True)
    parser.add_argument("--rate", type=float, required=True, help="share of values (and rows, for unfixable) to dirty")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", required=True, help="folder for the dirty CSV files")
    args = parser.parse_args(argv)

    tables = dirty_copy(load_tables(args.data), load_diagram(args.diagram), args.kind, args.rate, args.seed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(out / f"{name}.csv", index=False, encoding="utf-8")
    print(f"{out}: {len(tables)} tables with {args.kind} dirt at rate {args.rate:g} (seed {args.seed})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
