"""Helpers shared by the Forecast and Evaluation pages (formatting only, no modelling)."""

from __future__ import annotations

import pandas as pd

from demandsense.forecasting.engine import ForecastRun
from demandsense.utils.formatting import compact_number, percent
from ui import html

PERIOD_NAME = {"D": "day", "W": "week", "M": "month"}
HISTORY_SHOWN = {"D": 365, "W": 104, "M": 36}


def fmt_pct(v) -> str:
    return percent(v) if v is not None and v == v else "—"


def fmt_num(v) -> str:
    return compact_number(v) if v is not None and v == v else "—"


def leaderboard_rows(run: ForecastRun, displayed: str, recommended: str) -> list[list]:
    """Rows for the model table; pills mark the recommended and displayed models."""
    rows = []
    for r in run.leaderboard().itertuples():
        tags = []
        if r.Model == recommended:
            tags.append(html.status_pill("Recommended", "good"))
        if r.Model == displayed and displayed != recommended:
            tags.append(html.status_pill("Viewing", "info"))
        if r.Note:
            tags.append(html.status_pill("Not evaluated", "neutral"))
        rows.append(
            [
                r.Model,
                fmt_pct(r.WAPE),
                fmt_num(r.MAE),
                fmt_num(r.RMSE),
                fmt_pct(r.MAPE),
                f"{r.MASE:.2f}" if r.MASE == r.MASE and r.MASE is not None else "—",
                percent(r.Bias, signed=True) if r.Bias == r.Bias and r.Bias is not None else "—",
                r.Folds,
                " ".join(tags),
            ]
        )
    return rows


LEADERBOARD_COLUMNS = ["Model", "WAPE", "MAE", "RMSE", "MAPE", "MASE", "Bias", "Folds", ""]
LEADERBOARD_NUMERIC = ["WAPE", "MAE", "RMSE", "MAPE", "MASE", "Bias", "Folds"]


def forecast_table(result) -> pd.DataFrame:
    out = pd.DataFrame({"period_start": result.mean.index.date, "forecast": result.mean.round(1).values})
    if result.lower is not None:
        out["lower"] = result.lower.round(1).values
        out["upper"] = result.upper.round(1).values
    return out
