"""Streamlit wrappers around the design-system builders in ui/html.py."""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import contextmanager
from html import escape

import streamlit as st

from demandsense import __version__
from demandsense.config import APP_NAME
from demandsense.config import PALETTE as P
from ui import html
from ui.pages_registry import PageSpec
from ui.state import DATASET_NAME, has_dataset


def _render(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def page_header(page: PageSpec) -> None:
    """Section eyebrow, page title and one-line summary."""
    _render(f'<div class="ds-eyebrow">{escape(page.section)}</div>')
    st.title(page.title, anchor=False)  # no link icon next to page titles
    _render(f'<div class="ds-subtitle">{escape(page.summary)}</div>')


def kpi_row(cards: Sequence[dict]) -> None:
    """Render KPI cards side by side. Each dict holds html.kpi_card kwargs."""
    if not cards:
        return
    for col, kwargs in zip(st.columns(len(cards), gap="medium"), cards, strict=True):
        with col:
            _render(html.kpi_card(**kwargs))


def info_card(title: str, body: str, icon: str | None = None, color: str = P.sage) -> None:
    _render(html.info_card(title, body, icon, color))


def ranked_bars(items: Sequence[tuple[str, float]], color: str = P.lavender, **kwargs) -> None:
    _render(html.ranked_bars(items, color, **kwargs))


def table(columns, rows, numeric=(), raw_html=()) -> None:
    _render(html.html_table(columns, rows, numeric, raw_html))


@contextmanager
def chart_card(title: str, subtitle: str | None = None):
    """White rounded card with a title; put a chart or table inside the `with` block."""
    with st.container(border=True):
        _render(f'<p class="ds-card-title">{escape(title)}</p>')
        if subtitle:
            _render(f'<p class="ds-card-body" style="margin-bottom:.4rem">{escape(subtitle)}</p>')
        yield


def phase_notice(page: PageSpec) -> None:
    """Honest status for a module that is not built yet: no fake controls."""
    _render(
        f'<div class="ds-notice"><strong>Built in Phase {page.phase}.</strong> '
        f"{escape(page.summary)}<br><small>This page shows no numbers until its "
        "logic is implemented and tested.</small></div>"
    )


def sidebar_status() -> None:
    """Dataset status and version, shown under the navigation."""
    with st.sidebar:
        st.divider()
        if has_dataset():
            name = escape(str(st.session_state.get(DATASET_NAME) or "Dataset"))
            dot, label = P.sage, f"Loaded: {name}"
        else:
            dot, label = P.amber, "No dataset loaded"
        _render(f'<div class="ds-status"><span class="ds-dot" style="background:{dot}"></span>{label}</div>')
        st.caption(f"{APP_NAME} v{__version__}")
