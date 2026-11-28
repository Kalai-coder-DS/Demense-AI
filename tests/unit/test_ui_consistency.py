"""Phase 8: every page follows the same structure (checked statically, no Streamlit needed)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from ui.pages_registry import PAGES

ROOT = Path(__file__).resolve().parents[2]
NEEDS_DATA = [p.file for p in PAGES if p.file not in ("views/overview.py", "views/data_management.py")]


def _source(file: str) -> str:
    return (ROOT / file).read_text(encoding="utf-8")


def _calls(file: str) -> list[str]:
    tree = ast.parse(_source(file))
    return [
        getattr(n.func, "id", None) or getattr(n.func, "attr", "")
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
    ]


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.title)
def test_every_page_has_header_from_registry(page):
    src = _source(page.file)
    assert f'get_page("{page.file}")' in src, "page must look up its own registry entry"
    assert "page_header(page)" in src


@pytest.mark.parametrize("file", NEEDS_DATA)
def test_analysis_pages_use_shared_empty_state(file):
    assert "require_dataset" in _calls(file)
    assert "if not S.has_dataset():" not in _source(file), "use require_dataset() instead of a copied block"


@pytest.mark.parametrize("file", [p.file for p in PAGES if p.file != "views/data_management.py"])
def test_analysis_pages_respect_global_filters(file):
    calls = _calls(file)
    if file == "views/overview.py" or file in NEEDS_DATA:
        assert "filtered_data" in calls and "filter_caption" in calls


def test_no_page_reads_processed_data_directly_except_data_and_filters():
    for page in PAGES:
        if page.file == "views/data_management.py":
            continue
        assert "st.session_state[S.PROCESSED_DF]" not in _source(page.file), page.file


def test_app_has_friendly_error_boundary():
    src = _source("app.py")
    assert "show_unexpected_error" in src and "is_streamlit_control" in src


def test_streamlit_control_exceptions_pass_through():
    pytest.importorskip("demandsense")
    from ui.errors import is_streamlit_control

    class StopException(Exception):  # imitate Streamlit's flow-control exception
        pass

    StopException.__module__ = "streamlit.runtime.scriptrunner_utils.exceptions"
    assert is_streamlit_control(StopException())
    assert not is_streamlit_control(ValueError("real bug"))


def test_responsive_css_present():
    from ui.styles import CSS

    assert "@media (max-width: 768px)" in CSS and "white-space: nowrap" in CSS
    assert "min-height: 152px" in CSS  # equal-height KPI cards
