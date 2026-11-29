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
from ui.state import DATASET_NAME, PROCESSED_DF, has_dataset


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


def info_card(title: str, body: str, icon: str | None = None, color: str = P.primary) -> None:
    _render(html.info_card(title, body, icon, color))


def ranked_bars(items: Sequence[tuple[str, float]], color: str = P.primary, **kwargs) -> None:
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


def require_dataset(action: str) -> None:
    """Consistent empty state: explain what is needed, link to the Data page, stop the page."""
    if has_dataset():
        return
    from ui.quickstart import sample_button  # local import avoids a cycle

    st.info(f"Load and process a dataset on the Data page to {action}.", icon=":material/database:")
    sample_button(f"sample_{action}")
    st.page_link("views/data_management.py", label="Go to Data", icon=":material/arrow_forward:")
    st.stop()


NEXT_STEPS = (
    ("views/explore.py", "Explore trends", ":material/query_stats:"),
    ("views/forecast.py", "Forecast a product", ":material/trending_up:"),
    ("views/inventory.py", "Plan inventory", ":material/warehouse:"),
    ("views/reports.py", "Download reports", ":material/description:"),
)


def next_steps(exclude: str = "") -> None:
    """Row of links to the main pages, so users always know where to go next."""
    steps = [s for s in NEXT_STEPS if s[0] != exclude]
    for col, (path, label, icon) in zip(st.columns(len(steps)), steps, strict=True):
        with col:
            st.page_link(path, label=label, icon=icon)


def sidebar_status() -> None:
    """Dataset status, size, date range, active filters and version, under the navigation."""
    from ui.filters import current_filters  # local import avoids a cycle

    with st.sidebar:
        st.divider()
        if has_dataset():
            df = st.session_state[PROCESSED_DF]
            name = escape(str(st.session_state.get(DATASET_NAME) or "Dataset"))
            n_filters = len(current_filters())
            detail = f"{len(df):,} rows · {df['date'].min():%b %Y} – {df['date'].max():%b %Y}" + (
                f" · {n_filters} filter{'s' if n_filters != 1 else ''} on" if n_filters else ""
            )
            _render(
                f'<div class="ds-status"><span class="ds-dot" style="background:{P.accent}"></span>'
                f"{name}<br><span style='margin-left:14px'>{escape(detail)}</span></div>"
            )
        else:
            _render(
                f'<div class="ds-status"><span class="ds-dot" style="background:{P.warning}"></span>'
                "No dataset loaded</div>"
            )
        st.caption(f"{APP_NAME} v{__version__}")
