"""Phase 5: strategy switching, refitting, portfolio evaluation, safe CSV export."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from demandsense.evaluation.portfolio import evaluate_portfolio, honest_holdout
from demandsense.forecasting.baselines import Combination, Naive
from demandsense.forecasting.engine import choose, refit_forecast, run_forecast
from demandsense.reporting.csv_export import safe_frame, to_csv_bytes


def _tx(products=("A", "B", "C"), weeks=104, short=()):
    rng = np.random.default_rng(11)
    rows = []
    start = pd.Timestamp("2022-01-03")
    for p in products:
        n = 6 if p in short else weeks
        offset = weeks - n
        for i in range(n):
            day = start + pd.Timedelta(days=7 * (offset + i) + 2)
            rows.append((day, p, float(rng.poisson(30 + 10 * np.sin(i / 8)))))
    rows.append((start + pd.Timedelta(days=7 * weeks - 1), products[0], 1.0))  # dataset ends on a Sunday
    df = pd.DataFrame(rows, columns=["date", "product_id", "quantity"])
    df["product_id"] = df["product_id"].astype("category")
    return df


@pytest.fixture(scope="module")
def run():
    return run_forecast(_tx(), "A", "W", 12)


def test_choose_switches_strategy_without_rerunning(run):
    combo, reason, note = choose(run.results, "combination")
    best, reason_b, _ = choose(run.results, "best")
    assert combo.model == Combination.name and "Default strategy" in reason and note is None
    assert best.metrics.wape <= min(r.metrics.wape for r in run.results if r.metrics) * 1.02 + 1e-12
    with pytest.raises(ValueError):
        choose(run.results, "magic")


def test_refit_forecast_uses_full_history(run):
    fc = refit_forecast(run.series, Naive.name, 4)
    assert fc.mean.tolist() == [run.series.y.iloc[-1]] * 4
    assert fc.mean.index[0] > run.series.y.index[-1]


def test_run_forecast_result_equals_refit_of_chosen(run):
    again = refit_forecast(run.series, run.chosen, run.horizon)
    pd.testing.assert_series_equal(run.forecast.mean, again.mean)


def test_honest_holdout_uses_last_fold_only(run):
    h = honest_holdout(run)
    assert h["product_id"] == "A" and h["picked"] in {r.model for r in run.results}
    naive = next(r for r in run.results if r.model == Naive.name)
    last = naive.folds[-1]
    expected = np.abs(last.actual - last.forecast).sum() / last.actual.abs().sum()
    assert h["naive_wape"] == pytest.approx(expected)


def test_portfolio_evaluation_and_skips():
    calls = []
    res = evaluate_portfolio(
        _tx(short=("C",)), ["A", "B", "C"], "W", 12, progress=lambda i, n, p: calls.append((i, n, p))
    )
    assert calls == [(1, 3, "A"), (2, 3, "B"), (3, 3, "C")]
    assert set(res.per_model["product_id"]) == {"A", "B"}
    assert [p for p, _ in res.skipped] == ["C"]
    summary = res.summary()
    assert summary["median_wape"].is_monotonic_increasing and summary["lowest_wape"].sum() == 2
    hs = res.holdout_summary()
    assert hs["strategy"].tolist()[0] == "Naive" and len(hs) == 5  # + SBA and TSB (fixed)
    assert set(res.holdout["pattern"]) <= {"Smooth", "Erratic", "Intermittent", "Lumpy", "Insufficient data"}
    assert res.holdout_summary(("Intermittent", "Lumpy")).empty or len(hs) == 5


def test_csv_export_neutralises_formulas_but_keeps_numbers():
    df = pd.DataFrame(
        {"product": ['=HYPERLINK("x")', "+1", "-cmd", "@SUM(A1)", "SAFE"], "units": [-5, 1, 2, 3, 4]}
    )
    out = safe_frame(df)
    assert out["product"].tolist() == ['\'=HYPERLINK("x")', "'+1", "'-cmd", "'@SUM(A1)", "SAFE"]
    assert out["units"].tolist() == [-5, 1, 2, 3, 4]  # numeric negatives untouched
    assert to_csv_bytes(df).startswith(b"\xef\xbb\xbf")  # BOM for Excel
