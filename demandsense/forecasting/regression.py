"""Machine-learning forecasters on time features (scikit-learn).

Features for predicting period t, built ONLY from data before t:
  * trend          t (position in the series)
  * calendar       day-of-week dummies (daily) or yearly Fourier terms (weekly/monthly)
  * lags           y[t-1], y[t-2], and y[t-season] when there is enough history
  * rolling mean   mean of the previous k periods (y[t-k] … y[t-1])

Multi-step forecasts are recursive: the prediction for t+1 is fed back as a
lag when predicting t+2, so no future actual value is ever used.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from demandsense.config import FORECAST
from demandsense.forecasting.base import Forecaster
from demandsense.forecasting.timeseries import future_index

ROLL = {"D": 7, "W": 4, "M": 3}
FOURIER_K = {"W": 3, "M": 2}
PERIODS_PER_YEAR = {"W": 52.1775, "M": 12.0}
MIN_ROWS_PER_FEATURE = 2  # need at least this many training rows per feature


def calendar_features(dates: pd.DatetimeIndex, freq: str) -> np.ndarray:
    if freq == "D":
        dow = dates.day_of_week.to_numpy()
        return np.stack([(dow == d).astype(float) for d in range(6)], axis=1)  # Sunday is the baseline
    if freq == "W":
        pos = dates.day_of_year.to_numpy() / 365.25 * PERIODS_PER_YEAR["W"]
    else:
        pos = dates.month.to_numpy() - 1.0
    cols = []
    for k in range(1, FOURIER_K[freq] + 1):
        ang = 2 * np.pi * k * pos / PERIODS_PER_YEAR[freq]
        cols += [np.sin(ang), np.cos(ang)]
    return np.stack(cols, axis=1)


class _LagRegressor(Forecaster):
    complexity = 3

    def _lags(self, n: int, allow_seasonal: bool = True) -> list[int]:
        lags = [1, 2]
        if allow_seasonal and n >= self.season + 20:
            lags.append(self.season)
        return lags

    def min_history(self) -> int:
        return 20

    def _row(self, hist: np.ndarray, t: int, cal_row: np.ndarray) -> np.ndarray:
        """Feature row for position t using hist[:t] only."""
        past = hist[:t]
        lag_vals = [past[-lag] for lag in self.lags_]
        roll = past[-ROLL[self.freq] :].mean()
        return np.concatenate([[t], lag_vals, [roll], cal_row])

    def _make_model(self):
        raise NotImplementedError

    def _fit(self, y, allow_seasonal: bool = True):
        n = len(y)
        self.lags_ = self._lags(n, allow_seasonal)
        start = max(max(self.lags_), ROLL[self.freq])
        dates = pd.date_range(end=self._last, periods=n, freq={"D": "D", "W": "7D", "M": "MS"}[self.freq])
        cal = calendar_features(dates, self.freq)
        X = np.array([self._row(y, t, cal[t]) for t in range(start, n)])
        target = y[start:]
        if allow_seasonal and len(self.lags_) > 2 and len(target) < MIN_ROWS_PER_FEATURE * X.shape[1]:
            return self._fit(y, allow_seasonal=False)  # too few rows to learn the seasonal lag: drop it once
        self.model_ = self._make_model().fit(X, target)
        self.n_features_ = X.shape[1]

    def _predict(self, horizon):
        hist = list(self._train)
        n = len(hist)
        cal = calendar_features(future_index(self._last, horizon, self.freq), self.freq)
        preds = []
        for h in range(horizon):
            row = self._row(np.asarray(hist), n + h, cal[h])
            p = float(self.model_.predict(row.reshape(1, -1))[0])
            p = max(p, 0.0)  # feed back a feasible (non-negative) value
            preds.append(p)
            hist.append(p)
        return np.array(preds), None, None, None

    def details(self):
        return f"lags {self.lags_}, rolling mean {ROLL[self.freq]}, {self.n_features_} features"


class RidgeRegression(_LagRegressor):
    name = "Linear regression (ridge)"
    complexity = 3
    description = "Linear model on trend, calendar, lag and rolling-mean features; recursive forecasts."

    def _make_model(self):
        return make_pipeline(StandardScaler(), Ridge(alpha=1.0))


class RandomForest(_LagRegressor):
    name = "Random forest"
    complexity = 4
    description = (
        "Ensemble of decision trees on the same features; captures non-linear effects "
        "but cannot extrapolate trends."
    )

    def min_history(self) -> int:
        return 30

    def _make_model(self):
        return RandomForestRegressor(
            n_estimators=200, max_depth=6, min_samples_leaf=3, random_state=FORECAST.random_seed, n_jobs=1
        )
