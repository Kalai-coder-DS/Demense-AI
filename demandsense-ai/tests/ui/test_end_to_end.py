"""Integration: one session goes load → map → validate → process → every page → PDF (Streamlit AppTest)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")
pytest.importorskip("reportlab")
from streamlit.testing.v1 import AppTest  # noqa: E402

from demandsense.ingestion.loader import LoadedData  # noqa: E402
from ui import state as S  # noqa: E402

APP = str(Path(__file__).resolve().parents[2] / "app.py")


def _raw_transactions() -> pd.DataFrame:
    """Two years of daily transactions for 3 products, with a few deliberate problems."""
    rng = np.random.default_rng(42)
    days = pd.date_range("2022-01-03", "2023-12-31")
    rows = []
    for d in days:
        for p, base in (("A", 20), ("B", 8), ("C", 3)):
            rows.append(
                {
                    "InvoiceDate": d.strftime("%Y-%m-%d"),
                    "StockCode": p,
                    "Description": f"Item {p}",
                    "Quantity": int(rng.poisson(base)),
                    "Price": 2.5,
                    "Country": "UK" if p != "C" else "FR",
                }
            )
    df = pd.DataFrame(rows)
    df.loc[5, "Quantity"] = -3  # a return
    df.loc[10, "InvoiceDate"] = "not a date"
    return pd.concat([df, df.iloc[[0]]], ignore_index=True)  # one exact duplicate


def test_full_journey_through_every_page():
    at = AppTest.from_file(APP, default_timeout=180).run()
    at.switch_page("views/data_management.py").run()
    at.session_state[S.LOADED] = LoadedData(_raw_transactions(), "journey.csv", "csv", ["test"])
    at.session_state[S.DATASET_ID] = "journey"
    at.session_state[S.DATASET_NAME] = "journey.csv"
    at.run()
    assert not at.exception
    report = at.session_state[S.REPORT]
    codes = {i.code for i in report.issues}
    assert {"date_invalid", "quantity_negative", "exact_duplicate"} <= codes

    next(b for b in at.button if b.label == "Process data").click().run()
    assert not at.exception and at.session_state[S.PROCESSED_DF] is not None

    for page in ("overview", "explore", "forecast", "evaluation", "products", "inventory", "reports"):
        at.switch_page(f"views/{page}.py").run()
        assert not at.exception, page

    at.switch_page("views/reports.py").run()
    next(b for b in at.button if b.label == "Build PDF report").click().run()
    assert not at.exception
    assert at.session_state["report_pdf"]["bytes"].startswith(b"%PDF-")
