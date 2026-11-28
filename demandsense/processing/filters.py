"""Global filters as pure functions (the sidebar UI lives in ui/filters.py)."""

from __future__ import annotations

import pandas as pd

from demandsense.processing.aggregation import filter_data


def apply_filters(df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    """Filter processed data by dates, products, category, store and region (empty = all)."""
    start, end = filters.get("dates", (None, None))
    out = filter_data(
        df,
        pd.Timestamp(start) if start else None,
        pd.Timestamp(end) if end else None,
        products=filters.get("products"),
        categories=filters.get("category"),
        stores=filters.get("store"),
    )
    if filters.get("region") and "region" in out.columns:
        out = out[out["region"].astype(str).isin(filters["region"])]
    return out


def describe_filters(filters: dict) -> str:
    parts = []
    if "dates" in filters:
        parts.append(f"{filters['dates'][0]:%d %b %Y} – {filters['dates'][1]:%d %b %Y}")
    labels = {"products": "product", "region": "region", "category": "category", "store": "store"}
    for name, label in labels.items():
        if name in filters:
            n = len(filters[name])
            parts.append(f"{n} {label}{'s' if n != 1 else ''}" if n > 2 else ", ".join(filters[name]))
    return " · ".join(parts)
