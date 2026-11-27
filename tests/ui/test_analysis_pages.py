"""Overview and Explore pages render with processed data (no exceptions, real KPIs)."""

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
    days = pd.date_range("2023-01-02", "2024-06-30")
    rows = [(d, p, float(rng.poisson(20 if p == "A" else 5)), "UK" if p == "A" else "FR")
            for d in days for p in ("A", "B", "C")]  # fmt: skip
    df = pd.DataFrame(rows, columns=["date", "product_id", "quantity", "region"])
    df["product_id"] = df["product_id"].astype("category")
    df["sales_amount"] = df["quantity"] * 2.5
    return df


def _open(page: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.session_state[S.PROCESSED_DF] = _processed()
    at.session_state[S.PROCESSED_SIG] = "test"
    at.session_state[S.DATASET_NAME] = "synthetic.csv"
    at.switch_page(page).run()
    return at


def test_overview_renders_kpis():
    at = _open("views/overview.py")
    assert not at.exception
    assert any("Total units sold" in m.value for m in at.markdown)


@pytest.mark.parametrize("granularity", ["D", "W", "M"])
def test_explore_renders_every_granularity(granularity):
    at = _open("views/explore.py")
    assert not at.exception
    at.selectbox[0].set_value(granularity).run()
    assert not at.exception
