"""Forecasting methods for intermittent demand: many periods with zero sales.

Ordinary smoothing treats a run of zeros as "demand is falling" and a single big
order as "demand is rising". Intermittent-demand methods instead model two things
separately: how big an order is when it happens, and how often it happens.

  Croston (1972)   smooth the non-zero sizes z and the intervals p between them,
                   updated only in periods with demand. Forecast = z / p.
  SBA (Syntetos & Boylan, 2005)
                   Croston's z / p is biased upwards; multiplying by (1 - α/2)
                   removes most of the bias. The usual choice in practice.
  TSB (Teunter, Syntetos & Babai, 2011)
                   smooth the PROBABILITY of demand every period (so it decays
                   during long runs of zeros, which suits products being phased
                   out) and the size when demand occurs. Forecast = probability × size.

All three give a flat forecast: the expected demand per period (a rate), not a
prediction of which period the next order lands in. Smoothing constants are
chosen on the TRAINING data only, by the mean squared error of one-step-ahead
forecasts, from small grids that cover the values recommended in the literature.
"""

from __future__ import annotations

import numpy as np

from demandsense.forecasting.base import Forecaster

ALPHAS = (0.05, 0.1, 0.2, 0.3)  # size / interval smoothing
BETAS = (0.02, 0.05, 0.1, 0.2)  # TSB probability smoothing
WARM_UP = 1  # skip the first demand period when scoring one-step forecasts


def croston_path(y: np.ndarray, alpha: float, debias: float = 1.0) -> tuple[np.ndarray, float]:
    """One-step-ahead forecasts f[t] (made before y[t] is seen) and the final forecast.

    Initialisation uses the first demand: z = first non-zero size, p = its position + 1.
    Before the first demand the forecast is 0. `debias` is 1 for Croston, 1 - α/2 for SBA.
    """
    n = len(y)
    f = np.zeros(n)
    nz = np.flatnonzero(y > 0)
    if len(nz) == 0:
        return f, 0.0
    first = nz[0]
    z, p, q = float(y[first]), float(first + 1), 1
    for t in range(first + 1, n):
        f[t] = debias * z / p
        if y[t] > 0:
            z += alpha * (y[t] - z)
            p += alpha * (q - p)
            q = 1
        else:
            q += 1
    return f, debias * z / p


def tsb_path(y: np.ndarray, alpha: float, beta: float) -> tuple[np.ndarray, float]:
    """TSB one-step-ahead forecasts and the final forecast.

    Initialisation: probability = share of periods with demand up to and including the
    first demand; size = first non-zero size.
    """
    n = len(y)
    f = np.zeros(n)
    nz = np.flatnonzero(y > 0)
    if len(nz) == 0:
        return f, 0.0
    first = nz[0]
    d, z = 1.0 / (first + 1), float(y[first])
    for t in range(first + 1, n):
        f[t] = d * z
        occurred = y[t] > 0
        d += beta * (float(occurred) - d)
        if occurred:
            z += alpha * (y[t] - z)
    return f, d * z


def _score(y: np.ndarray, f: np.ndarray) -> float:
    """Mean squared one-step error after the first demand (+ warm-up)."""
    nz = np.flatnonzero(y > 0)
    if len(nz) == 0:
        return 0.0
    start = nz[0] + 1 + WARM_UP
    if start >= len(y):
        start = nz[0] + 1
    if start >= len(y):
        return 0.0
    return float(np.mean((y[start:] - f[start:]) ** 2))


class _Intermittent(Forecaster):
    complexity = 1

    def min_history(self) -> int:
        return 4

    def _predict(self, horizon):
        return np.full(horizon, self._level), None, None, None


class Croston(_Intermittent):
    name = "Croston"
    description = "Smooths order size and the gap between orders separately; forecast = size / gap."
    _debiased = False

    def _fit(self, y):
        best = None
        for a in ALPHAS:
            debias = 1 - a / 2 if self._debiased else 1.0
            f, final = croston_path(y, a, debias)
            err = _score(y, f)
            if best is None or err < best[0]:
                best = (err, a, final)
        _, self.alpha, self._level = best

    def details(self):
        return f"α = {self.alpha}"


class SBA(Croston):
    name = "SBA (Croston, bias-corrected)"
    description = "Croston with the Syntetos–Boylan bias correction (× (1 − α/2))."
    _debiased = True


class TSB(_Intermittent):
    name = "TSB"
    description = (
        "Smooths the probability of an order every period and its size; forecast = probability × size."
    )

    def _fit(self, y):
        best = None
        for a in ALPHAS:
            for b in BETAS:
                f, final = tsb_path(y, a, b)
                err = _score(y, f)
                if best is None or err < best[0]:
                    best = (err, a, b, final)
        _, self.alpha, self.beta, self._level = best

    def details(self):
        return f"α = {self.alpha}, β = {self.beta}"
