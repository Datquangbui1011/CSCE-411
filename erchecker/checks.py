"""The four constraint checks. Owner: Dat.

Method A and Method B run the same checks with different Settings:
  - Method A (strict): values are compared exactly, and one bad row flags the rule.
  - Method B (clean + tolerant): values go through erchecker.clean.normalize first, and a rule is
    flagged only if more than `threshold` of the checked rows break it.

Every check takes (rule, diagram, tables, settings) and returns a RuleResult. What each rule
means is in docs/diagram-format.md.

All four checks read the columns they compare (keys, foreign keys, junction columns) through
read_columns(), so Method B cleans values the same way in every check.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

import pandas as pd

from .diagram import Diagram, Rule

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
    return frame.apply(lambda column: column.map(settings.normalize))


def check_key(rule: Rule, diagram: Diagram, tables: Tables, settings: Settings) -> RuleResult:
    """key:<Entity> holds when the entity's key columns are never empty and never repeat.

    total: rows in the entity's table.
    violating: rows with an empty key column, plus rows whose key repeats an earlier row.
    fix: say that the key is not unique (or has empty values) and suggest adding a column to it.
    """
    raise NotImplementedError


def check_foreign_key(rule: Rule, diagram: Diagram, tables: Tables, settings: Settings) -> RuleResult:
    """foreign_key:<Relationship> (or .left / .right for a junction table) holds when every
    non-empty foreign-key value exists in the key of the entity it points to.

    total: rows whose foreign-key columns are all non-empty.
    violating: those rows whose value is not in the referenced key.
    fix: point the relationship at the entity these values belong to, or clean the data.
    """
    raise NotImplementedError


def check_cardinality(rule: Rule, diagram: Diagram, tables: Tables, settings: Settings) -> RuleResult:
    """cardinality:<Relationship> holds when no instance has more partners than allowed.

    1:N: each right instance relates to at most one left instance.
    1:1: that, and each left instance relates to at most one right instance.
    total: instances on the "one" side(s) that take part in the relationship.
    violating: those with more than one partner.
    fix: the cardinality the data actually shows (1:1 to 1:N, or 1:N to M:N).
    """
    raise NotImplementedError


def check_participation(rule: Rule, diagram: Diagram, tables: Tables, settings: Settings) -> RuleResult:
    """participation:<Relationship>.<side> holds when every instance of that side's entity takes
    part in the relationship at least once.

    total: rows in that entity's table.
    violating: rows that never appear in the relationship.
    fix: change that side's participation to partial.
    """
    raise NotImplementedError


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
