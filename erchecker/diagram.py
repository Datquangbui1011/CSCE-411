"""Load ER diagrams written in the project's JSON format and list the rules they imply.

The format and the rule ids are described in docs/diagram-format.md.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

CARDINALITIES = ("1:1", "1:N", "M:N")
PARTICIPATIONS = ("total", "partial")
SIDES = ("left", "right")


class DiagramError(ValueError):
    """The diagram does not follow the format. The message lists every problem found."""


@dataclass(frozen=True)
class Entity:
    name: str
    table: str
    key: tuple[str, ...]


@dataclass(frozen=True)
class Side:
    entity: str
    participation: str  # "total" or "partial"


@dataclass(frozen=True)
class Via:
    """How a relationship is stored in the data."""

    type: str  # "foreign_key" or "junction"
    table: str
    columns: tuple[str, ...] = ()  # foreign_key: columns in the right entity's table
    left_columns: tuple[str, ...] = ()  # junction: columns pointing to the left entity's key
    right_columns: tuple[str, ...] = ()  # junction: columns pointing to the right entity's key


@dataclass(frozen=True)
class Relationship:
    name: str
    left: Side
    right: Side
    cardinality: str  # "1:1", "1:N" or "M:N"
    via: Via

    def side(self, which: str) -> Side:
        return self.left if which == "left" else self.right


@dataclass(frozen=True)
class Rule:
    """One constraint to test. The id is also the label used for test cases."""

    id: str
    kind: str  # "key", "foreign_key", "cardinality" or "participation"
    target: str  # entity name for key rules, relationship name for the rest
    side: str | None = None  # "left" or "right" for participation and junction foreign keys


@dataclass(frozen=True)
class Diagram:
    name: str
    entities: dict[str, Entity]
    relationships: dict[str, Relationship]

    def rules(self) -> list[Rule]:
        """Every rule the diagram implies, in a stable order."""
        rules = [Rule(f"key:{e.name}", "key", e.name) for e in self.entities.values()]
        for rel in self.relationships.values():
            if rel.via.type == "foreign_key":
                rules.append(Rule(f"foreign_key:{rel.name}", "foreign_key", rel.name))
            else:
                for s in SIDES:
                    rules.append(Rule(f"foreign_key:{rel.name}.{s}", "foreign_key", rel.name, s))
            if rel.cardinality != "M:N":
                rules.append(Rule(f"cardinality:{rel.name}", "cardinality", rel.name))
            for s in SIDES:
                if rel.side(s).participation == "total":
                    rules.append(Rule(f"participation:{rel.name}.{s}", "participation", rel.name, s))
        return rules


def load_diagram(path: str | Path) -> Diagram:
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DiagramError(f"{path}: not valid JSON ({exc})") from exc
    return parse_diagram(raw)


def parse_diagram(raw: Any) -> Diagram:
    """Build a Diagram from parsed JSON, or raise DiagramError listing every problem."""
    if not isinstance(raw, dict):
        raise DiagramError("the diagram must be a JSON object")
    errors: list[str] = []
    name = _get_str(raw, "name", "diagram", errors)

    entities: dict[str, Entity] = {}
    raw_entities = raw.get("entities")
    if not isinstance(raw_entities, list) or not raw_entities:
        errors.append("diagram.entities: must be a non-empty list")
        raw_entities = []
    for i, item in enumerate(raw_entities):
        where = f"entities[{i}]"
        if not isinstance(item, dict):
            errors.append(f"{where}: must be an object")
            continue
        entity = Entity(
            _get_str(item, "name", where, errors),
            _get_str(item, "table", where, errors),
            _get_columns(item, "key", where, errors),
        )
        if entity.name in entities:
            errors.append(f"{where}.name: duplicate entity '{entity.name}'")
        elif entity.name:
            entities[entity.name] = entity

    relationships: dict[str, Relationship] = {}
    raw_rels = raw.get("relationships", [])
    if not isinstance(raw_rels, list):
        errors.append("diagram.relationships: must be a list")
        raw_rels = []
    for i, item in enumerate(raw_rels):
        where = f"relationships[{i}]"
        if not isinstance(item, dict):
            errors.append(f"{where}: must be an object")
            continue
        rel = _parse_relationship(item, where, entities, errors)
        if rel is None:
            continue
        if rel.name in relationships:
            errors.append(f"{where}.name: duplicate relationship '{rel.name}'")
        else:
            relationships[rel.name] = rel

    if errors:
        raise DiagramError("\n".join(errors))
    return Diagram(name, entities, relationships)


def missing_in_data(diagram: Diagram, tables: Mapping[str, Any]) -> list[str]:
    """Tables and columns the diagram names that the data does not have."""
    problems: list[str] = []

    def need(table: str, columns: tuple[str, ...], who: str) -> None:
        if table not in tables:
            problems.append(f"{who}: table '{table}' not found")
            return
        present = set(tables[table].columns)
        for column in columns:
            if column not in present:
                problems.append(f"{who}: column '{table}.{column}' not found")

    for entity in diagram.entities.values():
        need(entity.table, entity.key, f"entity {entity.name}")
    for rel in diagram.relationships.values():
        via = rel.via
        need(via.table, via.columns + via.left_columns + via.right_columns, f"relationship {rel.name}")
    return problems


def _parse_relationship(
    item: dict, where: str, entities: dict[str, Entity], errors: list[str]
) -> Relationship | None:
    start = len(errors)
    name = _get_str(item, "name", where, errors)
    sides: dict[str, Side] = {}
    for s in SIDES:
        raw_side = item.get(s)
        if not isinstance(raw_side, dict):
            errors.append(f"{where}.{s}: must be an object with 'entity' and 'participation'")
            continue
        entity = _get_str(raw_side, "entity", f"{where}.{s}", errors)
        if entity and entity not in entities:
            errors.append(f"{where}.{s}.entity: unknown entity '{entity}'")
        participation = raw_side.get("participation")
        if participation not in PARTICIPATIONS:
            errors.append(f"{where}.{s}.participation: must be 'total' or 'partial'")
        sides[s] = Side(entity, participation)
    cardinality = item.get("cardinality")
    if cardinality not in CARDINALITIES:
        errors.append(f"{where}.cardinality: must be one of {', '.join(CARDINALITIES)}")
    via = _parse_via(item.get("via"), f"{where}.via", errors)
    if len(errors) > start:
        return None

    rel = Relationship(name, sides["left"], sides["right"], cardinality, via)
    _check_via_fits(rel, entities, where, errors)
    return rel if len(errors) == start else None


def _parse_via(raw: Any, where: str, errors: list[str]) -> Via | None:
    if not isinstance(raw, dict):
        errors.append(f"{where}: must be an object")
        return None
    kind = raw.get("type")
    table = _get_str(raw, "table", where, errors)
    if kind == "foreign_key":
        return Via(kind, table, columns=_get_columns(raw, "columns", where, errors))
    if kind == "junction":
        return Via(
            kind,
            table,
            left_columns=_get_columns(raw, "left_columns", where, errors),
            right_columns=_get_columns(raw, "right_columns", where, errors),
        )
    errors.append(f"{where}.type: must be 'foreign_key' or 'junction'")
    return None


def _check_via_fits(rel: Relationship, entities: dict[str, Entity], where: str, errors: list[str]) -> None:
    left, right = entities[rel.left.entity], entities[rel.right.entity]
    via = rel.via
    if via.type == "foreign_key":
        if rel.cardinality == "M:N":
            errors.append(f"{where}.via: an M:N relationship needs a junction table, not a foreign key")
        if via.table != right.table:
            errors.append(
                f"{where}.via.table: a foreign key lives in the right entity's table "
                f"('{right.table}'), not '{via.table}'"
            )
        if len(via.columns) != len(left.key):
            errors.append(
                f"{where}.via.columns: {len(via.columns)} column(s) cannot point to "
                f"{left.name}'s {len(left.key)}-column key"
            )
        return
    for s, columns, entity in (("left", via.left_columns, left), ("right", via.right_columns, right)):
        if len(columns) != len(entity.key):
            errors.append(
                f"{where}.via.{s}_columns: {len(columns)} column(s) cannot point to "
                f"{entity.name}'s {len(entity.key)}-column key"
            )


def _get_str(obj: dict, field: str, where: str, errors: list[str]) -> str:
    value = obj.get(field)
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{where}.{field}: must be a non-empty string")
        return ""
    return value


def _get_columns(obj: dict, field: str, where: str, errors: list[str]) -> tuple[str, ...]:
    value = obj.get(field)
    if not isinstance(value, list) or not value or not all(isinstance(c, str) and c for c in value):
        errors.append(f"{where}.{field}: must be a non-empty list of column names")
        return ()
    return tuple(value)
