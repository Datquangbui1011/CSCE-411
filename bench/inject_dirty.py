"""Add dirt to the data, in two kinds. Owner: Thang.

  - "fixable": extra spaces, letter case changes, invisible characters. Method B's cleaning
    removes these; Method A is fooled by them.
  - "unfixable": typos in key and foreign-key values, and deleted rows. No cleaning undoes these,
    so both methods see broken rows; only Method B's threshold can ignore a few of them.

Having both kinds keeps the comparison fair: with fixable dirt alone, Method B wins by design.

Dirt never changes the correct answers, which come from the diagram change on the clean data
(docs/diagram-format.md, "Correct answers for test cases"). dirty_copy() returns new tables and
leaves the originals unchanged.
"""

from __future__ import annotations

import pandas as pd

from erchecker.diagram import Diagram

KINDS = ("fixable", "unfixable")


def dirty_copy(
    tables: dict[str, pd.DataFrame], diagram: Diagram, kind: str, rate: float, seed: int = 0
) -> dict[str, pd.DataFrame]:
    """Return copies of `tables` where a `rate` share of the values in the diagram's key and
    foreign-key columns get `kind` dirt. For "unfixable", also delete a `rate` share of rows.
    Use `seed` so every run makes the same dirt."""
    raise NotImplementedError
