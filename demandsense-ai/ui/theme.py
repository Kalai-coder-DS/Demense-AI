"""Applies the design system to the Streamlit app.

Base colours live in .streamlit/config.toml (Streamlit's native theme);
ui/styles.py adds what Streamlit has no setting for.
"""

from __future__ import annotations

import streamlit as st

from demandsense.config import PROJECT_ROOT
from ui.styles import CSS

LOGO = PROJECT_ROOT / "assets" / "logo.svg"
ICON = PROJECT_ROOT / "assets" / "icon.svg"


def apply_theme() -> None:
    """Inject CSS and place the logo at the top of the sidebar."""
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)
    st.logo(str(LOGO), icon_image=str(ICON), size="large")
