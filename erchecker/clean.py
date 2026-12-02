"""Method B value cleaning. Owner: Nick.

Method B passes every value the checks compare through normalize(), in all four checks (key,
foreign key, cardinality and participation), via erchecker.checks.read_columns. Values that differ
only in spacing, letter case or invisible characters then count as equal.
"""

from __future__ import annotations

import unicodedata
from typing import Any

import numpy as np
import pandas as pd

# Invisible characters that can appear inside an otherwise valid identifier.
ZERO_WIDTH = ("\u200b", "\u200c", "\u200d", "\u2060", "\ufeff")
_REMOVE_ZERO_WIDTH = str.maketrans("", "", "".join(ZERO_WIDTH))


def normalize(value: Any) -> Any:
    """Return a normalized comparison string, preserving missing values."""
    if pd.isna(value):
        return value
    if isinstance(value, (float, np.floating)) and value.is_integer():
        value = int(value)
    text = unicodedata.normalize("NFKC", str(value))
    return text.translate(_REMOVE_ZERO_WIDTH).strip().casefold()
