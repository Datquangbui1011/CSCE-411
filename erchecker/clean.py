"""Method B value cleaning. Owner: Nick.

Method B passes every compared value through normalize() before checking keys and foreign keys,
so values that differ only in spacing, letter case or invisible characters count as equal.
"""

from __future__ import annotations

from typing import Any

# Characters that are invisible but make two strings unequal. Add more as you find them.
ZERO_WIDTH = ("​", "‌", "‍", "⁠", "﻿")


def normalize(value: Any) -> Any:
    """Return a cleaned version of `value` for comparison.

    Must:
      - return missing values (None, NaN, pd.NA) unchanged, so they still count as empty
      - turn every other value into a string, so 7 and " 7" can compare equal
      - apply Unicode NFKC normalization (unicodedata.normalize)
      - remove the ZERO_WIDTH characters
      - trim spaces at both ends
      - ignore letter case (str.casefold)
    """
    raise NotImplementedError
