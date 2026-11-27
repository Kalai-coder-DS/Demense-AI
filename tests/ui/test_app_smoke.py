"""UI smoke tests using Streamlit's headless AppTest.

Each page must render without raising an exception. Skipped automatically
when Streamlit is not installed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from ui.pages_registry import PAGES  # noqa: E402

APP = str(Path(__file__).resolve().parents[2] / "app.py")


def test_app_starts_on_overview():
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "Overview"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.title)
def test_each_page_renders(page):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.switch_page(page.file).run()
    assert not at.exception
    assert at.title[0].value == page.title
