"""The four constraint checks. Owner: Dat.

Method A and Method B run the same checks with different Settings:
  - Method A (strict): values are compared exactly, and one bad row flags the rule.
  - Method B (clean + tolerant): values go through erchecker.clean.normalize first, and a rule is
    flagged only if more than `threshold` of the checked rows break it.

Every check takes (rule, diagram, tables, settings) and returns a RuleResult. What each rule
means is in docs/diagram-format.md.

All four checks read the columns they compare (keys, foreign keys, junction columns) through
read_columns(), so Method B cleans values the same way in every check. Evidence rows always show
the original values from the data, so a reader can see the dirt that caused a result.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

import pandas as pd

from .diagram import Diagram, Entity, Relationship, Rule

VALID = "VALID"
VIOLATED = "VIOLATED"
MAX_EVIDENCE = 5  # example rows kept for each violated rule

Tables = dict[str, pd.DataFrame]


@dataclass(frozen=True)
class Settings:
    normalize: Callable[[Any], Any] | None = None  # None: compare values exactly
    threshold: float = 0.0  # share of checked rows allowed to break a rule (0.01 = 1%)


METHOD_A = Settings()


def method_b(threshold: float) -> Settings:
    from .clean import normalize

    return Settings(normalize=normalize, threshold=threshold)


@dataclass
class RuleResult:
    rule: Rule
    status: str  # VALID or VIOLATED
    violating: int  # checked rows or instances that break the rule
    total: int  # rows or instances the rule was checked on
    evidence: list[dict[str, Any]] = field(default_factory=list)  # up to MAX_EVIDENCE examples
    fix: str | None = None  # suggested change to the diagram, when VIOLATED
    note: str | None = None  # extra information, e.g. "the data is actually 1:N"

    @property
    def rate(self) -> float:
        return self.violating / self.total if self.total else 0.0


def decide(violating: int, total: int, threshold: float) -> str:
    """VIOLATED when more than `threshold` of the checked rows break the rule."""
    if violating == 0 or total == 0:
        return VALID
    return VIOLATED if violating / total > threshold else VALID


def read_columns(tables: Tables, table: str, columns: tuple[str, ...], settings: Settings) -> pd.DataFrame:
    """A copy of the columns a check compares, cleaned with settings.normalize under Method B."""
    frame = tables[table].loc[:, list(columns)].copy()
    if settings.normalize is None:
        return frame
    # Keep nullable integers as integers. Pandas otherwise maps 7 as 7.0 next to a missing value.
    return frame.apply(lambda column: column.astype(object).map(settings.normalize))


def check_key(rule: Rule, diagram: Diagram, tables: Tables, settings: Settings) -> RuleResult:
    """key:<Entity> holds when the entity's key columns are never empty and never repeat.

    total: rows in the entity's table.
    violating: rows with an empty key column, plus rows whose key repeats an earlier row.
    """
    entity = diagram.entities[rule.target]
    keys = read_columns(tables, entity.table, entity.key, settings)
    empty = _empty_rows(keys)
    repeats = keys.duplicated(keep="first") & ~empty
    violating = int(empty.sum() + repeats.sum())
    status = decide(violating, len(keys), settings.threshold)

    result = RuleResult(rule, status, violating, len(keys))
    if status == VIOLATED:
        shown = empty | (keys.duplicated(keep=False) & ~empty)
        result.evidence = _evidence(tables[entity.table], shown, entity.key)
        problems = []
        if repeats.any():
            problems.append(f"repeats in {int(repeats.sum())} row(s)")
        if empty.any():
            problems.append(f"is empty in {int(empty.sum())} row(s)")
        result.fix = (
            f"{entity.name}'s key ({_names(entity.key)}) {' and '.join(problems)}: "
            "choose a unique, always-filled key or add a column to it"
        )
    return result


def check_foreign_key(rule: Rule, diagram: Diagram, tables: Tables, settings: Settings) -> RuleResult:
    """foreign_key:<Relationship> (or .left / .right for a junction table) holds when every
    non-empty foreign-key value exists in the key of the entity it points to.

    total: rows whose foreign-key columns are all non-empty.
    violating: those rows whose value is not in the referenced key.
    """
    rel = diagram.relationships[rule.target]
    via = rel.via
    if via.type == "foreign_key":
        columns, target = via.columns, diagram.entities[rel.left.entity]
    elif rule.side == "left":
        columns, target = via.left_columns, diagram.entities[rel.left.entity]
    else:
        columns, target = via.right_columns, diagram.entities[rel.right.entity]

    values = read_columns(tables, via.table, columns, settings)
    filled = ~_empty_rows(values)
    keys = read_columns(tables, target.table, target.key, settings)
    found = _rows_in(values[filled], keys[~_empty_rows(keys)])
    dangling = pd.Series(False, index=values.index)
    dangling[found.index[~found]] = True
    violating = int(dangling.sum())
    status = decide(violating, int(filled.sum()), settings.threshold)

    result = RuleResult(rule, status, violating, int(filled.sum()))
    if status == VIOLATED:
        result.evidence = _evidence(tables[via.table], dangling, columns)
        result.fix = (
            f"{violating} value(s) of {via.table}.{_names(columns)} are not {target.name} keys: "
            f"point {rel.name} at the entity these values belong to, or fix the data"
        )
    return result


def check_cardinality(rule: Rule, diagram: Diagram, tables: Tables, settings: Settings) -> RuleResult:
    """cardinality:<Relationship> holds when no instance has more partners than allowed.

    1:N: each right instance relates to at most one left instance.
    1:1: that, and each left instance relates to at most one right instance.
    total: instances on the "one" side(s) that take part in the relationship.
    violating: those with more than one partner.
    """
    rel = diagram.relationships[rule.target]
    left, right = diagram.entities[rel.left.entity], diagram.entities[rel.right.entity]
    pairs = _pairs(rel, diagram, tables, settings)

    # "r" instances that relate to more than one "l" break a 1:N rule; for 1:1, check both ways.
    # sort=False: dirty data can mix numbers and text in one column, which cannot be sorted.
    lefts_per_right = pairs.groupby("r", sort=False)["l"].nunique()
    too_many_lefts = lefts_per_right[lefts_per_right > 1]
    total, violating = len(lefts_per_right), len(too_many_lefts)
    too_many_rights = pd.Series(dtype=int)
    if rel.cardinality == "1:1":
        rights_per_left = pairs.groupby("l", sort=False)["r"].nunique()
        too_many_rights = rights_per_left[rights_per_left > 1]
        total += len(rights_per_left)
        violating += len(too_many_rights)
    status = decide(violating, total, settings.threshold)

    result = RuleResult(rule, status, violating, total)
    if status == VIOLATED:
        result.evidence = [
            {right.name: _plain(r), f"{left.name} partners": int(n)} for r, n in too_many_lefts.items()
        ][:MAX_EVIDENCE]
        result.evidence += [
            {left.name: _plain(l), f"{right.name} partners": int(n)} for l, n in too_many_rights.items()
        ][: MAX_EVIDENCE - len(result.evidence)]
        if rel.cardinality == "1:N" or (len(too_many_lefts) and len(too_many_rights)):
            change = "change it to M:N"
        elif len(too_many_rights):
            change = "change it to 1:N"
        else:
            change = f"swap left and right ({right.name} on the left) and use 1:N"
        result.fix = f"{rel.name} is not {rel.cardinality} in the data: {change}"
    return result


def check_participation(rule: Rule, diagram: Diagram, tables: Tables, settings: Settings) -> RuleResult:
    """participation:<Relationship>.<side> holds when every instance of that side's entity takes
    part in the relationship at least once.

    total: rows of that entity's table whose key is filled (empty keys are the key rule's problem).
    violating: those rows that never appear in the relationship.
    """
    rel = diagram.relationships[rule.target]
    side = rel.side(rule.side)
    entity = diagram.entities[side.entity]
    keys = read_columns(tables, entity.table, entity.key, settings)
    filled = ~_empty_rows(keys)

    pairs = _pairs(rel, diagram, tables, settings)
    taking_part = pairs["l" if rule.side == "left" else "r"]
    ids = _ids(keys[filled])
    absent = pd.Series(False, index=keys.index)
    absent[ids.index[~_member_of(ids, taking_part)]] = True
    violating = int(absent.sum())
    status = decide(violating, int(filled.sum()), settings.threshold)

    result = RuleResult(rule, status, violating, int(filled.sum()))
    if status == VIOLATED:
        result.evidence = _evidence(tables[entity.table], absent, entity.key)
        result.fix = (
            f"{violating} {entity.name} row(s) never take part in {rel.name}: "
            f"change {rule.side} participation to partial"
        )
    return result


CHECKS: dict[str, Callable[[Rule, Diagram, Tables, Settings], RuleResult]] = {
    "key": check_key,
    "foreign_key": check_foreign_key,
    "cardinality": check_cardinality,
    "participation": check_participation,
}


def run_checks(diagram: Diagram, tables: Tables, settings: Settings) -> tuple[list[RuleResult], list[str]]:
    """Check every rule in the diagram.

    Returns the results and the rule kinds that could not run because their check (or Method B
    cleaning) is not implemented yet.
    """
    results: list[RuleResult] = []
    not_ready: set[str] = set()
    for rule in diagram.rules():
        try:
            results.append(CHECKS[rule.kind](rule, diagram, tables, settings))
        except NotImplementedError:
            not_ready.add(rule.kind)
    return results, sorted(not_ready)


# --- helpers ---------------------------------------------------------------------------------


def _pairs(rel: Relationship, diagram: Diagram, tables: Tables, settings: Settings) -> pd.DataFrame:
    """Every relationship instance as a (left id, right id) pair, columns "l" and "r".

    Rows where either side is empty are not instances. Ids are the (cleaned) key values, a plain
    value for a one-column key and a tuple for a longer one.
    """
    left: Entity = diagram.entities[rel.left.entity]
    right: Entity = diagram.entities[rel.right.entity]
    via = rel.via
    if via.type == "foreign_key":
        # The foreign key sits in the right entity's table, next to that row's own key.
        lefts = read_columns(tables, via.table, via.columns, settings)
        rights = read_columns(tables, via.table, right.key, settings)
    else:
        lefts = read_columns(tables, via.table, via.left_columns, settings)
        rights = read_columns(tables, via.table, via.right_columns, settings)
    filled = ~(_empty_rows(lefts) | _empty_rows(rights))
    pairs = pd.DataFrame({"l": _ids(lefts[filled]), "r": _ids(rights[filled])})
    return pairs.drop_duplicates()


def _ids(frame: pd.DataFrame) -> pd.Series:
    """One id per row: the value itself for one column, a tuple for several."""
    if frame.shape[1] == 1:
        return frame.iloc[:, 0].astype(object)
    return pd.Series(list(frame.itertuples(index=False, name=None)), index=frame.index, dtype=object)


def _rows_in(rows: pd.DataFrame, keys: pd.DataFrame) -> pd.Series:
    """For each row of `rows`, whether its values (in column order) appear as a row of `keys`."""
    return _member_of(_ids(rows), _ids(keys))


def _member_of(ids: pd.Series, allowed: pd.Series) -> pd.Series:
    """Whether each id is in `allowed`. Python set lookup, so tuples and mixed types (7 vs "7")
    compare exactly as Python compares them."""
    allowed_set = set(allowed)
    return ids.map(lambda v: v in allowed_set).astype(bool)


def _empty_rows(frame: pd.DataFrame) -> pd.Series:
    """Rows where any column is missing or an empty string."""
    blank_text = frame.apply(lambda column: column.map(lambda v: isinstance(v, str) and v == "")).astype(bool)
    return (frame.isna() | blank_text).any(axis=1)


def _evidence(table: pd.DataFrame, mask: pd.Series, columns: tuple[str, ...]) -> list[dict[str, Any]]:
    """Up to MAX_EVIDENCE flagged rows, with their row number and original values."""
    rows = table.loc[mask[mask].index, list(columns)].head(MAX_EVIDENCE)
    return [{"row": int(i), **{c: _plain(v) for c, v in row.items()}} for i, row in rows.iterrows()]


def _plain(value: Any) -> Any:
    """A JSON-friendly version of a value from pandas (NA to None, numpy numbers to Python)."""
    if isinstance(value, tuple):
        return tuple(_plain(v) for v in value)
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def _names(columns: tuple[str, ...]) -> str:
    return ", ".join(columns)
