"""Session-state keys and helpers.

Streamlit reruns the whole script on every interaction; st.session_state is
how data survives between reruns. Named keys avoid typo bugs.

Pipeline stages and their keys (each stage is reset when an earlier one changes):
  load      -> LOADED, DATASET_ID, DATASET_NAME
  map       -> COLUMN_MAPPING, STD, STD_SIG, REPORT
  process   -> CLEAN_RESULT, PROCESSED_DF, PROCESSED_SIG, FORECAST_STATE, PORTFOLIO_STATE
"""

from __future__ import annotations

import streamlit as st

LOADED = "loaded"  # demandsense.ingestion.loader.LoadedData (raw, never modified)
DATASET_ID = "dataset_id"  # content hash of the loaded file
DATASET_NAME = "dataset_name"
COLUMN_MAPPING = "column_mapping"
STD = "std_frame"  # StandardFrame
STD_SIG = "std_signature"
REPORT = "validation_report"
CLEAN_RESULT = "clean_result"
PROCESSED_DF = "processed_df"
PROCESSED_SIG = "processed_signature"
FORECAST_STATE = "forecast_state"  # last forecast run, shared with the Evaluation page
PORTFOLIO_STATE = "portfolio_state"  # last all-products evaluation

_STAGES = {
    "load": (LOADED, DATASET_ID, DATASET_NAME),
    "map": (COLUMN_MAPPING, STD, STD_SIG, REPORT),
    "process": (CLEAN_RESULT, PROCESSED_DF, PROCESSED_SIG, FORECAST_STATE, PORTFOLIO_STATE),
}


def init_state() -> None:
    for keys in _STAGES.values():
        for key in keys:
            st.session_state.setdefault(key, None)


def reset_from(stage: str) -> None:
    """Clear `stage` and every later stage."""
    order = list(_STAGES)
    for name in order[order.index(stage) :]:
        for key in _STAGES[name]:
            st.session_state[key] = None


def has_dataset() -> bool:
    return st.session_state.get(PROCESSED_DF) is not None
