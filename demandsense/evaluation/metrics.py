"""Forecast accuracy metrics.

All metrics compare out-of-sample forecasts with actuals; they are never
computed on training data.

  MAE   mean |error|                   average units off per period
  RMSE  sqrt(mean error²)              like MAE but punishes large misses more
  WAPE  Σ|error| / Σ|actual|           share of total volume mis-forecast (primary metric)
  MAPE  mean |error| / |actual|        only over non-zero actuals; undefined when actual = 0
  MASE  MAE / in-sample naive MAE      < 1 means better than the naive benchmark
  Bias  Σ(forecast − actual) / Σ|actual|  > 0 over-forecasting, < 0 under-forecasting
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np


@dataclass
class Metrics:
    mae: float
    rmse: float
    wape: float | None
    mape: float | None
    mape_excluded: int  # periods with zero actual left out of MAPE
    mase: float | None
    bias: float | None
    n: int

    def as_dict(self) -> dict:
        return asdict(self)


def _arrays(actual, forecast) -> tuple[np.ndarray, np.ndarray]:
    a = np.asarray(actual, dtype=float)
    f = np.asarray(forecast, dtype=float)
    if a.shape != f.shape:
        raise ValueError(f"actual and forecast lengths differ: {a.shape} vs {f.shape}")
    if a.size == 0:
        raise ValueError("No values to evaluate")
    if np.isnan(a).any() or np.isnan(f).any():
        raise ValueError("NaN in actual or forecast")
    return a, f


def mae(actual, forecast) -> float:
    a, f = _arrays(actual, forecast)
    return float(np.mean(np.abs(a - f)))


def rmse(actual, forecast) -> float:
    a, f = _arrays(actual, forecast)
    return float(np.sqrt(np.mean((a - f) ** 2)))


def wape(actual, forecast) -> float | None:
    a, f = _arrays(actual, forecast)
    denom = np.sum(np.abs(a))
    return float(np.sum(np.abs(a - f)) / denom) if denom > 0 else None


def mape(actual, forecast) -> tuple[float | None, int]:
    """(MAPE over non-zero actuals, number of zero-actual periods excluded)."""
    a, f = _arrays(actual, forecast)
    nonzero = a != 0
    excluded = int((~nonzero).sum())
    if not nonzero.any():
        return None, excluded
    return float(np.mean(np.abs(a[nonzero] - f[nonzero]) / np.abs(a[nonzero]))), excluded


def naive_scale(train, season: int = 1) -> float | None:
    """In-sample MAE of the (seasonal) naive method — the MASE denominator."""
    y = np.asarray(train, dtype=float)
    if len(y) <= season:
        return None
    scale = float(np.mean(np.abs(y[season:] - y[:-season])))
    return scale if scale > 0 else None


def bias(actual, forecast) -> float | None:
    a, f = _arrays(actual, forecast)
    denom = np.sum(np.abs(a))
    return float(np.sum(f - a) / denom) if denom > 0 else None


def evaluate(actual, forecast, scale: float | None = None) -> Metrics:
    a, f = _arrays(actual, forecast)
    m, excluded = mape(a, f)
    err = mae(a, f)
    return Metrics(
        mae=err,
        rmse=rmse(a, f),
        wape=wape(a, f),
        mape=m,
        mape_excluded=excluded,
        mase=err / scale if scale else None,
        bias=bias(a, f),
        n=int(a.size),
    )


METRIC_HELP = {
    "MAE": "Average number of units the forecast was off per period.",
    "RMSE": "Like MAE, but large misses count more. Useful when big errors are costly.",
    "WAPE": "Total absolute error as a share of total actual demand. 20% = forecasts missed "
    "one unit in five overall. Robust to zero-demand periods; the main ranking metric.",
    "MAPE": "Average percentage error per period. Periods with zero actual demand are excluded "
    "(dividing by zero is undefined), so it can mislead on low-volume items.",
    "MASE": "Error relative to the naive 'same as last period' method on the training data. "
    "Below 1 = better than naive.",
    "Bias": "Positive = forecasts too high on balance; negative = too low.",
}
