"""Product-level intelligence: one product's demand profile and plain-English insights.

Every statement is generated from computed values; thresholds are stated here so
the wording is reproducible:
  * trend          from demand_class.trend_label (p < 0.05 and ≥ ±20% change)
  * variability    CV of weekly demand: < 0.5 stable, 0.5–1 moderate, > 1 highly variable
  * recent change  last 12 complete weeks vs the 12 before (needs 24 weeks)
  * seasonality    strongest / weakest month by ratio-to-moving-average (needs 24 complete months)
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from demandsense.analysis.demand_class import classify, trend_label
from demandsense.analysis.eda import MONTHS, drop_incomplete_last
from demandsense.processing.aggregation import period_start
from demandsense.utils.formatting import compact_number, percent

RECENT_WEEKS = 12
CV_STABLE, CV_VOLATILE = 0.5, 1.0


@dataclass
class ProductProfile:
    product_id: str
    name: str
    weekly: pd.Series  # complete weeks from first sale to the last complete week
    units: float
    share: float  # of total units in the (filtered) data
    revenue: float | None
    first_sale: pd.Timestamp
    last_sale: pd.Timestamp
    mean_weekly: float
    cv: float | None
    zero_share: float
    adi: float | None
    cv2: float | None
    pattern: str
    trend: str
    trend_change: float | None
    recent_change: float | None  # last 12 weeks vs previous 12
    best_month: str | None
    worst_month: str | None
    month_index: dict[str, float] = field(default_factory=dict)  # month -> mean / overall mean


def product_profile(df: pd.DataFrame, product_id: str) -> ProductProfile:
    pid = str(product_id)
    part = df[df["product_id"].astype(str) == pid]
    if part.empty:
        raise ValueError(f"No sales for product {pid}.")
    total_units = float(df["quantity"].sum())
    weeks = part.groupby(period_start(part["date"], "W"))["quantity"].sum()
    end_week = period_start(pd.Series([df["date"].max()]), "W").iloc[0]
    weekly = weeks.reindex(pd.date_range(weeks.index.min(), end_week, freq="7D"), fill_value=0.0).astype(
        float
    )
    weekly, _ = drop_incomplete_last(weekly, df["date"].max(), "W")
    y = weekly.to_numpy()
    nonzero = y[y > 0]
    mean = float(y.mean()) if len(y) else 0.0
    cv = float(y.std(ddof=1) / mean) if len(y) > 1 and mean > 0 else None
    adi = float(len(y) / len(nonzero)) if len(nonzero) else None
    cv2 = float((nonzero.std(ddof=1) / nonzero.mean()) ** 2) if len(nonzero) > 1 else None
    pattern = (
        classify(adi if adi is not None else np.nan, cv2 if cv2 is not None else np.nan)
        if len(y) >= 8
        else "Insufficient data"
    )
    trend, change, _ = trend_label(y)
    recent = None
    if len(y) >= 2 * RECENT_WEEKS:
        last, prev = y[-RECENT_WEEKS:].sum(), y[-2 * RECENT_WEEKS : -RECENT_WEEKS].sum()
        recent = float((last - prev) / prev) if prev > 0 else None

    best = worst = None
    month_index: dict[str, float] = {}
    monthly = part.groupby(period_start(part["date"], "M"))["quantity"].sum()
    monthly = monthly.reindex(
        pd.date_range(
            monthly.index.min(), period_start(pd.Series([df["date"].max()]), "M").iloc[0], freq="MS"
        ),
        fill_value=0.0,
    )
    monthly, _ = drop_incomplete_last(monthly, df["date"].max(), "M")
    month_index = seasonal_index(monthly)
    if month_index:
        best = max(month_index, key=month_index.get)
        worst = min(month_index, key=month_index.get)

    name = ""
    if "product_name" in part.columns and part["product_name"].notna().any():
        name = str(part["product_name"].mode().iloc[0])
    return ProductProfile(
        product_id=pid,
        name=name,
        weekly=weekly,
        units=float(part["quantity"].sum()),
        share=float(part["quantity"].sum() / total_units) if total_units else 0.0,
        revenue=float(part["sales_amount"].sum()) if "sales_amount" in part.columns else None,
        first_sale=part["date"].min(),
        last_sale=part["date"].max(),
        mean_weekly=mean,
        cv=cv,
        zero_share=float((y == 0).mean()) if len(y) else 0.0,
        adi=adi,
        cv2=cv2,
        pattern=pattern,
        trend=trend,
        trend_change=None if change != change else change,
        recent_change=recent,
        best_month=best,
        worst_month=worst,
        month_index=month_index,
    )


def seasonal_index(monthly: pd.Series) -> dict[str, float]:
    """Seasonal index per calendar month by the ratio-to-moving-average method.

    A centred 2×12 moving average estimates the trend; each month is divided by
    it, and the ratios are averaged per calendar month and scaled to average 1.
    Removing the trend first stops growth (or decline) from making late months
    look seasonal. Needs at least 24 complete months.
    """
    if len(monthly) < 24 or monthly.mean() <= 0:
        return {}
    trend = monthly.rolling(12, center=True).mean().rolling(2).mean().shift(-1)
    ratio = (monthly / trend).replace([np.inf, -np.inf], np.nan).dropna()
    if ratio.empty:
        return {}
    by_month = ratio.groupby(ratio.index.month).mean()
    by_month = by_month / by_month.mean()
    return {MONTHS[m - 1]: float(v) for m, v in by_month.items()}


def variability_label(cv: float | None) -> str:
    if cv is None:
        return "Unknown"
    if cv < CV_STABLE:
        return "Stable"
    return "Moderately variable" if cv <= CV_VOLATILE else "Highly variable"


def insights(p: ProductProfile, forecast_change: float | None = None) -> list[tuple[str, str]]:
    """(kind, sentence) pairs; kind is a pill style: good / warn / risk / info / neutral."""
    out: list[tuple[str, str]] = []
    if p.trend == "Increasing":
        out.append(
            (
                "good",
                f"Demand is increasing: the fitted trend rises {percent(p.trend_change)} over its history.",
            )
        )
    elif p.trend == "Decreasing":
        out.append(
            (
                "risk",
                f"Demand is decreasing: the fitted trend falls {percent(abs(p.trend_change))} "
                "over its history.",
            )
        )
    elif p.trend == "Stable":
        out.append(("neutral", "Demand is relatively stable: no statistically significant long-term trend."))
    else:
        out.append(("neutral", "Not enough weekly history to test for a trend."))

    label = variability_label(p.cv)
    if p.cv is not None:
        kind = {"Stable": "good", "Moderately variable": "info", "Highly variable": "warn"}[label]
        out.append(
            (
                kind,
                f"{label} week to week (CV {p.cv:.2f}; a typical week sells "
                f"{compact_number(p.mean_weekly)} units on average).",
            )
        )
    if p.pattern in ("Intermittent", "Lumpy"):
        out.append(
            (
                "warn",
                f"{p.pattern} demand: {percent(p.zero_share)} of weeks had no sales, which makes "
                "forecasts and stock-risk estimates less reliable.",
            )
        )
    if p.recent_change is not None:
        direction = "up" if p.recent_change > 0 else "down"
        kind = "good" if p.recent_change > 0.1 else ("risk" if p.recent_change < -0.1 else "neutral")
        text = (
            f"The last {RECENT_WEEKS} weeks are {direction} {percent(abs(p.recent_change))} "
            f"on the {RECENT_WEEKS} weeks before"
        )
        recent_months = {MONTHS[m - 1] for m in p.weekly.index[-RECENT_WEEKS:].month}
        if p.best_month in recent_months and p.recent_change > 0.1:
            text += f", partly seasonal: the window includes its usual peak month ({p.best_month})"
            kind = "info"
        elif p.worst_month in recent_months and p.recent_change < -0.1:
            text += f", partly seasonal: the window includes its usual low month ({p.worst_month})"
            kind = "info"
        out.append((kind, text + "."))
    if p.best_month:
        out.append(
            (
                "info",
                f"Seasonal peak in {p.best_month} ({percent(p.month_index[p.best_month] - 1, signed=True)}"
                f" vs an average month); weakest in {p.worst_month} "
                f"({percent(p.month_index[p.worst_month] - 1, signed=True)}).",
            )
        )
    if forecast_change is not None:
        direction = "higher" if forecast_change > 0 else "lower"
        out.append(
            (
                "info",
                f"The forecast for the next {RECENT_WEEKS} weeks is {percent(abs(forecast_change))} "
                f"{direction} than the last {RECENT_WEEKS} weeks.",
            )
        )
    return out


def compare_products(df: pd.DataFrame, products: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(summary table, weekly matrix) for side-by-side comparison."""
    profiles = [product_profile(df, p) for p in products]
    table = pd.DataFrame(
        [
            {
                "product_id": p.product_id,
                "name": p.name,
                "units": p.units,
                "share": p.share,
                "mean_weekly": p.mean_weekly,
                "cv": p.cv,
                "variability": variability_label(p.cv),
                "pattern": p.pattern,
                "trend": p.trend,
                "recent_change": p.recent_change,
                "best_month": p.best_month,
            }
            for p in profiles
        ]
    )
    weekly = pd.concat({p.product_id: p.weekly for p in profiles}, axis=1)
    return table, weekly
