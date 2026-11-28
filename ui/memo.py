"""Per-session memo for expensive analysis results.

st.cache_data would hash the whole DataFrame on every rerun (slow for ~1M
rows). Instead, results are stored in session state under a key made of the
processed-data signature plus the arguments, and recomputed only when the
data or arguments change.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

import pandas as pd
import streamlit as st

from ui import state as S

T = TypeVar("T")
_STORE = "_analysis_memo"
_MAX_ITEMS = 64


def _key_part(value) -> str:
    # DataFrames are identified by the processed-data signature (plus explicit filter
    # arguments), never by their repr, which only shows a few rows and could collide.
    return "<frame>" if isinstance(value, (pd.DataFrame, pd.Series)) else repr(value)


def memo(name: str, fn: Callable[..., T], *args, **kwargs) -> T:
    """Call fn(*args, **kwargs) once per (name, processed data, non-frame args).

    Callers that pass a filtered frame must also pass the filter values as an
    argument so different filters get different keys.
    """
    store: dict = st.session_state.setdefault(_STORE, {})
    from ui.filters import current_filters  # local import: filters imports memo

    # Results depend on the processed dataset AND the live sidebar filters (read directly,
    # so correctness never depends on the order in which the app shell ran).
    sig = (st.session_state.get(S.PROCESSED_SIG), repr(sorted(current_filters().items())))
    key = (
        name,
        repr(sig),
        tuple(_key_part(a) for a in args),
        tuple((k, _key_part(v)) for k, v in sorted(kwargs.items())),
    )
    if key not in store:
        if len(store) >= _MAX_ITEMS:
            store.clear()
        store[key] = fn(*args, **kwargs)
    return store[key]
