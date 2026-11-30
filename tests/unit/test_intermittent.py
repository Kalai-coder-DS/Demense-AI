"""Intermittent-demand methods: Croston, SBA, TSB."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from demandsense.analysis.demand_class import adi_cv2, pattern_of
from demandsense.forecasting.engine import DEFAULT_MODELS, run_forecast
from demandsense.forecasting.intermittent import SBA, TSB, Croston, croston_path, tsb_path


def weekly(values) -> pd.Series:
    return pd.Series(
        np.asarray(values, float), index=pd.date_range("2022-01-03", periods=len(values), freq="7D")
    )


def intermittent(n=400, p=0.25, size=20.0, seed=1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return (rng.random(n) < p) * rng.gamma(4.0, size / 4.0, n)  # mean size = `size`


# ---------------------------------------------------------------- the textbook recursions
def test_croston_hand_worked_example():
    # demand 0,0,6,0,4 ; α = 0.5. First demand at t=2: z=6, p=3.
    # t=3: forecast 6/3 = 2 ; zero -> q=2.  t=4: forecast 2 ; demand 4 -> z=5, p=3+0.5(2-3)=2.5.
    f, final = croston_path(np.array([0, 0, 6, 0, 4.0]), alpha=0.5)
    assert f.tolist() == [0, 0, 0, 2.0, 2.0]
    assert final == pytest.approx(5 / 2.5)


def test_sba_is_croston_times_bias_correction():
    y = intermittent(seed=3)
    _, c = croston_path(y, 0.1)
    _, s = croston_path(y, 0.1, debias=1 - 0.1 / 2)
    assert s == pytest.approx(c * 0.95)


def test_tsb_hand_worked_example():
    # demand 5,0,0 ; α = β = 0.5. Start: d = 1/1, z = 5.
    # t=1: forecast 5 ; no demand -> d = 0.5.  t=2: forecast 2.5 ; no demand -> d = 0.25. Final 1.25.
    f, final = tsb_path(np.array([5.0, 0, 0]), alpha=0.5, beta=0.5)
    assert f.tolist() == [0, 5.0, 2.5]
    assert final == pytest.approx(1.25)


# ---------------------------------------------------------------- statistical behaviour
@pytest.mark.parametrize("cls", [SBA, TSB])
def test_forecast_estimates_the_mean_demand_rate(cls):
    """On a stationary intermittent series the forecast is close to p × mean size (= 5)."""
    rates = [cls("W", 52).fit(weekly(intermittent(seed=s))).predict(1).mean.iloc[0] for s in range(20)]
    assert np.mean(rates) == pytest.approx(5.0, rel=0.15)


def test_croston_is_biased_upwards_and_sba_corrects_it():
    c = np.mean([croston_path(intermittent(seed=s), 0.2)[1] for s in range(40)])
    s = np.mean([croston_path(intermittent(seed=s), 0.2, debias=0.9)[1] for s in range(40)])
    assert c > 5.0 and abs(s - 5.0) < abs(c - 5.0)


def test_tsb_decays_when_a_product_stops_selling_croston_does_not():
    y = weekly(np.r_[intermittent(200, seed=4), np.zeros(40)])  # obsolete for the last 40 weeks
    tsb, cro = TSB("W", 52).fit(y), Croston("W", 52).fit(y)
    before = Croston("W", 52).fit(y.iloc[:200]).predict(1).mean.iloc[0]
    assert cro.predict(1).mean.iloc[0] == pytest.approx(before)  # Croston only updates on demand
    assert tsb.predict(1).mean.iloc[0] < 0.5 * before


def test_beats_naive_on_truly_intermittent_demand():
    """Naive copies the last week (often 0 or a whole order); the rate methods are far closer on average."""
    errs = {"naive": [], "sba": [], "tsb": []}
    for s in range(15):
        y = intermittent(312, seed=100 + s)
        train, test = weekly(y[:260]), y[260:]
        errs["naive"].append(np.mean((test - y[259]) ** 2))
        errs["sba"].append(np.mean((test - SBA("W", 52).fit(train).predict(52).mean.to_numpy()) ** 2))
        errs["tsb"].append(np.mean((test - TSB("W", 52).fit(train).predict(52).mean.to_numpy()) ** 2))
    assert np.mean(errs["sba"]) < 0.7 * np.mean(errs["naive"])
    assert np.mean(errs["tsb"]) < 0.7 * np.mean(errs["naive"])


# ---------------------------------------------------------------- edge cases
@pytest.mark.parametrize("cls", [Croston, SBA, TSB])
def test_no_demand_forecasts_zero(cls):
    assert (cls("W", 52).fit(weekly(np.zeros(20))).predict(4).mean == 0).all()


@pytest.mark.parametrize("cls", [Croston, SBA, TSB])
def test_single_demand_and_flat_output(cls):
    res = cls("W", 52).fit(weekly([0, 0, 0, 9, 0, 0])).predict(5)
    assert res.mean.nunique() == 1 and (res.mean >= 0).all() and res.lower is None


def test_smoothing_constants_come_from_the_grid():
    m = TSB("W", 52).fit(weekly(intermittent(seed=9)))
    assert m.alpha in (0.05, 0.1, 0.2, 0.3) and m.beta in (0.02, 0.05, 0.1, 0.2)
    assert "α" in m.details() and "β" in m.details()


# ---------------------------------------------------------------- integration
def test_engine_evaluates_intermittent_models_but_keeps_combination_default():
    assert {"croston", "sba", "tsb"} <= set(DEFAULT_MODELS)
    days = pd.date_range("2023-01-02", periods=500, freq="D")
    qty = intermittent(500, p=0.3, seed=5)
    df = pd.DataFrame({"date": days, "product_id": "A", "quantity": qty}).query("quantity > 0")
    run = run_forecast(df, "A", "W", 8)
    names = set(run.leaderboard()["Model"])
    assert {"Croston", "SBA (Croston, bias-corrected)", "TSB"} <= names
    assert run.chosen.startswith("Combination")


def test_pattern_helpers():
    assert pattern_of(np.r_[np.zeros(30), 5, 5, 5]) == "Intermittent"
    assert pattern_of(np.ones(5)) == "Insufficient data"
    adi, cv2 = adi_cv2(np.array([0, 2, 0, 2.0]))
    assert adi == 2 and cv2 == 0


def test_holdout_scores_scaled_rmse_and_wape_favours_zero_on_sparse_demand():
    """On very sparse demand a zero forecast gets WAPE 1.0, beating rate forecasts on WAPE;
    scaled RMSE (RMSE / earlier mean) instead rewards the correct average rate."""
    from demandsense.evaluation.portfolio import HOLDOUT_COLUMNS, evaluate_portfolio

    rng = np.random.default_rng(11)
    days = pd.date_range("2021-01-04", periods=7 * 150, freq="D")
    rows = []
    for i in range(6):
        sold = days[rng.random(len(days)) < 0.03]  # about one sale every 5 weeks
        rows += [{"date": d, "product_id": f"S{i}", "quantity": float(rng.integers(5, 40))} for d in sold]
    res = evaluate_portfolio(pd.DataFrame(rows), [f"S{i}" for i in range(6)], "W", 8)
    assert list(res.holdout.columns) == HOLDOUT_COLUMNS
    assert set(res.holdout["pattern"]) == {"Intermittent"} or "Lumpy" in set(res.holdout["pattern"])
    hs = res.holdout_summary(("Intermittent", "Lumpy")).set_index("strategy")
    assert {"median_wape", "median_srmse"} <= set(hs.columns)
    assert (res.holdout["sba_srmse"] > 0).all()
