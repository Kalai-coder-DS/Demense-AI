"""One-click sample: the empty-state button loads and processes the bundled sample."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from demandsense.config import SAMPLE_FILE  # noqa: E402

APP = str(Path(__file__).resolve().parents[2] / "app.py")
pytestmark = pytest.mark.skipif(not SAMPLE_FILE.is_file(), reason="sample dataset not present")


def test_sample_button_loads_and_processes_data():
    at = AppTest.from_file(APP, default_timeout=120).run()
    button = next(b for b in at.button if b.label == "Try it with sample data")
    button.click().run()
    assert not at.exception
    assert at.session_state["processed_df"] is not None
    # Overview now shows KPIs instead of the empty state
    assert not any("No dataset loaded" in i.value for i in at.info)


def test_data_page_shows_same_processed_state():
    at = AppTest.from_file(APP, default_timeout=120).run()
    next(b for b in at.button if b.label == "Try it with sample data").click().run()
    at.switch_page("views/data_management.py").run()
    assert not at.exception
    assert any("Data processed" in s.value for s in at.success)
    assert not any("Process again" in w.value for w in at.warning)
