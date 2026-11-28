"""Global filters shown in the sidebar and applied to every analysis page.

Filters: date range, products, and region / category / store when those
columns were mapped. Widget keys include a hash of the processed-data
signature, so loading a new dataset starts with fresh filters (old values could
fall outside the new date range or name products that no longer exist).
"""

from __future__ import annotations

import hashlib

import pandas as pd
import streamlit as st

from demandsense.processing.filters import apply_filters, describe_filters
from ui import state as S

FILTER_SIG = "filter_signature"
OPTIONAL = (("region", "Country / region"), ("category", "Category"), ("store", "Store"))


def _suffix() -> str:
    return hashlib.md5(repr(st.session_state.get(S.PROCESSED_SIG)).encode()).hexdigest()[:8]


def _key(name: str) -> str:
    return f"flt_{name}_{_suffix()}"


def _reset() -> None:
    for name in ("dates", "products", *(c for c, _ in OPTIONAL)):
        st.session_state.pop(_key(name), None)


def render_sidebar_filters() -> None:
    if not S.has_dataset():
        st.session_state[FILTER_SIG] = None
        return
    df = st.session_state[S.PROCESSED_DF]
    dmin, dmax = df["date"].min().date(), df["date"].max().date()
    with st.sidebar.expander("Filters", expanded=False, icon=":material/filter_alt:"):
        st.date_input("Date range", (dmin, dmax), min_value=dmin, max_value=dmax, key=_key("dates"))
        for col, label in OPTIONAL:
            if col in df.columns:
                st.multiselect(label, sorted(df[col].astype(str).unique()), key=_key(col), placeholder="All")
        names = {}
        if "product_name" in df.columns:
            names = df.groupby("product_id", observed=True)["product_name"].first().astype(str).to_dict()
            names = {str(k): v for k, v in names.items()}
        st.multiselect(
            "Products",
            sorted(df["product_id"].astype(str).unique()),
            key=_key("products"),
            placeholder="All",
            format_func=lambda p: f"{p} · {names[p]}" if names.get(p) else p,
        )
        st.button("Reset filters", on_click=_reset, icon=":material/restart_alt:")
    st.session_state[FILTER_SIG] = current_filters()


def current_filters() -> dict:
    """Active filters as plain values (empty selections mean 'all')."""
    if not S.has_dataset():
        return {}
    df = st.session_state[S.PROCESSED_DF]
    dates = st.session_state.get(_key("dates"))
    out: dict = {}
    narrowed = (
        isinstance(dates, (tuple, list))
        and len(dates) == 2
        and (dates[0] > df["date"].min().date() or dates[1] < df["date"].max().date())
    )
    if narrowed:
        out["dates"] = (dates[0], dates[1])
    for name in ("products", *(c for c, _ in OPTIONAL)):
        chosen = st.session_state.get(_key(name)) or []
        if chosen:
            out[name] = tuple(chosen)
    return out


def filtered_data() -> pd.DataFrame:
    """Processed data with the sidebar filters applied. Stops the page if nothing matches."""
    from ui.memo import memo  # local import: memo imports this module

    df = st.session_state[S.PROCESSED_DF]
    filters = current_filters()
    if not filters:
        return df
    out = memo("global_filter", lambda _f: apply_filters(df, filters), repr(sorted(filters.items())))
    if out.empty:
        st.warning(
            "No data matches the sidebar filters. Widen or reset them.", icon=":material/filter_alt_off:"
        )
        st.stop()
    return out


def data_signature() -> tuple:
    """Identifies the processed dataset plus the active filters (for results stored across pages)."""
    return (st.session_state.get(S.PROCESSED_SIG), repr(sorted(current_filters().items())))


def filter_caption() -> None:
    """Small notice under a page header when filters are active."""
    filters = current_filters()
    if filters:
        st.caption(f":material/filter_alt: Filtered: {describe_filters(filters)} — change in the sidebar.")
