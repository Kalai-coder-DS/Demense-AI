"""Exponential smoothing (ETS) with additive errors, written out explicitly.

State-space form (Hyndman & Athanasopoulos, *Forecasting: Principles and Practice*):

    forecast   ŷ_t = l_{t-1} + φ·b_{t-1} + s_{t-m}
    error      e_t = y_t − ŷ_t
    level      l_t = l_{t-1} + φ·b_{t-1} + α·e_t
    trend      b_t = φ·b_{t-1} + β·e_t          (only with a damped trend)
    season     s_t = s_{t-m} + γ·e_t            (only with seasonality)

Candidate models: ETS(A,N,N) simple smoothing, ETS(A,Ad,N) damped trend, and
their seasonal versions ETS(A,N,A) / ETS(A,Ad,A) when there are at least two
full seasons and the season is short enough to estimate (≤ 24 periods; a
52-week season would need many years of data, so weekly data uses
non-seasonal ETS and yearly patterns are left to other models).

Parameters (and the initial level/trend) are estimated by minimising the sum
of squared one-step-ahead errors on the training data. The candidate with the
lowest AICc (fit penalised by number of parameters) is kept.

Prediction intervals come from simulating many future paths with normally
distributed errors (σ estimated from training residuals) and taking quantiles.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import minimize

from demandsense.config import FORECAST
from demandsense.forecasting.base import Forecaster

MAX_SEASON = 24
PHI_BOUNDS = (0.80, 0.98)


def _sse_and_states(params, y, trend, seasonal, m, s0):
    alpha, beta_frac, gamma_frac, phi, l0, b0 = params
    beta = alpha * beta_frac if trend else 0.0
    gamma = (1 - alpha) * gamma_frac if seasonal else 0.0
    phi = phi if trend else 0.0
    level, slope = l0, (b0 if trend else 0.0)
    season = s0.copy() if seasonal else np.zeros(1)
    sse = 0.0
    resid = np.empty(len(y))
    for t, obs in enumerate(y):
        s_idx = t % m if seasonal else 0
        s_prev = season[s_idx] if seasonal else 0.0
        pred = level + phi * slope + s_prev
        err = obs - pred
        resid[t] = err
        sse += err * err
        new_level = level + phi * slope + alpha * err
        slope = phi * slope + beta * err
        if seasonal:
            season[s_idx] = s_prev + gamma * err
        level = new_level
    return sse, resid, (level, slope, season, alpha, beta, gamma, phi)


def _sse_only(params, y, trend, seasonal, m, s0):
    return _sse_and_states(params, y, trend, seasonal, m, s0)[0]


class ETS(Forecaster):
    name = "Exponential smoothing (ETS)"
    complexity = 2
    supports_intervals = True
    description = (
        "Weighted average of the past with optional damped trend and seasonality; AICc picks the form."
    )

    def __init__(self, freq="W", season=52, interval_level: float | None = None, n_paths: int = 2000):
        super().__init__(freq, season)
        self.interval_level = interval_level or FORECAST.interval_level
        self.n_paths = n_paths

    def min_history(self) -> int:
        return 6

    def _candidates(self, n: int) -> list[tuple[bool, bool]]:
        cands = [(False, False), (True, False)]
        if self.season <= MAX_SEASON and n >= 2 * self.season + 2:
            cands += [(False, True), (True, True)]
        return cands

    def _fit(self, y):
        n = len(y)
        best = None
        for trend, seasonal in self._candidates(n):
            m = self.season if seasonal else 1
            if seasonal:
                l0 = y[:m].mean()
                b0 = (y[m : 2 * m].mean() - y[:m].mean()) / m if trend else 0.0
                s0 = y[:m] - l0
            else:
                l0 = y[: min(n, 4)].mean()
                b0 = (y[min(n, 4) : min(n, 8)].mean() - l0) / 4 if trend and n >= 8 else 0.0
                s0 = np.zeros(1)
            x0 = np.array([0.3, 0.1, 0.1, 0.95, l0, b0])
            bounds = [(0.01, 0.99), (0.0, 1.0), (0.0, 1.0), PHI_BOUNDS, (None, None), (None, None)]
            res = minimize(_sse_only, x0, args=(y, trend, seasonal, m, s0), method="L-BFGS-B", bounds=bounds)
            sse, resid, final = _sse_and_states(res.x, y, trend, seasonal, m, s0)
            # parameters: α, l0, [β, φ, b0], [γ + m−1 free seasonal states], σ
            k = 1 + 1 + (3 if trend else 0) + (m if seasonal else 0) + 1
            if n - k - 1 <= 0:
                continue
            aicc = n * np.log(max(sse, 1e-12) / n) + 2 * k + 2 * k * (k + 1) / (n - k - 1)
            if best is None or aicc < best["aicc"]:
                best = dict(
                    aicc=aicc, trend=trend, seasonal=seasonal, m=m, final=final, sse=sse, k=k, resid=resid
                )
        if best is None:  # very short series: fall back to simple smoothing without the AICc check
            l0 = y.mean()
            bounds = [(0.01, 0.99), (0, 1), (0, 1), PHI_BOUNDS, (None, None), (None, None)]
            x0 = np.array([0.3, 0, 0, 0.95, l0, 0])
            res = minimize(
                _sse_only, x0, args=(y, False, False, 1, np.zeros(1)), method="L-BFGS-B", bounds=bounds
            )
            sse, resid, final = _sse_and_states(res.x, y, False, False, 1, np.zeros(1))
            best = dict(aicc=np.nan, trend=False, seasonal=False, m=1, final=final, sse=sse, k=3, resid=resid)
        self._best = best
        self.sigma = float(np.sqrt(best["sse"] / max(n - best["k"], 1)))

    def _paths(self, horizon: int, errors: np.ndarray) -> np.ndarray:
        """Run the state equations forward. errors: (paths, horizon); zeros give the point forecast."""
        level, slope, season, alpha, beta, gamma, phi = self._best["final"]
        n_paths = errors.shape[0]
        lv = np.full(n_paths, level)
        sl = np.full(n_paths, slope)
        seas = np.tile(season, (n_paths, 1)) if self._best["seasonal"] else None
        n_train = len(self._train)
        out = np.empty((n_paths, horizon))
        for h in range(horizon):
            if seas is not None:
                idx = (n_train + h) % self._best["m"]
                s_prev = seas[:, idx]
            else:
                s_prev = 0.0
            pred = lv + phi * sl + s_prev
            e = errors[:, h]
            out[:, h] = pred + e
            new_lv = lv + phi * sl + alpha * e
            sl = phi * sl + beta * e
            if seas is not None:
                seas[:, idx] = s_prev + gamma * e
            lv = new_lv
        return out

    def _predict(self, horizon):
        mean = self._paths(horizon, np.zeros((1, horizon)))[0]
        rng = np.random.default_rng(FORECAST.random_seed)
        sims = self._paths(horizon, rng.normal(0.0, self.sigma, size=(self.n_paths, horizon)))
        tail = (1 - self.interval_level) / 2
        lower, upper = np.quantile(sims, [tail, 1 - tail], axis=0)
        return mean, lower, upper, self.interval_level

    def form(self) -> str:
        return f"ETS(A,{'Ad' if self._best['trend'] else 'N'},{'A' if self._best['seasonal'] else 'N'})"

    def details(self):
        _, _, _, alpha, beta, gamma, phi = self._best["final"]
        parts = [self.form(), f"α={alpha:.2f}"]
        if self._best["trend"]:
            parts += [f"β={beta:.2f}", f"φ={phi:.2f}"]
        if self._best["seasonal"]:
            parts += [f"γ={gamma:.2f}", f"m={self._best['m']}"]
        return ", ".join(parts)
