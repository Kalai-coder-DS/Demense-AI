"""Phase 6: inventory formulas (hand-checked) and global filters."""

from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from demandsense.inventory.planning import (
    InventoryInputs,
    daily_rates,
    forecast_sigma,
    inventory_from_data,
    plan_inventory,
)

WEEKS = pd.date_range("2024-01-01", periods=8, freq="7D")
FLAT = pd.Series([70.0] * 8, index=WEEKS)  # 10 units per day


def plan(stock, **kw):
    sigma = kw.pop("sigma", 14.0)
    pattern = kw.pop("pattern", None)
    return plan_inventory(FLAT, sigma, "W", InventoryInputs(current_stock=stock, **kw), pattern)


def test_core_formulas_match_hand_calculation():
    p = plan(200, lead_time_days=14, service_level=0.95, review_period_days=7)
    z = stats.norm.ppf(0.95)
    sigma_l = 14 * math.sqrt(14 / 7)
    assert p.lead_time_demand == pytest.approx(140)
    assert p.safety_stock == pytest.approx(z * sigma_l)
    assert p.reorder_point == pytest.approx(140 + z * sigma_l)
    assert p.order_up_to == pytest.approx(210 + z * 14 * math.sqrt(3))
    assert p.days_of_cover == pytest.approx(20)
    assert p.stockout_risk == pytest.approx(1 - stats.norm.cdf((200 - 140) / sigma_l))
    assert p.suggested_order == 0 and p.status == "Healthy"
    assert p.projected_stockout_day == 21  # 200 units at 10/day: below zero on day 21


def test_reorder_and_rounding_to_moq_and_pack():
    p = plan(150, lead_time_days=14, moq=50, pack_size=12)
    assert p.status == "Reorder now"
    raw = p.order_up_to - 150
    assert p.suggested_order == math.ceil(raw / 12) * 12 and p.suggested_order % 12 == 0
    big_moq = plan(150, lead_time_days=14, moq=500, pack_size=1)
    assert big_moq.suggested_order == 500


def test_on_order_counts_towards_position():
    assert plan(150, lead_time_days=14, on_order=100).suggested_order == 0


def test_status_stockout_and_overstock():
    assert plan(100, lead_time_days=14).status == "Stockout likely before replenishment"  # 100 < LTD 140
    assert plan(5000, lead_time_days=14, overstock_days=90).status == "Overstock"  # 500 days of cover


def test_higher_service_level_means_more_safety_stock():
    lo = plan(500, lead_time_days=14, service_level=0.90).safety_stock
    hi = plan(500, lead_time_days=14, service_level=0.99).safety_stock
    assert hi > lo


def test_zero_error_gives_zero_safety_stock_and_binary_risk():
    p = plan(100, lead_time_days=14, sigma=0.0)
    assert p.safety_stock == 0 and p.stockout_risk == 1.0


def test_intermittent_demand_has_no_risk_estimate():
    p = plan(500, lead_time_days=14, pattern="Lumpy")
    assert p.stockout_risk is None and any("not estimated" in n for n in p.notes)


def test_short_forecast_is_extended_and_flagged():
    p = plan(500, lead_time_days=70, review_period_days=7)  # forecast covers 56 days
    assert p.lead_time_demand == pytest.approx(700) and any("average forecast rate" in n for n in p.notes)


def test_monthly_rates_use_real_month_lengths():
    s = pd.Series([310.0, 280.0], index=pd.to_datetime(["2023-01-01", "2023-02-01"]))
    r = daily_rates(s, "M")
    assert len(r) == 31 + 28 and r[0] == pytest.approx(10) and r[-1] == pytest.approx(10)


def test_no_demand_means_infinite_cover():
    p = plan_inventory(pd.Series([0.0] * 4, index=WEEKS[:4]), 0.0, "W", InventoryInputs(10, 7))
    assert p.days_of_cover is None and p.status.startswith("Overstock")


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(current_stock=-1, lead_time_days=7),
        dict(current_stock=1, lead_time_days=0),
        dict(current_stock=1, lead_time_days=7, service_level=1.0),
        dict(current_stock=1, lead_time_days=7, pack_size=0),
    ],
)
def test_invalid_inputs_rejected(kwargs):
    with pytest.raises(ValueError):
        InventoryInputs(**kwargs)


def test_forecast_sigma_is_rmse():
    assert forecast_sigma(np.array([10, 20]), np.array([13, 16])) == pytest.approx(math.sqrt((9 + 16) / 2))


def test_inventory_from_data_uses_latest_level_and_median_lead_time():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-01", "2024-01-05", "2024-01-03"]),
            "product_id": ["A", "A", "B"],
            "quantity": [1, 1, 1],
            "inventory_level": [50.0, 40.0, np.nan],
            "lead_time": [5.0, 7.0, 10.0],
        }
    )
    out = inventory_from_data(df)
    assert out.loc["A", "current_stock"] == 40 and np.isnan(out.loc["B", "current_stock"])
    assert out.loc["A", "lead_time_days"] == 6 and out.loc["B", "lead_time_days"] == 10
    assert "current_stock" not in inventory_from_data(df.drop(columns=["inventory_level"])).columns


# ---------------------------------------------------------------- global filters
def test_apply_filters_combines_dates_region_and_products():
    from demandsense.processing.filters import apply_filters, describe_filters

    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-01", "2024-01-15", "2024-02-01", "2024-02-10"]),
            "product_id": pd.Categorical(["A", "B", "A", "A"]),
            "quantity": [1.0, 2.0, 3.0, 4.0],
            "region": ["UK", "UK", "FR", "UK"],
        }
    )
    f = {"dates": (dt.date(2024, 1, 10), dt.date(2024, 2, 10)), "region": ("UK",), "products": ("A",)}
    out = apply_filters(df, f)
    assert out["quantity"].tolist() == [4.0]  # inclusive end date
    assert apply_filters(df, {}).shape == df.shape
    assert describe_filters(f) == "10 Jan 2024 – 10 Feb 2024 · A · UK"
