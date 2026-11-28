"""Products and Reports pages (Streamlit AppTest)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")
pytest.importorskip("reportlab")
from streamlit.testing.v1 import AppTest  # noqa: E402

from ui import state as S  # noqa: E402

APP = str(Path(__file__).resolve().parents[2] / "app.py")


def _processed() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    days = pd.date_range("2022-01-03", "2023-12-31")
    rows = [(d, p, float(rng.poisson(20 if p == "A" else 6))) for d in days for p in ("A", "B", "C")]
    df = pd.DataFrame(rows, columns=["date", "product_id", "quantity"])
    df["product_id"] = df["product_id"].astype("category")
    return df


def _app(page: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.session_state[S.PROCESSED_DF] = _processed()
    at.session_state[S.PROCESSED_SIG] = "test"
    at.session_state[S.DATASET_NAME] = "synthetic.csv"
    at.switch_page(page).run()
    return at


def test_products_page_profile_and_comparison():
    at = _app("views/products.py")
    assert not at.exception
    assert any("Demand pattern" in m.value for m in at.markdown)


def test_reports_page_builds_pdf():
    at = _app("views/reports.py")
    assert not at.exception
    next(b for b in at.button if b.label == "Build PDF report").click().run()
    assert not at.exception
    assert at.session_state["report_pdf"]["bytes"].startswith(b"%PDF-")
