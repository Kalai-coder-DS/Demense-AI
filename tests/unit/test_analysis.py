"""Phase 3 analysis tests on small series with hand-checkable answers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from demandsense.analysis import eda
from demandsense.analysis.demand_class import (
    attention_list,
    classify,
    product_patterns,
    product_series,
    trend_label,
)


def frame(rows):
    df = pd.DataFrame(rows, columns=["date", "product_id", "quantity"])
    df["date"] = pd.to_datetime(df["date"])
    return df


# ---------------- totals & calendar ----------------
def test_total_demand_fills_gaps_with_zero():
    df = frame([("2024-01-01", "A", 5), ("2024-01-03", "A", 7), ("2024-01-03", "B", 1)])
    s = eda.total_demand(df, "D")
    assert s.tolist() == [5, 0, 8]
    assert list(s.index) == list(pd.date_range("2024-01-01", "2024-01-03"))


def test_weekly_and_monthly_totals_preserve_units():
    df = frame([("2024-01-01", "A", 5), ("2024-01-09", "A", 7), ("2024-02-20", "A", 3)])
    assert eda.total_demand(df, "W").sum() == 15
    assert eda.total_demand(df, "M").tolist() == [12, 3]


def test_moving_average_is_trailing():
    s = pd.Series([1.0, 2, 3, 4], index=pd.date_range("2024-01-01", periods=4))
    ma = eda.moving_average(s, 2)
    assert np.isnan(ma.iloc[0]) and ma.iloc[1] == 1.5 and ma.iloc[3] == 3.5  # no future values used


def test_incomplete_last_week_is_dropped():
    s = pd.Series([10.0, 10.0], index=pd.to_datetime(["2024-01-01", "2024-01-08"]))
    _, dropped = eda.drop_incomplete_last(s, pd.Timestamp("2024-01-10"), "W")  # Wed: week not finished
    assert dropped
    _, dropped = eda.drop_incomplete_last(s, pd.Timestamp("2024-01-14"), "W")  # Sun: week complete
    assert not dropped


# ---------------- KPIs ----------------
def test_kpis_growth_compares_last_28_days_with_previous_28():
    days = pd.date_range("2024-01-01", periods=56)
    df = frame([(d, "A", 1 if i < 28 else 2) for i, d in enumerate(days)])
    k = eda.compute_kpis(df)
    assert k.total_units == 84 and k.n_days == 56 and k.avg_daily_units == 1.5
    assert k.growth == pytest.approx(1.0)  # 56 vs 28 units
    assert k.total_revenue is None and k.n_locations is None


def test_kpis_growth_is_none_with_short_history():
    df = frame([("2024-01-01", "A", 1), ("2024-01-10", "A", 1)])
    assert eda.compute_kpis(df).growth is None


def test_kpis_revenue_and_locations_when_mapped():
    df = frame([("2024-01-01", "A", 2), ("2024-01-02", "B", 3)])
    df["sales_amount"] = [10.0, 30.0]
    df["region"] = ["UK", "FR"]
    k = eda.compute_kpis(df)
    assert k.total_revenue == 40 and k.n_locations == 2 and k.location_label == "Regions"


# ---------------- breakdown & distribution ----------------
def test_breakdown_shares_sum_to_one_and_sort_by_units():
    df = frame([("2024-01-01", "A", 1), ("2024-01-01", "B", 3), ("2024-01-02", "B", 1)])
    b = eda.breakdown(df, "product_id")
    assert b["group"].tolist() == ["B", "A"] and b["share"].sum() == pytest.approx(1)
    assert "B with 80.0%" in eda.describe_breakdown(b, "product")


def test_distribution_summary():
    d = eda.distribution_summary(pd.Series([0.0, 2, 4, 6]))
    assert (d.mean, d.median, d.zero_share) == (3.0, 3.0, 0.25)


def test_robust_outliers_flag_spike_only():
    s = pd.Series([10.0, 11, 9, 10, 100, 10, 11, 9, 10], index=pd.date_range("2024-01-01", periods=9))
    out = eda.robust_outliers(s, window=5)
    assert len(out) == 1 and out.loc[0, "value"] == 100 and out.loc[0, "robust_z"] > 3.5


# ---------------- seasonality ----------------
def test_weekday_profile_index_and_closed_days():
    days = pd.date_range("2024-01-01", periods=28)  # 4 full weeks starting Monday
    vals = [0.0 if d.day_of_week == 5 else (20.0 if d.day_of_week == 3 else 10.0) for d in days]
    p = eda.weekday_profile(pd.Series(vals, index=days))
    assert p.mean_units[3] == 20 and p.mean_units[5] == 0
    text = eda.describe_profile(p, "weekday")
    assert text.startswith("Thu is the strongest") and "No sales are recorded on Sat" in text


def test_month_profile_warns_with_single_year():
    idx = pd.date_range("2024-01-01", periods=12, freq="MS")
    p = eda.month_profile(pd.Series(np.arange(1.0, 13), index=idx))
    assert "Only one year" in eda.describe_profile(p, "month")


def test_year_over_year_pivot():
    idx = pd.date_range("2023-11-01", periods=4, freq="MS")
    yoy = eda.year_over_year(pd.Series([1.0, 2, 3, 4], index=idx))
    assert list(yoy.columns) == [2023, 2024] and yoy.loc[11, 2023] == 1 and yoy.loc[2, 2024] == 4


def test_promotion_uplift():
    df = frame([("2024-01-01", "A", 10), ("2024-01-02", "A", 20), ("2024-01-03", "A", 30)])
    df["promotion"] = [0.0, 1.0, 1.0]
    up = eda.promotion_uplift(df)
    assert up.loc["Promotion", "mean"] == 25 and up.loc["No promotion", "mean"] == 10
    assert eda.promotion_uplift(df.drop(columns="promotion")) is None


# ---------------- demand patterns ----------------
@pytest.mark.parametrize(
    "adi, cv2, expected",
    [(1.0, 0.1, "Smooth"), (1.0, 0.9, "Erratic"), (2.0, 0.1, "Intermittent"), (2.0, 0.9, "Lumpy"),
     (np.nan, 0.1, "Insufficient data")],
)  # fmt: skip
def test_syntetos_boylan_classes(adi, cv2, expected):
    assert classify(adi, cv2) == expected


def test_product_series_starts_at_launch_and_keeps_trailing_zeros():
    df = frame([("2024-01-01", "OLD", 5), ("2024-01-15", "NEW", 3), ("2024-01-29", "NEW", 1)])
    wide = product_series(df, "W")
    assert np.isnan(wide.loc["2024-01-08", "NEW"])  # before launch -> not a zero
    assert wide.loc["2024-01-29", "OLD"] == 0  # after its last sale -> real zero


def test_trend_detection():
    x = np.arange(20, dtype=float)
    assert trend_label(100 - 4 * x)[0] == "Decreasing"
    assert trend_label(50 + 3 * x)[0] == "Increasing"
    assert trend_label(np.full(20, 10.0) + np.tile([1, -1], 10))[0] == "Stable"
    assert trend_label(np.arange(5.0))[0] == "Insufficient data"


def test_product_patterns_and_attention():
    weeks = pd.date_range("2024-01-01", periods=20, freq="7D")
    rows = [(d, "STEADY", 10 + (i % 2)) for i, d in enumerate(weeks)]
    rows += [(d, "FALLING", 100 - 4 * i) for i, d in enumerate(weeks)]
    rows += [(d, "LUMPY", [1, 60][i % 2]) for i, d in enumerate(weeks) if i % 3 == 0]
    pat = product_patterns(frame(rows), "W").set_index("product_id")
    assert pat.loc["STEADY", "pattern"] == "Smooth" and pat.loc["STEADY", "trend"] == "Stable"
    assert pat.loc["FALLING", "trend"] == "Decreasing"
    assert pat.loc["LUMPY", "pattern"] == "Lumpy" and pat.loc["LUMPY", "adi"] == pytest.approx(20 / 7)
    att = attention_list(pat.reset_index()).set_index("product_id")["reason"]
    assert att["FALLING"] == "Declining demand" and "Highly variable" in att["LUMPY"]
    assert "STEADY" not in att.index
