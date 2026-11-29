"""Phase 4: metrics, series preparation, models, backtest, leakage and selection."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from demandsense.evaluation import metrics as M
from demandsense.exceptions import InsufficientDataError, ModelNotFittedError
from demandsense.forecasting.backtest import BacktestResult, backtest, fold_cutoffs, plan_folds
from demandsense.forecasting.baselines import MovingAverage, Naive, SeasonalNaive
from demandsense.forecasting.engine import MODEL_CLASSES, make_factory, run_forecast, select_model
from demandsense.forecasting.ets import ETS
from demandsense.forecasting.regression import RandomForest, RidgeRegression
from demandsense.forecasting.timeseries import future_index, prepare_series

WEEKS = pd.date_range("2022-01-03", periods=104, freq="7D")


def weekly(values) -> pd.Series:
    return pd.Series(np.asarray(values, dtype=float), index=WEEKS[: len(values)])


# ---------------------------------------------------------------- metrics
def test_metrics_known_values():
    a, f = [10, 20, 30, 0], [12, 18, 33, 1]
    m = M.evaluate(a, f, scale=4.0)
    assert m.mae == pytest.approx(2.0)  # (2+2+3+1)/4
    assert m.rmse == pytest.approx(math.sqrt((4 + 4 + 9 + 1) / 4))
    assert m.wape == pytest.approx(8 / 60)
    assert m.mape == pytest.approx((0.2 + 0.1 + 0.1) / 3) and m.mape_excluded == 1  # zero actual excluded
    assert m.mase == pytest.approx(0.5)
    assert m.bias == pytest.approx(4 / 60)


def test_metrics_all_zero_actuals():
    m = M.evaluate([0, 0], [1, 2])
    assert m.wape is None and m.mape is None and m.mape_excluded == 2 and m.mae == 1.5


def test_metrics_reject_bad_input():
    with pytest.raises(ValueError):
        M.mae([1, 2], [1])
    with pytest.raises(ValueError):
        M.mae([1, np.nan], [1, 2])


def test_naive_scale():
    assert M.naive_scale([1, 3, 6]) == pytest.approx(2.5)
    assert M.naive_scale([5, 5, 5]) is None  # zero scale -> MASE undefined


# ---------------------------------------------------------------- series preparation
def _tx(rows):
    df = pd.DataFrame(rows, columns=["date", "product_id", "quantity"])
    df["date"] = pd.to_datetime(df["date"])
    return df


def test_prepare_series_starts_at_launch_and_fills_zeros():
    new_weeks = ["2024-01-15", "2024-01-29", "2024-02-12", "2024-02-26", "2024-03-11", "2024-03-25"]
    rows = [("2024-01-01", "OLD", 1)] + [(d, "NEW", 5) for d in new_weeks]
    rows.append(("2024-03-31", "OLD", 1))  # dataset ends on a Sunday -> last week complete
    s = prepare_series(_tx(rows), "NEW", "W").y
    assert s.index[0] == pd.Timestamp("2024-01-15")  # not the dataset start
    assert s.loc["2024-01-22"] == 0  # gap filled with zero
    assert s.index[-1] == pd.Timestamp("2024-03-25") and s.sum() == 30


def test_prepare_series_drops_incomplete_last_period_and_checks_length():
    days = pd.date_range("2024-01-01", "2024-03-06")  # ends on a Wednesday
    df = _tx([(d, "A", 1) for d in days])
    prep = prepare_series(df, "A", "W")
    assert prep.y.index[-1] == pd.Timestamp("2024-02-26") and any("Incomplete" in n for n in prep.notes)
    with pytest.raises(InsufficientDataError):
        prepare_series(df, "A", "M")  # only 2 complete months
    with pytest.raises(InsufficientDataError):
        prepare_series(df, "MISSING", "W")


def test_future_index():
    expected = [pd.Timestamp("2024-02-05"), pd.Timestamp("2024-02-12")]
    assert list(future_index(pd.Timestamp("2024-01-29"), 2, "W")) == expected
    assert future_index(pd.Timestamp("2024-11-01"), 3, "M")[-1] == pd.Timestamp("2025-02-01")  # Dec, Jan, Feb


# ---------------------------------------------------------------- baselines
def test_naive_and_seasonal_naive_exact():
    y = weekly(np.arange(60))
    assert Naive("W", 52).fit(y).predict(3).mean.tolist() == [59, 59, 59]
    assert SeasonalNaive("W", 52).fit(y).predict(3).mean.tolist() == [8, 9, 10]  # values one season back


def test_moving_average_picks_window_on_training_only():
    y = weekly([10.0] * 30 + [50.0] * 10)  # level shift: short windows react faster
    ma = MovingAverage("W", 52).fit(y)
    assert ma.window == 2 and ma.predict(1).mean.iloc[0] == 50


def test_predict_before_fit_raises():
    for cls in MODEL_CLASSES.values():
        with pytest.raises(ModelNotFittedError):
            cls(freq="W", season=52).predict(3)


def test_insufficient_history_raises():
    with pytest.raises(InsufficientDataError):
        SeasonalNaive("W", 52).fit(weekly(np.ones(30)))


def test_forecasts_are_never_negative():
    y = weekly(np.linspace(100, 2, 40))  # steep decline
    for key in ("naive", "ets", "ridge"):
        res = make_factory(key, "W", 52)().fit(y).predict(26)
        assert (res.mean >= 0).all()
        if res.lower is not None:
            assert (res.lower >= 0).all()


# ---------------------------------------------------------------- ETS
def test_ets_flat_series_forecasts_the_level_with_sensible_interval():
    rng = np.random.default_rng(0)
    y = weekly(50 + rng.normal(0, 2, 104))
    m = ETS("W", 52).fit(y)
    r = m.predict(4)
    assert m.form() == "ETS(A,N,N)"
    assert r.mean.iloc[0] == pytest.approx(y.mean(), abs=1.5)
    width = r.upper.iloc[0] - r.lower.iloc[0]
    assert 2 * 1.28 * 2 * 0.7 < width < 2 * 1.28 * 2 * 1.3  # ≈ 80% normal interval for σ = 2
    assert r.interval_level == 0.8 and (r.upper >= r.mean).all() and (r.lower <= r.mean).all()


def test_ets_trend_and_daily_seasonality():
    rng = np.random.default_rng(1)
    trend = ETS("W", 52).fit(weekly(10 + 2 * np.arange(104) + rng.normal(0, 1, 104)))
    assert trend.form() == "ETS(A,Ad,N)" and trend.predict(2).mean.diff().iloc[1] > 1
    days = pd.date_range("2024-01-01", periods=140, freq="D")
    pattern = np.tile([10, 10, 10, 30, 10, 0, 5.0], 20)
    seas = ETS("D", 7).fit(pd.Series(pattern + rng.normal(0, 1, 140), index=days))
    assert seas.form().endswith(",A)")
    fc = seas.predict(7).mean.to_numpy()
    assert np.argmax(fc) == 3 and fc[5] < 2  # Thursday peak, Saturday ≈ 0


def test_ets_is_reproducible():
    rng = np.random.default_rng(2)
    y = weekly(20 + rng.normal(0, 3, 80))
    a, b = ETS("W", 52).fit(y).predict(6), ETS("W", 52).fit(y).predict(6)
    pd.testing.assert_series_equal(a.upper, b.upper)


def test_ets_matches_statsmodels_simple_smoothing():
    sm = pytest.importorskip("statsmodels.tsa.holtwinters")
    rng = np.random.default_rng(3)
    y = weekly(100 + np.cumsum(rng.normal(0, 3, 104)))  # random walk: SES territory
    ours = ETS("W", 52).fit(y)
    if ours.form() != "ETS(A,N,N)":
        pytest.skip("AICc chose a different form; comparison only meaningful for simple smoothing")
    ref = sm.SimpleExpSmoothing(y.to_numpy(), initialization_method="estimated").fit()
    assert ours.predict(1).mean.iloc[0] == pytest.approx(ref.forecast(1)[0], rel=0.02)


# ---------------------------------------------------------------- regression
def test_ridge_learns_yearly_seasonality():
    rng = np.random.default_rng(4)
    season = 20 * np.sin(2 * np.pi * WEEKS.day_of_year / 365.25)
    y = pd.Series(100 + season + rng.normal(0, 2, 104), index=WEEKS)
    fc = RidgeRegression("W", 52).fit(y).predict(4).mean
    truth = 100 + 20 * np.sin(2 * np.pi * fc.index.day_of_year / 365.25)
    assert np.mean(np.abs(fc.to_numpy() - truth)) < 4


@pytest.mark.parametrize("n", [72, 75, 80])
def test_seasonal_lag_dropped_once_when_rows_are_scarce(n):
    """Regression: with just enough history for lag 52 but too few rows, fitting recursed forever."""
    y = weekly(np.random.default_rng(9).poisson(30, n))
    for cls in (RidgeRegression, RandomForest):
        m = cls("W", 52).fit(y)
        assert len(m.predict(4).mean) == 4


def test_random_forest_is_reproducible():
    rng = np.random.default_rng(5)
    y = weekly(30 + rng.normal(0, 5, 60))
    a = RandomForest("W", 52).fit(y).predict(5).mean
    b = RandomForest("W", 52).fit(y).predict(5).mean
    pd.testing.assert_series_equal(a, b)


# ---------------------------------------------------------------- backtest and leakage
def test_fold_cutoffs_and_planning():
    assert fold_cutoffs(100, 10, 3) == [70, 80, 90]
    assert plan_folds(40, 12, 3, min_train=12) == 2  # 40 - 3*12 = 4 < 12, 40 - 2*12 = 16 ≥ 12
    with pytest.raises(InsufficientDataError):
        plan_folds(15, 12, 3, min_train=12)


def test_backtest_train_always_ends_before_test():
    rng = np.random.default_rng(6)
    y = weekly(rng.poisson(20, 104))
    res = backtest(y, make_factory("naive", "W", 52), 12, 3)
    assert len(res.folds) == 3
    for f in res.folds:
        assert f.train_end < f.test_start and len(f.actual) == 12
    assert res.predictions()["period"].is_unique


@pytest.mark.parametrize("key", list(MODEL_CLASSES))
def test_no_future_leakage(key):
    """Poison every value after the first cutoff. The first fold's forecasts must not change,
    because its model may only see data before the cutoff."""
    rng = np.random.default_rng(7)
    base = 50 + 10 * np.sin(np.arange(104) / 4) + rng.normal(0, 2, 104)
    y = weekly(base)
    cut = fold_cutoffs(104, 12, 3)[0]
    poisoned = y.copy()
    poisoned.iloc[cut:] = 1e9
    f = make_factory(key, "W", 52)
    clean_fold = backtest(y, f, 12, 3).folds
    dirty_fold = backtest(poisoned, f, 12, 3).folds
    if not clean_fold or clean_fold[0].number != 1:
        pytest.skip(f"{key} needs more history than fold 1 provides")
    pd.testing.assert_series_equal(clean_fold[0].forecast, dirty_fold[0].forecast)


# ---------------------------------------------------------------- selection
def _result(name, complexity, wape):
    return BacktestResult(name, complexity, [], M.Metrics(1, 1, wape, None, 0, None, None, 1))


def test_selection_prefers_simpler_model_on_near_tie():
    chosen, reason = select_model([_result("Naive", 0, 0.300), _result("Ridge", 3, 0.295)], tolerance=0.02)
    assert chosen.model == "Naive" and "simpler" in reason


def test_selection_takes_clearly_better_complex_model():
    chosen, _ = select_model([_result("Naive", 0, 0.40), _result("Ridge", 3, 0.25)], tolerance=0.02)
    assert chosen.model == "Ridge"


def test_selection_flags_models_that_do_not_beat_naive():
    chosen, reason = select_model([_result("Naive", 0, 0.30), _result("ETS", 2, 0.30)], tolerance=0.0)
    assert chosen.model == "Naive"
    _, reason = select_model([_result("Naive", 1, 0.30), _result("Simple", 0, 0.31)], tolerance=0.05)
    assert "does not beat the naive baseline" in reason


# ---------------------------------------------------------------- engine end to end
def _seasonal_transactions(weeks=104, product="P"):
    rng = np.random.default_rng(8)
    dates = pd.date_range("2022-01-03", periods=weeks, freq="7D")
    qty = 100 + 40 * np.sin(2 * np.pi * np.arange(weeks) / 52) + rng.normal(0, 3, weeks)
    return _tx([(d + pd.Timedelta(days=6), product, q) for d, q in zip(dates, qty, strict=True)])


def test_default_strategy_uses_the_combination():
    run = run_forecast(_seasonal_transactions(), "P", "W", horizon=12)
    assert run.chosen == "Combination (naive + MA + ETS)" and "Default strategy" in run.reason
    with pytest.raises(ValueError):
        run_forecast(_seasonal_transactions(), "P", "W", horizon=12, strategy="magic")


def test_combination_is_the_average_of_its_members():
    from demandsense.forecasting.baselines import Combination

    y = weekly(np.random.default_rng(10).poisson(40, 60))
    combo = Combination("W", 52).fit(y).predict(5).mean
    members = [cls("W", 52).fit(y).predict(5).mean for cls in (Naive, MovingAverage, ETS)]
    pd.testing.assert_series_equal(combo, sum(members) / 3, check_names=False)


def test_best_strategy_picks_a_seasonal_model_for_seasonal_data_and_refits_on_full_history():
    run = run_forecast(_seasonal_transactions(), "P", "W", horizon=12, strategy="best")
    assert run.chosen in ("Seasonal naive", "Linear regression (ridge)")
    assert len(run.forecast.mean) == 12
    assert run.forecast.mean.index[0] == run.series.y.index[-1] + pd.Timedelta(days=7)
    board = run.leaderboard()
    assert board["Chosen"].sum() == 1 and board["WAPE"].is_monotonic_increasing


def test_engine_rejects_too_long_horizon_and_short_history():
    with pytest.raises(ValueError):
        run_forecast(_seasonal_transactions(), "P", "W", horizon=30)
    with pytest.raises(InsufficientDataError):
        run_forecast(_seasonal_transactions(weeks=10), "P", "W", horizon=12)


def test_engine_warns_when_history_limits_folds():
    run = run_forecast(_seasonal_transactions(weeks=40), "P", "W", horizon=12, strategy="best")
    assert run.folds < 3 and any("fold" in w for w in run.warnings)
    assert any("Seasonal naive" in w for w in run.warnings)  # needs 53 weeks, skipped and reported


def test_selection_falls_back_to_mae_when_wape_is_undefined():
    """Regression (found by the randomised test): all-zero backtest windows left WAPE undefined."""
    a = BacktestResult("Naive", 0, [], M.Metrics(2.0, 2.0, None, None, 3, None, None, 3))
    b = BacktestResult("ETS", 2, [], M.Metrics(0.5, 0.5, None, None, 3, None, None, 3))
    chosen, reason = select_model([a, b], tolerance=0.02)
    assert chosen.model == "ETS" and "ranked by MAE" in reason
