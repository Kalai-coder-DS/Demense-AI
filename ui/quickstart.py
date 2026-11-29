"""One-click demo: load and process the bundled sample with the Data page's default choices.

Used by the empty states so a first-time visitor (for example on the hosted demo) sees
real results without uploading a file. It runs exactly the same pipeline as the Data page
(load → suggested mapping → validation → cleaning with the recommended options) and stores
the same session signatures, so the Data page shows the identical processed state.
"""

from __future__ import annotations

import streamlit as st

from demandsense.config import SAMPLE_FILE
from demandsense.exceptions import DemandSenseError
from demandsense.ingestion.loader import read_path
from demandsense.ingestion.schema_mapping import suggest_mapping, validate_mapping
from demandsense.processing.aggregation import aggregate_demand
from demandsense.processing.cleaning import CleaningOptions, clean
from demandsense.processing.standardize import standardize
from demandsense.schema import ROLES
from demandsense.validation.checks import validate
from ui import state as S

DEFAULT_DATE_MODE = "auto"  # first option of the Data page's "Date format" radio


def sample_available() -> bool:
    return SAMPLE_FILE.is_file()


def load_sample() -> None:
    """Run the full pipeline on the sample and store every stage in session state."""
    loaded = read_path(SAMPLE_FILE)
    dataset_id = "sample:" + str(SAMPLE_FILE.stat().st_mtime)
    raw = loaded.df
    suggested = suggest_mapping(raw.columns)
    mapping = validate_mapping({r.key: suggested.get(r.key, "") for r in ROLES}, raw.columns)
    std = standardize(raw, mapping, DEFAULT_DATE_MODE)
    report = validate(raw, std)
    if not report.can_process:
        raise DemandSenseError("The sample dataset did not pass validation.")
    opts = CleaningOptions(
        drop_exact_duplicates=True,
        negative_quantities="exclude",
        derive_sales_amount="unit_price" in mapping and "sales_amount" not in mapping,
    )
    result = clean(std, opts)
    aggregate_demand(result.data, "W")  # same reconciliation check as the Data page

    S.reset_from("load")
    st.session_state[S.LOADED] = loaded
    st.session_state[S.DATASET_ID] = dataset_id
    st.session_state[S.DATASET_NAME] = loaded.name
    std_sig = (dataset_id, tuple(sorted(mapping.items())), DEFAULT_DATE_MODE)
    st.session_state[S.STD] = std
    st.session_state[S.REPORT] = report
    st.session_state[S.COLUMN_MAPPING] = mapping
    st.session_state[S.STD_SIG] = std_sig
    st.session_state[S.CLEAN_RESULT] = result
    st.session_state[S.PROCESSED_DF] = result.data
    st.session_state[S.PROCESSED_SIG] = (std_sig, opts)


def sample_button(key: str) -> None:
    """'Try it with sample data' button; loads, processes and reruns the current page."""
    if not sample_available():
        return
    if st.button("Try it with sample data", type="primary", icon=":material/bolt:", key=key):
        try:
            with st.spinner("Loading and processing the sample (Online Retail II, 50 products)…"):
                load_sample()
        except DemandSenseError as exc:
            st.error(str(exc), icon=":material/error:")
            return
        st.rerun()
