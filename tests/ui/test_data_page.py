"""Data page: renders empty, and runs the full map -> validate -> process flow."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from demandsense.ingestion.loader import LoadedData  # noqa: E402
from ui import state as S  # noqa: E402

APP = str(Path(__file__).resolve().parents[2] / "app.py")
PAGE = "views/data_management.py"


def _open_data_page():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.switch_page(PAGE).run()
    return at


def test_empty_data_page_offers_sources():
    at = _open_data_page()
    assert not at.exception
    assert at.radio[0].options == ["Upload a file", "Sample dataset"]


def test_loaded_data_is_mapped_validated_and_processed(messy_retail):
    at = _open_data_page()
    at.session_state[S.LOADED] = LoadedData(messy_retail, "messy.csv", "csv", ["test"])
    at.session_state[S.DATASET_ID] = "test-id"
    at.session_state[S.DATASET_NAME] = "messy.csv"
    at.run()
    assert not at.exception
    assert at.session_state[S.REPORT].usable_rows == 7  # auto-mapping found the right columns

    process = next(b for b in at.button if b.label == "Process data")
    process.click().run()
    assert not at.exception
    assert at.session_state[S.PROCESSED_DF] is not None
    assert len(at.session_state[S.PROCESSED_DF]) == 5
