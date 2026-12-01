"""Load the data to check: a SQLite database file or a folder of CSV files.

Every table becomes a pandas DataFrame, keyed by table name (for CSV files, the file name without
.csv). CSV values are kept as text exactly as written, including spaces, letter case and invisible
characters, and only empty cells count as missing. Method A must see dirty values unchanged.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd

SQLITE_SUFFIXES = {".db", ".sqlite", ".sqlite3"}


def load_tables(source: str | Path) -> dict[str, pd.DataFrame]:
    path = Path(source)
    if path.is_dir():
        return _load_csv_folder(path)
    if path.is_file() and (path.suffix.lower() in SQLITE_SUFFIXES or _looks_like_sqlite(path)):
        return _load_sqlite(path)
    raise FileNotFoundError(f"{path}: expected a SQLite file or a folder of CSV files")


def _load_csv_folder(folder: Path) -> dict[str, pd.DataFrame]:
    files = sorted(folder.glob("*.csv"))
    if not files:
        raise FileNotFoundError(f"{folder}: no .csv files found")
    return {
        f.stem: pd.read_csv(f, dtype=str, keep_default_na=False, na_values=[""], encoding="utf-8-sig")
        for f in files
    }


def _load_sqlite(path: Path) -> dict[str, pd.DataFrame]:
    uri = f"{path.resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as con:
        names = [
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return {
            name: _whole_floats_to_int(pd.read_sql_query(f"SELECT * FROM {_quote(name)}", con))
            for name in names
        }


def _whole_floats_to_int(df: pd.DataFrame) -> pd.DataFrame:
    """Integer columns with NULLs come back from SQLite as floats (7 becomes 7.0).

    Turn them back into nullable integers so 7 and 7.0 never look like different values.
    Columns holding infinity stay floats, since infinity has no integer form.
    """
    for column in df.columns:
        values = df[column]
        if pd.api.types.is_float_dtype(values):
            present = values.dropna()
            if len(present) and np.isfinite(present).all() and (present == present.round()).all():
                df[column] = values.astype("Int64")
    return df


def _looks_like_sqlite(path: Path) -> bool:
    with path.open("rb") as fh:
        return fh.read(16) == b"SQLite format 3\x00"


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'
