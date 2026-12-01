"""Write the correct diagram for a SQLite database from its own schema. Owner: Thang.

Usage, from the repo root:
    python -m bench.make_diagrams --data data/databases/chinook.db --out data/diagrams/chinook.json

The schema decides everything it can:
  - every table is an entity with its primary key, except junction tables (below)
  - every declared foreign key is a 1:N relationship (no foreign-key column here is declared UNIQUE,
    so none is 1:1), stored in the child table and pointing at the parent's key
  - a junction table is one whose primary key is exactly two single-column foreign keys; it becomes
    an M:N relationship, left = the table the first key column points to
  - participation: the child side of a foreign key is total when its column is NOT NULL, since then
    every child row must have a parent. Everything else is partial, because a schema cannot say
    that every parent must have a child.

Then the diagram is checked with Method A on the data. A correct diagram must be all VALID
(docs/diagram-format.md, "Correct answers for test cases"), so any participation rule the data
breaks is loosened to partial and printed. A broken key or foreign-key rule cannot be loosened, so
the script stops and names it.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

from erchecker.checks import METHOD_A, VIOLATED, run_checks
from erchecker.diagram import parse_diagram
from erchecker.loader import load_tables


def read_schema(path: Path) -> dict[str, dict[str, Any]]:
    """{table: {"pk": [columns in key order], "notnull": {columns}, "fks": [(from, to_table, to)]}}."""
    schema: dict[str, dict[str, Any]] = {}
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as con:
        tables = [
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        for table in tables:
            info = con.execute("SELECT name, \"notnull\", pk FROM pragma_table_info(?)", (table,)).fetchall()
            fk_rows = con.execute(
                'SELECT id, seq, "from", "table", "to" FROM pragma_foreign_key_list(?) ORDER BY id, seq', (table,)
            ).fetchall()
            fks: dict[int, list[tuple[str, str, str]]] = {}
            for fk_id, _seq, src, target, dst in fk_rows:
                fks.setdefault(fk_id, []).append((src, target, dst))
            schema[table] = {
                "pk": [name for name, _nn, pk in sorted(info, key=lambda r: r[2]) if pk],
                # SQLite lets a primary-key column be NULL unless it says NOT NULL; we treat keys as
                # required anyway, which is what the key rule checks.
                "notnull": {name for name, nn, pk in info if nn or pk},
                "fks": [group for _id, group in sorted(fks.items())],
            }
    return schema


def is_junction(info: dict[str, Any]) -> bool:
    fks = info["fks"]
    return (
        len(info["pk"]) == 2
        and len(fks) == 2
        and all(len(group) == 1 for group in fks)
        and sorted(group[0][0] for group in fks) == sorted(info["pk"])
    )


def build_diagram(name: str, schema: dict[str, dict[str, Any]]) -> dict[str, Any]:
    junctions = {t for t, info in schema.items() if is_junction(info)}
    entities = [
        {"name": t, "table": t, "key": info["pk"]}
        for t, info in schema.items()
        if t not in junctions and info["pk"]
    ]
    keyed = {e["name"]: e["key"] for e in entities}
    relationships: list[dict[str, Any]] = []
    for table, info in schema.items():
        if table in junctions:
            by_column = {group[0][0]: group[0] for group in info["fks"]}
            (lcol, ltable, _), (rcol, rtable, _) = (by_column[c] for c in info["pk"])
            relationships.append(
                {
                    "name": table.replace(" ", "_"),
                    "left": {"entity": ltable, "participation": "partial"},
                    "right": {"entity": rtable, "participation": "partial"},
                    "cardinality": "M:N",
                    "via": {"type": "junction", "table": table, "left_columns": [lcol], "right_columns": [rcol]},
                }
            )
            continue
        for group in info["fks"]:
            columns = [src for src, _t, _d in group]
            parent = group[0][1]
            if parent not in keyed or table not in keyed:
                continue
            if [dst for _s, _t, dst in group] != keyed[parent]:
                print(f"skipped {table}.{columns}: it does not point at {parent}'s primary key", file=sys.stderr)
                continue
            required = all(c in info["notnull"] for c in columns)
            relationships.append(
                {
                    "name": f"{table}_{'_'.join(columns)}".replace(" ", "_"),
                    "left": {"entity": parent, "participation": "partial"},
                    "right": {"entity": table, "participation": "total" if required else "partial"},
                    "cardinality": "1:N",
                    "via": {"type": "foreign_key", "table": table, "columns": columns},
                }
            )
    return {"name": name, "entities": entities, "relationships": relationships}


def loosen_to_fit(raw: dict[str, Any], tables) -> list[str]:
    """Set every participation rule the data breaks to partial. Returns what changed.

    Raises ValueError if a key or foreign-key rule is broken, since loosening cannot fix those.
    """
    results, not_ready = run_checks(parse_diagram(raw), tables, METHOD_A)
    if not_ready:
        raise ValueError(f"checks not implemented yet: {', '.join(not_ready)}")
    changes: list[str] = []
    for r in results:
        if r.status != VIOLATED:
            continue
        if r.rule.kind != "participation":
            raise ValueError(f"{r.rule.id} is broken by the data itself ({r.violating}/{r.total} rows), e.g. {r.evidence[:2]}")
        rel = next(x for x in raw["relationships"] if x["name"] == r.rule.target)
        rel[r.rule.side]["participation"] = "partial"
        changes.append(f"{r.rule.id}: total -> partial ({r.violating}/{r.total} rows never take part)")
    return changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the correct diagram JSON for a SQLite database.")
    parser.add_argument("--data", required=True, help="SQLite file")
    parser.add_argument("--out", required=True, help="diagram JSON to write")
    parser.add_argument("--name", help="diagram name (default: the file name)")
    args = parser.parse_args(argv)

    data = Path(args.data)
    raw = build_diagram(args.name or data.stem, read_schema(data))
    try:
        changes = loosen_to_fit(raw, load_tables(data))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for change in changes:
        print(f"loosened {change}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    diagram = parse_diagram(raw)
    print(
        f"{out}: {len(diagram.entities)} entities, {len(diagram.relationships)} relationships, "
        f"{len(diagram.rules())} rules, all VALID on {data}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
