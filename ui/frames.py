"""Display-only helpers for tables (pure pandas, no Streamlit import)."""

from __future__ import annotations

import pandas as pd


def arrow_safe(df: pd.DataFrame) -> pd.DataFrame:
    """Copy of `df` that Streamlit can always display.

    Streamlit sends tables to the browser through Apache Arrow, which needs one type
    per column. Raw files often mix types in a column, for example Excel product codes
    where most are numbers (85123) and some are text ('79323P'). Such columns are shown
    as text. The data itself is not changed; this is only for the on-screen preview.
    """
    out = df.copy()
    for col in out.columns:
        s = out[col]
        if s.dtype != object:
            continue
        kinds = {type(v) for v in s.dropna()}
        if len(kinds) > 1:
            out[col] = s.map(lambda v: v if pd.isna(v) else str(v)).astype("string")
    return out
