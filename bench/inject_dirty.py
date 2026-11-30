"""Add realistic dirt to the data: extra spaces, case changes and invisible characters. Owner: Thang.

dirty_copy() returns new tables and leaves the originals unchanged. Dirt must not change the true
answer: after erchecker.clean.normalize, a dirty value equals the original value, so labels made
on the clean data still hold. Method A should be fooled by the dirt; Method B should not.
"""

from __future__ import annotations

import pandas as pd

from erchecker.diagram import Diagram


def dirty_copy(tables: dict[str, pd.DataFrame], diagram: Diagram, rate: float, seed: int = 0) -> dict[str, pd.DataFrame]:
    """Return copies of `tables` where a `rate` share of the values in the diagram's key and
    foreign-key columns get dirt added. Use `seed` so every run makes the same dirt."""
    raise NotImplementedError
