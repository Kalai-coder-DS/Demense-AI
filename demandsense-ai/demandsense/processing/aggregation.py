"""Aggregate cleaned rows into daily / weekly / monthly demand, and filter data."""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd

from demandsense.exceptions import DataValidationError

FREQ_LABELS = {"D": "Daily", "W": "Weekly (Mon–Sun)", "M": "Monthly"}


def period_start(dates: pd.Series, freq: str) -> pd.Series:
    """Map each date to the start of its period (weeks start on Monday)."""
    if freq == "D":
        return dates.dt.normalize()
    if freq == "W":
        return dates.dt.to_period("W-SUN").dt.start_time
    if freq == "M":
        return dates.dt.to_period("M").dt.start_time
    raise ValueError(f"freq must be one of {tuple(FREQ_LABELS)}")


def aggregate_demand(df: pd.DataFrame, freq: str = "W", by: Sequence[str] = ("product_id",)) -> pd.DataFrame:
    """Sum quantity (and sales amount if present) per period and group.

    Only periods that have records appear here; filling calendar gaps with
    zeros is a forecasting decision made per product in Phase 4.
    """
    by = list(by)
    missing = [c for c in by if c not in df.columns]
    if missing:
        raise DataValidationError(f"Cannot group by missing column(s): {', '.join(missing)}.")
    values = ["quantity"] + (["sales_amount"] if "sales_amount" in df.columns else [])
    work = df[by + values].assign(period=period_start(df["date"], freq))
    out = (
        work.groupby(["period", *by], observed=True, sort=True)
        .agg(**{v: (v, "sum") for v in values}, records=("quantity", "size"))
        .reset_index()
    )
    if abs(out["quantity"].sum() - df["quantity"].sum()) > 1e-6 * max(1.0, abs(df["quantity"].sum())):
        raise DataValidationError("Aggregated units do not match cleaned units (aggregation error).")
    return out


def filter_data(
    df: pd.DataFrame,
    start: pd.Timestamp | None = None,
    end: pd.Timestamp | None = None,
    products: Sequence[str] | None = None,
    categories: Sequence[str] | None = None,
    stores: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Boolean-mask filter (no copy of unused columns). Empty selections mean 'all'."""
    mask = pd.Series(True, index=df.index)
    if start is not None:
        mask &= df["date"] >= pd.Timestamp(start)
    if end is not None:
        mask &= df["date"] < pd.Timestamp(end) + pd.Timedelta(days=1)  # inclusive end date
    for col, chosen in (("product_id", products), ("category", categories), ("store", stores)):
        if chosen and col in df.columns:
            mask &= df[col].astype("string").isin([str(c) for c in chosen])
    return df.loc[mask]
