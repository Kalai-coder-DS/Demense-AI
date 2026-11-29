"""Prepare one product's demand history as a regular time series."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from demandsense.analysis.eda import drop_incomplete_last
from demandsense.exceptions import InsufficientDataError
from demandsense.processing.aggregation import period_start

SEASON_LENGTH = {"D": 7, "W": 52, "M": 12}  # one weekly / yearly / yearly cycle
STEP = {"D": pd.Timedelta(days=1), "W": pd.Timedelta(days=7), "M": pd.offsets.MonthBegin(1)}
MAX_HORIZON = {"D": 90, "W": 26, "M": 12}
MIN_OBSERVATIONS = 8


@dataclass
class PreparedSeries:
    y: pd.Series  # regular index (period starts), float, no NaN
    freq: str
    product_id: str
    notes: list[str] = field(default_factory=list)

    @property
    def season(self) -> int:
        return SEASON_LENGTH[self.freq]


def future_index(last: pd.Timestamp, horizon: int, freq: str) -> pd.DatetimeIndex:
    step = {"D": "D", "W": "7D", "M": "MS"}[freq]
    start = last + STEP[freq]
    return pd.date_range(start, periods=horizon, freq=step)


def prepare_series(
    df: pd.DataFrame, product_id: str, freq: str = "W", store: str | None = None
) -> PreparedSeries:
    """Aggregate one product (optionally one store) to a regular series.

    * Starts at the product's first sale: earlier periods are not zero demand,
      the product simply did not exist yet.
    * Periods without sales after that are filled with 0 (in cleaned
      transaction data, no rows means nothing was sold).
    * Ends at the dataset's last date (later zeros mean the product stopped selling).
    * An incomplete final period is dropped so it is not mistaken for a demand drop.
    """
    mask = df["product_id"].astype(str) == str(product_id)
    if store is not None and "store" in df.columns:
        mask &= df["store"].astype(str) == str(store)
    part = df.loc[mask, ["date", "quantity"]]
    if part.empty:
        raise InsufficientDataError(f"No sales found for product {product_id}.")

    last_date = df["date"].max()
    s = part.groupby(period_start(part["date"], freq))["quantity"].sum()
    end = period_start(pd.Series([last_date]), freq).iloc[0]
    step = {"D": "D", "W": "7D", "M": "MS"}[freq]
    s = s.reindex(pd.date_range(s.index.min(), end, freq=step), fill_value=0.0).astype(float)
    notes = []
    s, dropped = drop_incomplete_last(s, last_date, freq)
    if s.empty:  # e.g. all sales fall inside one unfinished week
        raise InsufficientDataError(
            f"No complete periods of history for {product_id} yet; at least {MIN_OBSERVATIONS} are needed."
        )
    if dropped:
        notes.append(f"Incomplete final period after {s.index[-1]:%d %b %Y} excluded.")
    zero_filled = int((s == 0).sum())
    if zero_filled:
        notes.append(f"{zero_filled} periods with no sales were treated as zero demand.")
    if len(s) < MIN_OBSERVATIONS:
        raise InsufficientDataError(
            f"Only {len(s)} periods of history for {product_id}; at least {MIN_OBSERVATIONS} are needed."
        )
    s.name = str(product_id)
    return PreparedSeries(y=s, freq=freq, product_id=str(product_id), notes=notes)
