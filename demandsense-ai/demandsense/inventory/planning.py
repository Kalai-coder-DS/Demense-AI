"""Inventory planning from a demand forecast and its measured error.

Definitions (L = supplier lead time, R = review period, both in days):

  Lead-time demand (LTD)   expected units sold during L days, from the forecast
  σ_L                      forecast-error standard deviation over L days
                           = σ_period × √(L / days per period), where σ_period is the
                           RMSE of the model's rolling-backtest errors (a measure of
                           FORECAST uncertainty, not just of demand variability)
  Safety stock (SS)        z × σ_L, z = normal quantile of the target service level
  Reorder point (ROP)      LTD + SS — order when stock falls to this level
  Order-up-to level        expected demand over L + R days + z × σ_(L+R)
  Suggested order          order-up-to − stock − on order, rounded up to the pack size,
                           at least the MOQ; only when stock + on order ≤ ROP
  Days of cover            stock ÷ average daily forecast demand
  Stockout risk            P(demand during L > stock + on order) under a normal approximation;
                           not shown for intermittent demand, where normality is a poor assumption

All results are planning suggestions. They are only as good as the forecast and inputs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats

DAYS_PER_PERIOD = {"D": 1.0, "W": 7.0, "M": 30.4375}
INTERMITTENT = ("Intermittent", "Lumpy")

ASSUMPTIONS = (
    "Lead time is fixed (no supplier delays or variation).",
    "Forecast errors are roughly normal and independent between periods; σ comes from the model's "
    "out-of-sample backtest errors.",
    "Stock is reviewed every review period and orders arrive after the lead time.",
    "Unmet demand is lost or back-ordered outside this calculation; recorded sales may already be "
    "lower than true demand if past stock-outs occurred.",
    "Costs (ordering, holding, stock-out) are not optimised; the service level is the policy lever.",
)


@dataclass(frozen=True)
class InventoryInputs:
    current_stock: float
    lead_time_days: int
    service_level: float = 0.95
    review_period_days: int = 7
    on_order: float = 0.0
    moq: float = 0.0
    pack_size: float = 1.0
    overstock_days: int = 90

    def __post_init__(self) -> None:
        if self.current_stock < 0 or self.on_order < 0:
            raise ValueError("Stock and on-order quantities cannot be negative.")
        if not 1 <= self.lead_time_days <= 365:
            raise ValueError("Lead time must be between 1 and 365 days.")
        if not 0 <= self.review_period_days <= 365:
            raise ValueError("Review period must be between 0 and 365 days.")
        if not 0.5 <= self.service_level < 1:
            raise ValueError("Service level must be at least 50% and below 100%.")
        if self.moq < 0 or self.pack_size <= 0:
            raise ValueError("MOQ cannot be negative and pack size must be positive.")


@dataclass
class InventoryPlan:
    lead_time_demand: float
    safety_stock: float
    reorder_point: float
    order_up_to: float
    suggested_order: float
    days_of_cover: float | None  # None = no forecast demand (infinite cover)
    stockout_risk: float | None  # None = not estimated (intermittent demand)
    projected_stockout_day: int | None  # first day projected stock < 0 without new orders
    status: str
    status_kind: str  # pill style: risk / warn / info / good
    sigma_period: float
    z: float
    projection: pd.DataFrame  # day, expected stock, lower, upper
    notes: list[str] = field(default_factory=list)


def daily_rates(forecast: pd.Series, freq: str) -> np.ndarray:
    """Spread each period's forecast evenly over its days (months use their real length)."""
    if freq == "D":
        return forecast.to_numpy(dtype=float)
    idx = forecast.index
    rates = []
    for i, (start, value) in enumerate(forecast.items()):
        if i + 1 < len(idx):
            days = (idx[i + 1] - start).days
        else:
            days = int(round(DAYS_PER_PERIOD[freq])) if freq == "W" else start.days_in_month
        rates.extend([float(value) / days] * days)
    return np.asarray(rates)


def _demand_over(rates: np.ndarray, days: int) -> tuple[float, bool]:
    """Expected demand over the next `days`; extends with the average rate if the forecast is shorter."""
    if days <= len(rates):
        return float(rates[:days].sum()), False
    extra = days - len(rates)
    return float(rates.sum() + extra * (rates.mean() if len(rates) else 0.0)), True


def _round_order(qty: float, moq: float, pack: float) -> float:
    if qty <= 0:
        return 0.0
    qty = max(qty, moq)
    return float(math.ceil(qty / pack - 1e-9) * pack)


def plan_inventory(
    forecast: pd.Series,
    sigma_period: float,
    freq: str,
    inputs: InventoryInputs,
    pattern: str | None = None,
) -> InventoryPlan:
    if sigma_period < 0 or not np.isfinite(sigma_period):
        raise ValueError("Forecast error must be a finite, non-negative number.")
    dpp = DAYS_PER_PERIOD[freq]
    rates = daily_rates(forecast, freq)
    notes: list[str] = []
    z = float(stats.norm.ppf(inputs.service_level))
    L, R = inputs.lead_time_days, inputs.review_period_days

    ltd, ext1 = _demand_over(rates, L)
    protect, ext2 = _demand_over(rates, L + R)
    if ext1 or ext2:
        notes.append(
            f"The forecast covers {len(rates)} days, less than lead time + review ({L + R} days); "
            "the remainder uses the average forecast rate."
        )
    sigma_l = sigma_period * math.sqrt(L / dpp)
    sigma_lr = sigma_period * math.sqrt((L + R) / dpp)
    ss = z * sigma_l
    rop = ltd + ss
    order_up_to = protect + z * sigma_lr
    position = inputs.current_stock + inputs.on_order
    raw_order = order_up_to - position if position <= rop else 0.0
    order = _round_order(raw_order, inputs.moq, inputs.pack_size)
    if raw_order > 0 and order != raw_order:
        notes.append(f"Order rounded from {raw_order:,.0f} to {order:,.0f} for MOQ / pack size.")

    avg_daily = float(rates.mean()) if len(rates) else 0.0
    cover = inputs.current_stock / avg_daily if avg_daily > 0 else None

    if pattern in INTERMITTENT:
        risk = None
        notes.append(
            f"Stockout risk not estimated: demand is {pattern.lower()}, so the normal "
            "approximation would be unreliable. Use the projection and judgement."
        )
    elif sigma_l > 0:
        risk = float(1 - stats.norm.cdf((position - ltd) / sigma_l))
    else:
        risk = 1.0 if position < ltd else 0.0

    days = np.arange(1, len(rates) + 1)
    expected = inputs.current_stock - np.cumsum(rates)
    spread = z * sigma_period * np.sqrt(days / dpp)
    projection = pd.DataFrame(
        {"day": days, "expected": expected, "lower": expected - spread, "upper": expected + spread}
    )
    below = np.nonzero(expected < 0)[0]
    stockout_day = int(days[below[0]]) if len(below) else None

    if position < ltd:
        status, kind = "Stockout likely before replenishment", "risk"
    elif position <= rop:
        status, kind = "Reorder now", "warn"
    elif cover is None and inputs.current_stock > 0:
        status, kind = "Overstock (no forecast demand)", "info"
    elif cover is not None and cover > inputs.overstock_days:
        status, kind = "Overstock", "info"
    else:
        status, kind = "Healthy", "good"

    return InventoryPlan(
        lead_time_demand=ltd,
        safety_stock=ss,
        reorder_point=rop,
        order_up_to=order_up_to,
        suggested_order=order,
        days_of_cover=cover,
        stockout_risk=risk,
        projected_stockout_day=stockout_day,
        status=status,
        status_kind=kind,
        sigma_period=sigma_period,
        z=z,
        projection=projection,
        notes=notes,
    )


def forecast_sigma(actual: np.ndarray, forecast: np.ndarray) -> float:
    """RMSE of out-of-sample errors = σ of forecast error per period."""
    a, f = np.asarray(actual, dtype=float), np.asarray(forecast, dtype=float)
    return float(np.sqrt(np.mean((a - f) ** 2))) if len(a) else float("nan")


def inventory_from_data(df: pd.DataFrame) -> pd.DataFrame:
    """Per product: latest recorded inventory level and median lead time, when those columns exist."""
    out = pd.DataFrame(index=pd.Index(df["product_id"].astype(str).unique(), name="product_id"))
    if "inventory_level" in df.columns:
        inv = df.dropna(subset=["inventory_level"]).sort_values("date")
        out["current_stock"] = inv.groupby(inv["product_id"].astype(str))["inventory_level"].last()
        out["stock_date"] = inv.groupby(inv["product_id"].astype(str))["date"].last()
    if "lead_time" in df.columns:
        out["lead_time_days"] = df.groupby(df["product_id"].astype(str))["lead_time"].median()
    return out
