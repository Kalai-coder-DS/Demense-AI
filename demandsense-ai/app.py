"""DemandSense AI — Streamlit entry point.

Run with:  streamlit run app.py

This file only wires things together: page config, theme, shared state and
navigation. Each page lives in views/ and all logic lives in demandsense/.
"""

from __future__ import annotations

import streamlit as st

from demandsense.config import APP_NAME
from ui.components import sidebar_status
from ui.errors import is_streamlit_control, show_unexpected_error
from ui.filters import render_sidebar_filters
from ui.pages_registry import PAGES
from ui.state import init_state
from ui.theme import apply_theme

st.set_page_config(page_title=APP_NAME, page_icon=":material/insights:", layout="wide")

apply_theme()
init_state()

# Group pages by section, preserving registry order.
sections: dict[str, list] = {}
for i, spec in enumerate(PAGES):
    sections.setdefault(spec.section, []).append(
        st.Page(spec.file, title=spec.title, icon=spec.icon, default=(i == 0))
    )

navigation = st.navigation(sections)
render_sidebar_filters()
sidebar_status()
try:
    navigation.run()
except Exception as exc:  # friendly message instead of a raw traceback
    if is_streamlit_control(exc):
        raise
    show_unexpected_error(exc)
