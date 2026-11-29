"""Rolling-origin (time-series cross-validation) backtest.

With history y[0..n-1], horizon h and k folds, fold i trains on everything
before a cutoff and is tested on the next h periods:

    fold 1: train y[: n-k·h]          test y[n-k·h : n-(k-1)·h]
    ...
    fold k: train y[: n-h]            test y[n-h : n]

Training data always ends strictly before the test window starts, models are
re-fitted from scratch in every fold, and the data is never shuffled.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from demandsense.evaluation.metrics import Metrics, evaluate, naive_scale
from demandsense.exceptions import DemandSenseError, InsufficientDataError
from demandsense.forecasting.base import Forecaster


@dataclass
class Fold:
    number: int
    train_end: pd.Timestamp
    test_start: pd.Timestamp
    actual: pd.Series
    forecast: pd.Series


@dataclass
class BacktestResult:
    model: str
    complexity: int
    folds: list[Fold]
    metrics: Metrics | None  # pooled over all fold forecasts
    error: str | None = None  # why the model could not be evaluated

    def predictions(self) -> pd.DataFrame:
        rows = [
            pd.DataFrame(
                {
                    "period": f.actual.index,
                    "actual": f.actual.values,
                    "forecast": f.forecast.values,
                    "fold": f.number,
                }
            )
            for f in self.folds
        ]
        return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def fold_cutoffs(n: int, horizon: int, folds: int) -> list[int]:
    """Index where each fold's test window starts (oldest first)."""
    return [n - (folds - i) * horizon for i in range(folds)]


def backtest(y: pd.Series, factory: Callable[[], Forecaster], horizon: int, folds: int) -> BacktestResult:
    probe = factory()
    out: list[Fold] = []
    actual_all, forecast_all = [], []
    scales = []
    for i, cut in enumerate(fold_cutoffs(len(y), horizon, folds), start=1):
        train, test = y.iloc[:cut], y.iloc[cut : cut + horizon]
        if len(train) < probe.min_history():
            continue  # not enough training history for this model in this fold
        assert train.index.max() < test.index.min(), "leakage: training data overlaps the test window"
        try:
            pred = factory().fit(train).predict(len(test)).mean
        except DemandSenseError:
            continue
        pred.index = test.index
        out.append(Fold(i, train.index.max(), test.index.min(), test, pred))
        actual_all.append(test.to_numpy())
        forecast_all.append(pred.to_numpy())
        scales.append(naive_scale(train.to_numpy(), 1))
    if not out:
        return BacktestResult(
            probe.name,
            probe.complexity,
            [],
            None,
            f"Needs at least {probe.min_history()} training periods per fold.",
        )
    valid_scales = [s for s in scales if s]
    metrics = evaluate(
        np.concatenate(actual_all),
        np.concatenate(forecast_all),
        scale=float(np.mean(valid_scales)) if valid_scales else None,
    )
    return BacktestResult(probe.name, probe.complexity, out, metrics)


def plan_folds(n: int, horizon: int, requested: int, min_train: int) -> int:
    """Largest number of folds (≤ requested) that leaves min_train periods before the first test window."""
    for k in range(requested, 0, -1):
        if n - k * horizon >= min_train:
            return k
    raise InsufficientDataError(
        f"{n} periods is too short to test a {horizon}-period forecast (need at least {min_train + horizon})."
    )
