"""Inventory page and sidebar filters (Streamlit AppTest)."""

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
    rows = [(d, p, float(rng.poisson(20 if p == "A" else 6)), "UK" if p == "A" else "FR")
            for d in days for p in ("A", "B")]  # fmt: skip
    df = pd.DataFrame(rows, columns=["date", "product_id", "quantity", "region"])
    df["product_id"] = df["product_id"].astype("category")
    return df


def _app(page: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.session_state[S.PROCESSED_DF] = _processed()
    at.session_state[S.PROCESSED_SIG] = "test"
    at.session_state[S.DATASET_NAME] = "synthetic.csv"
    at.switch_page(page).run()
    return at


def test_inventory_asks_for_stock_then_plans():
    at = _app("views/inventory.py")
    assert not at.exception
    assert any("not known" in i.value for i in at.info)
    stock = next(n for n in at.number_input if n.label == "Current stock (units)")
    stock.set_value(500.0).run()
    assert not at.exception
    assert any("Reorder point" in m.value for m in at.markdown)


def test_sidebar_filters_render_and_narrow_data():
    at = _app("views/overview.py")
    assert not at.exception
    region = next(m for m in at.multiselect if m.label == "Country / region")
    region.set_value(["FR"]).run()
    assert not at.exception
    assert any("Filtered" in c.value for c in at.caption)
