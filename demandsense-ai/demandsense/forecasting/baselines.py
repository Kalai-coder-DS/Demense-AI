"""Baseline forecasts. Simple, transparent, and often hard to beat."""

from __future__ import annotations

import numpy as np

from demandsense.forecasting.base import Forecaster

MA_WINDOWS = {"D": (7, 14, 28), "W": (2, 4, 8, 13), "M": (2, 3, 6)}


class Naive(Forecaster):
    name = "Naive"
    complexity = 0
    description = "Every future period equals the last observed period."

    def min_history(self) -> int:
        return 1

    def _fit(self, y):
        self._level = y[-1]

    def _predict(self, horizon):
        return np.full(horizon, self._level), None, None, None


class SeasonalNaive(Forecaster):
    name = "Seasonal naive"
    complexity = 1
    description = "Each future period equals the same period one season earlier."

    def min_history(self) -> int:
        return self.season + 1

    def _fit(self, y):
        self._last_season = y[-self.season :]

    def _predict(self, horizon):
        reps = int(np.ceil(horizon / self.season))
        return np.tile(self._last_season, reps)[:horizon], None, None, None

    def details(self):
        return f"season = {self.season}"


class MovingAverage(Forecaster):
    """Flat forecast at the mean of the last k periods.

    k is chosen on the TRAINING data only: for each candidate window, the
    average absolute error of rolling one-step-ahead predictions over the
    training series; the smallest error wins.
    """

    name = "Moving average"
    complexity = 1
    description = "Average of the most recent periods; window chosen on training data."

    def min_history(self) -> int:
        return min(MA_WINDOWS[self.freq]) + 2

    def _fit(self, y):
        best, best_err = None, np.inf
        for k in MA_WINDOWS[self.freq]:
            if len(y) <= k + 1:
                continue
            preds = np.convolve(y, np.ones(k) / k, mode="valid")[:-1]  # mean of y[t-k:t] predicts y[t]
            err = np.mean(np.abs(y[k:] - preds))
            if err < best_err:
                best, best_err = k, err
        self.window = best or min(len(y), min(MA_WINDOWS[self.freq]))
        self._level = float(np.mean(y[-self.window :]))

    def _predict(self, horizon):
        return np.full(horizon, self._level), None, None, None

    def details(self):
        return f"window = {self.window}"


class Combination(Forecaster):
    """Equal-weight average of naive, moving average and ETS forecasts.

    Averaging several reasonable forecasts cancels part of their individual
    errors and is a well-established, robust approach (it performs strongly
    in the M forecasting competitions). On the Online Retail II sample it beat
    the naive baseline more consistently than choosing one "best" model per
    product, whose choice was often driven by luck in a short backtest.
    """

    name = "Combination (naive + MA + ETS)"
    complexity = 2
    description = "Average of naive, moving-average and ETS forecasts; robust default."

    def _members(self):
        from demandsense.forecasting.ets import ETS  # local import avoids a circular import

        return [
            Naive(self.freq, self.season),
            MovingAverage(self.freq, self.season),
            ETS(self.freq, self.season),
        ]

    def min_history(self) -> int:
        return max(m.min_history() for m in self._members())

    def fit(self, y):
        self.members_ = [m.fit(y) for m in self._members()]  # each member validates and fits normally
        return super().fit(y)

    def _fit(self, y):
        pass  # members are fitted in fit()

    def _predict(self, horizon):
        preds = np.mean([m._predict(horizon)[0] for m in self.members_], axis=0)
        return preds, None, None, None

    def details(self):
        return "; ".join(f"{m.name}: {m.details() or 'last value'}" for m in self.members_)
