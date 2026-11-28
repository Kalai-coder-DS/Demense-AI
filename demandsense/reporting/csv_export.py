"""CSV export with spreadsheet-formula injection protection.

A text cell that starts with = + - @ (or a tab / carriage return) can be run as a
formula when the CSV is opened in Excel or Google Sheets. Such cells are prefixed
with an apostrophe so they are shown as plain text. Numbers are left untouched.
"""

from __future__ import annotations

import pandas as pd

_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value):
    if isinstance(value, str) and value.startswith(_DANGEROUS):
        return "'" + value
    return value


def safe_frame(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if out[col].dtype == object or pd.api.types.is_string_dtype(out[col]):
            out[col] = out[col].map(_safe_cell)
    out.columns = [_safe_cell(str(c)) for c in out.columns]
    return out


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    """UTF-8 with BOM so Excel shows non-ASCII characters correctly."""
    return safe_frame(df).to_csv(index=False).encode("utf-8-sig")
