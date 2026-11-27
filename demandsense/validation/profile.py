"""Dataset profile shown in the preview: shape, types, missing values, duplicates."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class DatasetSummary:
    rows: int
    columns: int
    missing_cells: int
    missing_pct: float
    duplicate_rows: int
    memory_mb: float


def summarize(df: pd.DataFrame) -> DatasetSummary:
    cells = df.shape[0] * df.shape[1]
    missing = int(df.isna().sum().sum())
    return DatasetSummary(
        rows=df.shape[0],
        columns=df.shape[1],
        missing_cells=missing,
        missing_pct=(missing / cells) if cells else 0.0,
        duplicate_rows=int(df.duplicated().sum()),
        memory_mb=float(df.memory_usage(deep=True).sum()) / 1024**2,
    )


def _friendly_type(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s):
        return "boolean"
    if pd.api.types.is_integer_dtype(s):
        return "integer"
    if pd.api.types.is_float_dtype(s):
        return "decimal"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "date-time"
    return "text"


def profile_columns(df: pd.DataFrame) -> pd.DataFrame:
    """One row per column: type, non-null count, missing %, unique values, example."""
    n = len(df)
    rows = []
    for col in df.columns:
        s = df[col]
        non_null = int(s.notna().sum())
        example = s.dropna().iloc[0] if non_null else ""
        rows.append(
            {
                "Column": col,
                "Type": _friendly_type(s),
                "Non-null": non_null,
                "Missing %": (1 - non_null / n) if n else 0.0,
                "Unique": int(s.nunique(dropna=True)),
                "Example": str(example)[:40],
            }
        )
    return pd.DataFrame(rows)
