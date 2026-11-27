"""Exploratory analysis of cleaned demand data.

Every function takes the processed DataFrame (standard columns: date,
product_id, quantity, optional sales_amount / category / store / region /
promotion) and returns numbers computed from it, plus a plain-English
interpretation built from those same numbers.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from demandsense.processing.aggregation import period_start
from demandsense.utils.formatting import compact_number, percent

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


# --------------------------------------------------------------------------
# Time series of total demand
# --------------------------------------------------------------------------
def total_demand(df: pd.DataFrame, freq: str = "D", value: str = "quantity") -> pd.Series:
    """Total per period over the full calendar from first to last date.

    Periods with no records are 0: in cleaned transaction data, no rows means
    nothing was sold (e.g. a closed day), not that data is missing.
    """
    s = df.groupby(period_start(df["date"], freq), sort=True)[value].sum()
    start, end = s.index.min(), s.index.max()
    full = {
        "D": pd.date_range(start, end, freq="D"),
        "W": pd.date_range(start, end, freq="7D"),
        "M": pd.date_range(start, end, freq="MS"),
    }[freq]
    return s.reindex(full, fill_value=0.0).rename(value)


def drop_incomplete_last(s: pd.Series, last_date: pd.Timestamp, freq: str) -> tuple[pd.Series, bool]:
    """Remove the final period if the data stops before that period ends.

    A half-finished week or month looks like a sudden drop in demand, which
    would be misleading on a trend chart. Returns (series, was_dropped).
    """
    if freq == "D" or s.empty:
        return s, False
    period_end = s.index[-1] + (pd.Timedelta(days=7) if freq == "W" else pd.offsets.MonthBegin(1))
    if pd.Timestamp(last_date).normalize() < period_end - pd.Timedelta(days=1):
        return s.iloc[:-1], True
    return s, False


def moving_average(s: pd.Series, window: int) -> pd.Series:
    """Trailing moving average (uses only past and current values)."""
    return s.rolling(window, min_periods=window).mean()


# --------------------------------------------------------------------------
# KPIs
# --------------------------------------------------------------------------
@dataclass
class Kpis:
    total_units: float
    total_revenue: float | None
    n_products: int
    n_locations: int | None
    location_label: str | None
    n_days: int
    avg_daily_units: float
    growth: float | None  # last 28 days vs previous 28 days
    recent_units: float | None
    weekly_spark: list[float]
    revenue_spark: list[float] | None
    start: pd.Timestamp
    end: pd.Timestamp


def compute_kpis(df: pd.DataFrame, window_days: int = 28, spark_weeks: int = 12) -> Kpis:
    daily = total_demand(df, "D")
    n_days = len(daily)
    growth = recent = None
    if n_days >= 2 * window_days:
        recent = float(daily.iloc[-window_days:].sum())
        previous = float(daily.iloc[-2 * window_days : -window_days].sum())
        growth = (recent - previous) / previous if previous else None
    last = df["date"].max()
    weekly, _ = drop_incomplete_last(total_demand(df, "W"), last, "W")
    has_rev = "sales_amount" in df.columns
    loc_col = "store" if "store" in df.columns else ("region" if "region" in df.columns else None)
    return Kpis(
        total_units=float(df["quantity"].sum()),
        total_revenue=float(df["sales_amount"].sum()) if has_rev else None,
        n_products=int(df["product_id"].nunique()),
        n_locations=int(df[loc_col].nunique()) if loc_col else None,
        location_label={"store": "Stores", "region": "Regions"}.get(loc_col) if loc_col else None,
        n_days=n_days,
        avg_daily_units=float(daily.mean()),
        growth=growth,
        recent_units=recent,
        weekly_spark=weekly.iloc[-spark_weeks:].tolist(),
        revenue_spark=(
            drop_incomplete_last(total_demand(df, "W", "sales_amount"), last, "W")[0]
            .iloc[-spark_weeks:]
            .tolist()
            if has_rev
            else None
        ),
        start=daily.index.min(),
        end=daily.index.max(),
    )


# --------------------------------------------------------------------------
# Breakdowns
# --------------------------------------------------------------------------
def breakdown(df: pd.DataFrame, by: str, top: int | None = None) -> pd.DataFrame:
    """Units (and revenue) per group with share of total, largest first."""
    agg = {"units": ("quantity", "sum")}
    if "sales_amount" in df.columns:
        agg["revenue"] = ("sales_amount", "sum")
    out = df.groupby(by, observed=True).agg(**agg).sort_values("units", ascending=False)
    out["share"] = out["units"] / out["units"].sum()
    if "product_name" in df.columns and by == "product_id":
        names = df.groupby("product_id", observed=True)["product_name"].agg(
            lambda s: s.mode().iloc[0] if not s.mode().empty else ""
        )
        out.insert(0, "name", names.reindex(out.index))
    out = out.reset_index().rename(columns={by: "group"})
    out["group"] = out["group"].astype(str)
    return out.head(top) if top else out


def describe_breakdown(table: pd.DataFrame, label: str) -> str:
    if table.empty:
        return ""
    top = table.iloc[0]
    top3 = table["share"].head(3).sum()
    return (
        f"The largest {label} is {top['group']} with {percent(top['share'])} of units; "
        f"the top 3 account for {percent(top3)} of total demand."
    )


# --------------------------------------------------------------------------
# Distribution and outliers
# --------------------------------------------------------------------------
@dataclass
class DistributionSummary:
    mean: float
    median: float
    std: float
    cv: float | None
    skew: float
    p95: float
    zero_share: float


def distribution_summary(s: pd.Series) -> DistributionSummary:
    mean = float(s.mean())
    return DistributionSummary(
        mean=mean,
        median=float(s.median()),
        std=float(s.std(ddof=1)) if len(s) > 1 else 0.0,
        cv=float(s.std(ddof=1) / mean) if mean and len(s) > 1 else None,
        skew=float(s.skew()) if len(s) > 2 else 0.0,
        p95=float(s.quantile(0.95)),
        zero_share=float((s == 0).mean()),
    )


def describe_distribution(d: DistributionSummary, period: str) -> str:
    shape = (
        "right-skewed (a few very large periods)"
        if d.skew > 1
        else ("roughly symmetric" if abs(d.skew) <= 1 else "left-skewed")
    )
    text = (
        f"A typical {period} sells {compact_number(d.median)} units (median); the mean is "
        f"{compact_number(d.mean)} and the distribution is {shape}."
    )
    if d.zero_share > 0:
        text += f" {percent(d.zero_share)} of {period}s had zero sales."
    return text


def robust_outliers(s: pd.Series, window: int = 7, threshold: float = 3.5) -> pd.DataFrame:
    """Flag periods far from their local level.

    Residual = value − centred rolling median; robust z = 0.6745 × residual / MAD.
    |z| > threshold (3.5 is a common choice) is flagged. Uses neighbours on both
    sides, which is fine for exploration but is never used for forecasting.
    Flags only; nothing is removed.
    """
    if len(s) < window:
        return pd.DataFrame(columns=["period", "value", "expected", "robust_z"])
    level = s.rolling(window, center=True, min_periods=1).median()
    resid = s - level
    mad = float(np.median(np.abs(resid - np.median(resid))))
    if mad == 0:
        mad = float(np.mean(np.abs(resid))) or 1.0
    z = 0.6745 * resid / mad
    mask = z.abs() > threshold
    out = pd.DataFrame(
        {
            "period": s.index[mask],
            "value": s[mask].values,
            "expected": level[mask].values,
            "robust_z": z[mask].values,
        }
    )
    return out.sort_values("robust_z", key=np.abs, ascending=False).reset_index(drop=True)


# --------------------------------------------------------------------------
# Seasonality
# --------------------------------------------------------------------------
@dataclass
class Profile:
    labels: list[str]
    mean_units: list[float]
    index: list[float]  # mean / overall mean (1.0 = average)
    n_observations: list[int]


def weekday_profile(daily: pd.Series) -> Profile:
    g = daily.groupby(daily.index.day_of_week)
    means = g.mean().reindex(range(7), fill_value=0.0)
    counts = g.size().reindex(range(7), fill_value=0)
    overall = float(daily.mean()) or 1.0
    return Profile(list(WEEKDAYS), means.tolist(), (means / overall).tolist(), counts.tolist())


def month_profile(monthly: pd.Series) -> Profile:
    g = monthly.groupby(monthly.index.month)
    means = g.mean().reindex(range(1, 13))
    counts = g.size().reindex(range(1, 13), fill_value=0)
    overall = float(monthly.mean()) or 1.0
    return Profile(
        list(MONTHS), means.fillna(0).tolist(), (means / overall).fillna(0).tolist(), counts.tolist()
    )


def describe_profile(p: Profile, unit: str) -> str:
    valid = [(lab, idx) for lab, idx, n in zip(p.labels, p.index, p.n_observations, strict=True) if n > 0]
    if not valid:
        return ""
    hi = max(valid, key=lambda t: t[1])
    lo = min(valid, key=lambda t: t[1])
    text = (
        f"{hi[0]} is the strongest {unit} ({percent(hi[1] - 1, signed=True)} vs average) and "
        f"{lo[0]} the weakest ({percent(lo[1] - 1, signed=True)})."
    )
    zero = [lab for lab, idx in valid if idx == 0]
    if zero:
        text += f" No sales are recorded on {', '.join(zero)}."
    if unit == "month" and max(p.n_observations) < 2:
        text += " Only one year of history: treat monthly patterns as indicative, not confirmed."
    return text


def year_over_year(monthly: pd.Series) -> pd.DataFrame:
    """Rows = month number, columns = year; only years present in the data."""
    frame = pd.DataFrame({"year": monthly.index.year, "month": monthly.index.month, "units": monthly.values})
    return frame.pivot(index="month", columns="year", values="units")


# --------------------------------------------------------------------------
# Trend of total demand
# --------------------------------------------------------------------------
def describe_growth(growth: float | None, recent: float | None, window_days: int = 28) -> str:
    if growth is None:
        return f"Not enough history to compare the last {window_days} days with the {window_days} before."
    direction = "up" if growth > 0 else "down"
    return (
        f"Demand in the last {window_days} days ({compact_number(recent)} units) is {direction} "
        f"{percent(abs(growth))} on the previous {window_days} days."
    )


# --------------------------------------------------------------------------
# Promotions (only when a promotion column is mapped)
# --------------------------------------------------------------------------
def promotion_uplift(df: pd.DataFrame) -> pd.DataFrame | None:
    """Mean units per product-day with vs without promotion (descriptive, not causal)."""
    if "promotion" not in df.columns or df["promotion"].isna().all():
        return None
    daily = (
        df.assign(day=df["date"].dt.normalize())
        .groupby(["product_id", "day"], observed=True)
        .agg(units=("quantity", "sum"), promo=("promotion", "max"))
        .dropna(subset=["promo"])
    )
    out = (
        daily.groupby("promo")["units"]
        .agg(["mean", "count"])
        .rename(index={0.0: "No promotion", 1.0: "Promotion"})
    )
    return out
