"""Friendly handling of unexpected errors on any page.

Streamlit controls page flow with its own exceptions (st.stop, st.rerun,
st.switch_page). Those must pass through untouched; anything else is shown as a
short message with the technical details tucked into an expander and logged.
"""

from __future__ import annotations

import traceback

from demandsense.logging_config import get_logger

log = get_logger("ui")


def is_streamlit_control(exc: BaseException) -> bool:
    """True for Streamlit's flow-control exceptions (stop / rerun / page switch)."""
    return type(exc).__module__.startswith("streamlit")


def show_unexpected_error(exc: Exception) -> None:
    import streamlit as st

    log.exception("Unhandled error while rendering a page")
    st.error(
        "Something went wrong on this page. Your data is unchanged. Try adjusting the inputs or filters, "
        "or reload the page. If it keeps happening, the details below help diagnose it.",
        icon=":material/error:",
    )
    with st.expander("Technical details"):
        st.code("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)), language="text")
