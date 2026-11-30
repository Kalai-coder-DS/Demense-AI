"""Forecasting engine: backtest candidates, choose a model, refit, forecast.

Every candidate is evaluated with the same rolling-origin backtest (leaderboard).

Strategies
  "combination" (default)  use the naive + MA + ETS average. Chosen from evidence:
                           per-product "best model" selection overfits short backtests.
  "best"                   pick the lowest pooled WAPE; if a simpler model is within
                           the tolerance (2% relative), prefer the simpler one.

The chosen model is re-fitted on the FULL history and forecasts the horizon.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from demandsense.config import FORECAST
from demandsense.exceptions import InsufficientDataError
from demandsense.forecasting.backtest import BacktestResult, backtest, plan_folds
from demandsense.forecasting.base import Forecaster, ForecastResult
from demandsense.forecasting.baselines import Combination, MovingAverage, Naive, SeasonalNaive
from demandsense.forecasting.ets import ETS
from demandsense.forecasting.intermittent import SBA, TSB, Croston
from demandsense.forecasting.regression import RandomForest, RidgeRegression
from demandsense.forecasting.timeseries import MAX_HORIZON, PreparedSeries, prepare_series

MODEL_CLASSES: dict[str, type[Forecaster]] = {
    "naive": Naive,
    "seasonal_naive": SeasonalNaive,
    "moving_average": MovingAverage,
    "ets": ETS,
    "croston": Croston,
    "sba": SBA,
    "tsb": TSB,
    "ridge": RidgeRegression,
    "random_forest": RandomForest,
    "combination": Combination,
}
# Intermittent-demand methods (Croston, SBA, TSB) are always evaluated and shown in the
# leaderboard; they did not beat the combination on the sample (docs/model_evaluation.md),
# so they are not the default. Random forest is opt-in (slow).
DEFAULT_MODELS = (
    "naive",
    "seasonal_naive",
    "moving_average",
    "ets",
    "croston",
    "sba",
    "tsb",
    "ridge",
    "combination",
)
STRATEGIES = ("combination", "best")
COMBINATION_REASON = (
    "Default strategy: an equal-weight average of naive, moving average and ETS. On the 50-product "
    "Online Retail II sample, scored on data never used for any choice, this combination had the lowest "
    "median WAPE in all four tested settings and beat the naive baseline on 56–82% of products, while "
    "picking a separate best model per product beat naive on only 46–72%. See docs/model_evaluation.md."
)


@dataclass
class ForecastRun:
    series: PreparedSeries
    horizon: int
    folds: int
    results: list[BacktestResult]
    chosen: str
    reason: str
    forecast: ForecastResult
    warnings: list[str] = field(default_factory=list)

    def leaderboard(self) -> pd.DataFrame:
        rows = []
        for r in self.results:
            m = r.metrics
            rows.append(
                {
                    "Model": r.model,
                    "WAPE": m.wape if m else None,
                    "MAE": m.mae if m else None,
                    "RMSE": m.rmse if m else None,
                    "MAPE": m.mape if m else None,
                    "MASE": m.mase if m else None,
                    "Bias": m.bias if m else None,
                    "Folds": len(r.folds),
                    "Chosen": r.model == self.chosen,
                    "Note": r.error or "",
                }
            )
        return pd.DataFrame(rows).sort_values("WAPE", na_position="last").reset_index(drop=True)


def make_factory(key: str, freq: str, season: int):
    cls = MODEL_CLASSES[key]
    return lambda: cls(freq=freq, season=season)


def select_model(results: list[BacktestResult], tolerance: float) -> tuple[BacktestResult, str]:
    """Rank by WAPE; if WAPE is undefined for every model (all backtest actuals were zero), rank by MAE."""
    evaluated = [r for r in results if r.metrics is not None]
    if not evaluated:
        raise InsufficientDataError("No model could be evaluated on this history.")
    if any(r.metrics.wape is not None for r in evaluated):
        name, score = "WAPE", lambda r: r.metrics.wape
        scored = [r for r in evaluated if r.metrics.wape is not None]
        fmt = "{:.1%}"
        prefix = ""
    else:
        name, score = "MAE", lambda r: r.metrics.mae
        scored = evaluated
        fmt = "{:,.2f} units"
        prefix = (
            "Every backtest window had zero actual demand, so WAPE is undefined; models were ranked by MAE. "
        )
    best = min(scored, key=score)
    limit = score(best) * (1 + tolerance) + (1e-12 if name == "MAE" else 0)
    near = [r for r in scored if score(r) <= limit]
    chosen = min(near, key=lambda r: (r.complexity, score(r)))
    if chosen is best:
        reason = f"{best.model} had the lowest backtest {name} ({fmt.format(score(best))})."
    else:
        reason = (
            f"{chosen.model} ({name} {fmt.format(score(chosen))}) is within {tolerance:.0%} of the most "
            f"accurate model, {best.model} ({fmt.format(score(best))}), and is simpler, so it was preferred."
        )
    naive = next((r for r in scored if r.model == Naive.name), None)
    if naive and chosen is not naive and score(chosen) >= score(naive):
        reason += " Note: it does not beat the naive baseline."
    return chosen, prefix + reason


def choose(results: list[BacktestResult], strategy: str) -> tuple[BacktestResult, str, str | None]:
    """Apply a strategy to already-computed backtest results: (chosen, reason, warning or None).

    Switching strategy therefore never re-runs the backtest.
    """
    if strategy not in STRATEGIES:
        raise ValueError(f"strategy must be one of {STRATEGIES}")
    combo = next((r for r in results if r.model == Combination.name and r.metrics is not None), None)
    if strategy == "combination" and combo is not None:
        return combo, COMBINATION_REASON, None
    chosen, reason = select_model(results, FORECAST.simplicity_tolerance)
    note = (
        "The combination could not be evaluated on this history; used the best single model."
        if strategy == "combination"
        else None
    )
    return chosen, reason, note


def key_for(model_name: str) -> str:
    return next(k for k, cls in MODEL_CLASSES.items() if cls.name == model_name)


def refit_forecast(series: PreparedSeries, model_name: str, horizon: int) -> ForecastResult:
    """Fit the named model on the FULL history and forecast `horizon` periods."""
    return make_factory(key_for(model_name), series.freq, series.season)().fit(series.y).predict(horizon)


def run_forecast(
    df: pd.DataFrame,
    product_id: str,
    freq: str = "W",
    horizon: int | None = None,
    models: tuple[str, ...] = DEFAULT_MODELS,
    folds: int | None = None,
    store: str | None = None,
    strategy: str = "combination",
) -> ForecastRun:
    series = prepare_series(df, product_id, freq, store)
    y, season = series.y, series.season
    horizon = horizon or FORECAST.default_horizon[freq]
    warnings = list(series.notes)
    if horizon > MAX_HORIZON[freq]:
        raise ValueError(f"Horizon {horizon} exceeds the maximum of {MAX_HORIZON[freq]} for this frequency.")
    if horizon > len(y) // 3:
        warnings.append(
            f"The horizon ({horizon}) is long relative to the history ({len(y)} periods); "
            "treat later forecast periods with extra caution."
        )

    n_folds = plan_folds(len(y), horizon, folds or FORECAST.backtest_folds, min_train=max(8, horizon))
    if n_folds < (folds or FORECAST.backtest_folds):
        warnings.append(
            f"History allows only {n_folds} backtest fold(s); accuracy estimates are less certain."
        )

    results = [backtest(y, make_factory(k, freq, season), horizon, n_folds) for k in models]
    skipped = [r.model for r in results if r.metrics is None]
    if skipped:
        warnings.append(f"Not evaluated (too little history): {', '.join(skipped)}.")
    chosen, reason, note = choose(results, strategy)
    if note:
        warnings.append(note)
    final = refit_forecast(series, chosen.model, horizon)
    return ForecastRun(series, horizon, n_folds, results, chosen.model, reason, final, warnings)
