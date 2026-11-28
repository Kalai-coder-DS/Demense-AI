"""Common interface for all forecasting models.

Every model follows the same contract, so the backtest and the UI treat
them identically:

    model = SomeModel(...).fit(train)      # train: pd.Series with a regular DatetimeIndex
    result = model.predict(horizon)        # ForecastResult

predict() raises ModelNotFittedError if fit() was not called first.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np
import pandas as pd

from demandsense.exceptions import InsufficientDataError, ModelNotFittedError
from demandsense.forecasting.timeseries import future_index


@dataclass
class ForecastResult:
    mean: pd.Series
    lower: pd.Series | None = None  # prediction interval, only for models that support it
    upper: pd.Series | None = None
    interval_level: float | None = None
    model: str = ""
    details: str = ""  # e.g. chosen parameters


class Forecaster(ABC):
    name: str = "Forecaster"
    complexity: int = 0  # lower = simpler; used to prefer simple models on near-ties
    supports_intervals: bool = False
    description: str = ""

    def __init__(self, freq: str = "W", season: int = 52):
        self.freq = freq
        self.season = season
        self._fitted = False
        self._last: pd.Timestamp | None = None
        self._train: np.ndarray | None = None

    # ---- contract ---------------------------------------------------------
    def min_history(self) -> int:
        return 2

    def fit(self, y: pd.Series) -> Forecaster:
        if len(y) < self.min_history():
            raise InsufficientDataError(
                f"{self.name} needs at least {self.min_history()} periods; got {len(y)}."
            )
        if y.isna().any():
            raise ValueError("Training series contains missing values")
        self._train = y.to_numpy(dtype=float)
        self._last = y.index[-1]
        self._fit(self._train)
        self._fitted = True
        return self

    def predict(self, horizon: int) -> ForecastResult:
        if not self._fitted:
            raise ModelNotFittedError(f"{self.name}: call fit() before predict().")
        if horizon < 1:
            raise ValueError("horizon must be >= 1")
        idx = future_index(self._last, horizon, self.freq)
        mean, lower, upper, level = self._predict(horizon)
        # Demand cannot be negative: clip point forecasts and interval bounds at zero.
        to_series = lambda a: pd.Series(np.clip(a, 0, None), index=idx) if a is not None else None  # noqa: E731
        return ForecastResult(
            mean=to_series(mean),
            lower=to_series(lower),
            upper=to_series(upper),
            interval_level=level,
            model=self.name,
            details=self.details(),
        )

    def details(self) -> str:
        return ""

    # ---- implemented by subclasses ----------------------------------------
    @abstractmethod
    def _fit(self, y: np.ndarray) -> None: ...

    @abstractmethod
    def _predict(
        self, horizon: int
    ) -> tuple[np.ndarray, np.ndarray | None, np.ndarray | None, float | None]: ...
