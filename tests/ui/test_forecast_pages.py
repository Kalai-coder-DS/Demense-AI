"""Forecast and Evaluation pages with processed data (Streamlit AppTest)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")
from streamlit.testing.v1 import AppTest  # noqa: E402

from ui import state as S  # noqa: E402

APP = str(Path(__file__).resolve().parents[2] / "app.py")


def _processed() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    days = pd.date_range("2022-01-03", "2023-12-31")
    rows = [(d, p, float(rng.poisson(20 if p == "A" else 6))) for d in days for p in ("A", "B")]
    df = pd.DataFrame(rows, columns=["date", "product_id", "quantity"])
    df["product_id"] = df["product_id"].astype("category")
    return df


def _app() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.session_state[S.PROCESSED_DF] = _processed()
    at.session_state[S.PROCESSED_SIG] = "test"
    at.session_state[S.DATASET_NAME] = "synthetic.csv"
    return at


def test_forecast_page_runs_and_shares_state_with_evaluation():
    at = _app()
    at.switch_page("views/forecast.py").run()
    assert not at.exception
    state = at.session_state[S.FORECAST_STATE]
    assert state["product"] == "A" and state["recommended"].startswith("Combination")

    at.radio[0].set_value("best").run()
    assert not at.exception

    at.switch_page("views/evaluation.py").run()
    assert not at.exception


def test_evaluation_without_forecast_prompts_user():
    at = _app()
    at.switch_page("views/evaluation.py").run()
    assert not at.exception
    assert any("Run a forecast" in i.value for i in at.info)
