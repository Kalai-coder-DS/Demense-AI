"""Data management page: load -> preview -> map columns -> validate -> clean -> explore.

UI only. Every calculation is done by the demandsense package.
"""

from __future__ import annotations

import hashlib

import pandas as pd
import streamlit as st

from demandsense.config import PALETTE as P
from demandsense.config import SAMPLE_FILE
from demandsense.exceptions import DemandSenseError
from demandsense.ingestion.loader import LARGE_EXCEL_MB, LoadedData, excel_sheet_names, read_file, read_path
from demandsense.ingestion.schema_mapping import suggest_mapping, validate_mapping
from demandsense.processing.aggregation import FREQ_LABELS, aggregate_demand, filter_data
from demandsense.processing.cleaning import CleaningOptions, clean
from demandsense.processing.standardize import standardize
from demandsense.schema import ROLES
from demandsense.utils.formatting import compact_number, percent
from demandsense.validation.checks import validate
from demandsense.validation.profile import profile_columns, summarize
from ui import html
from ui import state as S
from ui.components import chart_card, kpi_row, next_steps, page_header, table
from ui.frames import arrow_safe
from ui.pages_registry import get_page

NOT_MAPPED = "— not mapped —"
SEVERITY_PILL = {"error": ("Error", "risk"), "warning": ("Warning", "warn"), "info": ("Info", "info")}
DATE_MODE_LABELS = {
    "auto": "Detect automatically",
    "dayfirst": "Day first (DD/MM/YYYY)",
    "monthfirst": "Month first (MM/DD/YYYY)",
}

page = get_page("views/data_management.py")
page_header(page)


# ---------------------------------------------------------------- helpers
@st.cache_data(show_spinner=False, max_entries=3)
def _load_bytes(content: bytes, name: str, sheet: str | int) -> LoadedData:
    return read_file(content, name, sheet)


@st.cache_data(show_spinner=False, max_entries=3)
def _sheets(content: bytes) -> list[str]:
    return excel_sheet_names(content)


def _set_loaded(loaded: LoadedData, dataset_id: str) -> None:
    if st.session_state[S.DATASET_ID] != dataset_id:
        S.reset_from("load")
        st.session_state[S.LOADED] = loaded
        st.session_state[S.DATASET_ID] = dataset_id
        st.session_state[S.DATASET_NAME] = loaded.name


def _show_error(exc: Exception) -> None:
    st.error(str(exc), icon=":material/error:")


# ---------------------------------------------------------------- 1. load
with chart_card("1 · Load data", "Upload your sales history or use the bundled sample."):
    source = st.radio(
        "Source", ["Upload a file", "Sample dataset"], horizontal=True, label_visibility="collapsed"
    )
    if source == "Upload a file":
        upload = st.file_uploader("CSV or Excel (.xlsx)", type=["csv", "xlsx"])
        if upload is not None:
            content = upload.getvalue()
            sheet: str | int = 0
            try:
                if upload.name.lower().endswith(".xlsx"):
                    sheet = st.selectbox("Sheet", _sheets(content))
                    size_mb = len(content) / 1024**2
                    if size_mb > LARGE_EXCEL_MB:
                        st.caption(
                            f"Large Excel file ({size_mb:.0f} MB): reading may take a minute. "
                            "CSV loads faster, and only the selected sheet is read."
                        )
                with st.spinner(f"Reading {upload.name}…"):
                    loaded = _load_bytes(content, upload.name, sheet)
                _set_loaded(loaded, hashlib.md5(content + str(sheet).encode()).hexdigest())
            except DemandSenseError as exc:
                _show_error(exc)
    elif SAMPLE_FILE.is_file():
        st.markdown(
            "**UCI Online Retail II** (subset of popular products) · real transactions from a UK online "
            "retailer, Dec 2009 – Dec 2011 · licence CC BY 4.0. "
            "[Source](https://archive.ics.uci.edu/dataset/502/online+retail+ii)"
        )
        if st.button("Load sample dataset", type="primary", icon=":material/download:"):
            try:
                with st.spinner("Reading sample…"):
                    loaded = read_path(SAMPLE_FILE)
                _set_loaded(loaded, "sample:" + str(SAMPLE_FILE.stat().st_mtime))
            except DemandSenseError as exc:
                _show_error(exc)
    else:
        st.info(
            "The sample file has not been created yet. Download Online Retail II from the UCI repository, "
            "save `online_retail_II.xlsx` in `data/raw/`, then run:\n\n"
            "`python scripts/make_sample.py`\n\n"
            "See the README section *Sample dataset* for step-by-step help."
        )

loaded: LoadedData | None = st.session_state[S.LOADED]
if loaded is None:
    st.stop()
raw = loaded.df
dataset_id = st.session_state[S.DATASET_ID]

# ---------------------------------------------------------------- 2. preview
st.write("")
summary = summarize(raw)
kpi_row(
    [
        dict(label="Rows", value=f"{summary.rows:,}", icon="layers", color=P.primary),
        dict(label="Columns", value=str(summary.columns), icon="database", color=P.accent),
        dict(
            label="Missing cells",
            value=percent(summary.missing_pct),
            icon="alert",
            color=P.warning,
            comparison=f"{summary.missing_cells:,} empty cells",
        ),
        dict(
            label="Duplicate rows",
            value=f"{summary.duplicate_rows:,}",
            icon="file",
            color=P.slate,
            comparison="identical in every column",
        ),
    ]
)
st.write("")
with chart_card("2 · Preview", f"{loaded.name} · " + " · ".join(loaded.notes)):
    tab_rows, tab_cols = st.tabs(["First 100 rows", "Columns & types"])
    with tab_rows:
        st.dataframe(arrow_safe(raw.head(100)), hide_index=True)
    with tab_cols:
        prof = profile_columns(raw)
        prof["Missing %"] = prof["Missing %"].map(percent)
        st.dataframe(prof, hide_index=True)

# ---------------------------------------------------------------- 3. mapping
st.write("")
with chart_card("3 · Map columns", "Tell DemandSense which column holds what. Required fields are marked *."):
    suggested = suggest_mapping(raw.columns)
    options = [NOT_MAPPED, *raw.columns]
    chosen: dict[str, str] = {}
    req_col, opt_col = st.columns([1, 2], gap="large")
    with req_col:
        st.markdown("**Required**")
        for role in (r for r in ROLES if r.required):
            default = suggested.get(role.key)
            pick = st.selectbox(
                f"{role.label} *",
                options,
                help=role.description,
                index=options.index(default) if default in options else 0,
                key=f"map_{role.key}_{dataset_id}",
            )
            chosen[role.key] = "" if pick == NOT_MAPPED else pick
        date_mode = st.radio(
            "Date format",
            list(DATE_MODE_LABELS),
            format_func=DATE_MODE_LABELS.get,
            key=f"datemode_{dataset_id}",
        )
    with opt_col:
        st.markdown("**Optional** · unlocks revenue, category, location and inventory features")
        grid = st.columns(2)
        for i, role in enumerate(r for r in ROLES if not r.required):
            default = suggested.get(role.key)
            with grid[i % 2]:
                pick = st.selectbox(
                    role.label,
                    options,
                    help=role.description,
                    index=options.index(default) if default in options else 0,
                    key=f"map_{role.key}_{dataset_id}",
                )
            chosen[role.key] = "" if pick == NOT_MAPPED else pick

try:
    mapping = validate_mapping(chosen, raw.columns)
except DemandSenseError as exc:
    _show_error(exc)
    st.stop()

std_sig = (dataset_id, tuple(sorted(mapping.items())), date_mode)
if st.session_state[S.STD_SIG] != std_sig:
    S.reset_from("map")
    with st.spinner("Checking data quality…"):
        std = standardize(raw, mapping, date_mode)
        st.session_state[S.STD] = std
        st.session_state[S.REPORT] = validate(raw, std)
        st.session_state[S.COLUMN_MAPPING] = mapping
        st.session_state[S.STD_SIG] = std_sig
std = st.session_state[S.STD]
report = st.session_state[S.REPORT]

# ---------------------------------------------------------------- 4. report
st.write("")
start, end = report.date_range or (None, None)
usable_share = report.usable_rows / max(report.total_rows, 1)
kpi_row(
    [
        dict(
            label="Usable rows",
            value=f"{report.usable_rows:,}",
            icon="check",
            color=P.primary,
            comparison=f"of {report.total_rows:,} ({percent(usable_share)})",
        ),
        dict(label="Products", value=f"{report.n_products:,}", icon="box", color=P.slate),
        dict(
            label="Date range",
            value=f"{(end - start).days + 1:,} days" if start is not None else "—",
            icon="calendar",
            color=P.accent,
            comparison=f"{start:%d %b %Y} – {end:%d %b %Y}" if start is not None else "",
        ),
        dict(
            label="Issues found",
            value=str(len(report.issues)),
            icon="alert",
            color=P.warning,
            comparison=f"{report.count('error')} errors · {report.count('warning')} warnings · "
            f"{report.count('info')} info",
        ),
    ]
)
st.write("")
with chart_card(
    "4 · Data quality report", "Reviewed before anything is changed. Nothing is deleted silently."
):
    if not report.issues:
        st.success("No data-quality issues found.", icon=":material/check_circle:")
    else:
        rows = []
        for issue in report.issues:
            label, kind = SEVERITY_PILL[issue.severity]
            rows.append(
                [
                    html.status_pill(label, kind),
                    issue.title,
                    f"{issue.count:,}",
                    issue.detail,
                    ", ".join(issue.examples[:3]) or "—",
                ]
            )
        table(
            ["Severity", "Check", "Rows", "What it means", "Examples"],
            rows,
            numeric=["Rows"],
            raw_html=["Severity"],
        )
    st.caption(f"Dates read as: {std.date_mode_used}.")

if not report.can_process:
    st.stop()

# ---------------------------------------------------------------- 5. clean
st.write("")
with chart_card("5 · Clean & process", "Choose how to treat the issues above, then process."):
    f = std.flags
    c1, c2 = st.columns(2, gap="large")
    with c1:
        drop_dupes = st.checkbox(
            f"Drop exact duplicate rows ({int(f['exact_duplicate'].sum()):,})", value=True
        )
        derive = True
        if "unit_price" in mapping and "sales_amount" not in mapping:
            derive = st.checkbox("Derive sales amount = quantity × unit price", value=True)
    with c2:
        neg = st.radio(
            f"Negative quantities ({int(f['quantity_negative'].sum()):,} rows)",
            ["exclude", "keep"],
            format_func={
                "exclude": "Exclude — forecast gross demand (recommended)",
                "keep": "Keep — net off returns against sales",
            }.get,
        )
    st.caption(
        "Rows with no valid date, product or quantity are always excluded, because they cannot be used."
    )
    opts = CleaningOptions(
        drop_exact_duplicates=drop_dupes, negative_quantities=neg, derive_sales_amount=derive
    )
    proc_sig = (std_sig, opts)
    if st.session_state[S.PROCESSED_SIG] not in (None, proc_sig):
        st.warning("Options or mapping changed since the last run. Process again to update.")
    if st.button("Process data", type="primary", icon=":material/play_arrow:"):
        try:
            with st.spinner("Cleaning and aggregating…"):
                result = clean(std, opts)
                aggregate_demand(result.data, "W")  # sanity check: raises if units do not reconcile
            st.session_state[S.CLEAN_RESULT] = result
            st.session_state[S.PROCESSED_DF] = result.data
            st.session_state[S.PROCESSED_SIG] = proc_sig
            st.toast("Data processed", icon=":material/check_circle:")
        except DemandSenseError as exc:
            _show_error(exc)

result = st.session_state[S.CLEAN_RESULT]
if result is None or st.session_state[S.PROCESSED_SIG] != proc_sig:
    st.stop()

# ---------------------------------------------------------------- results
st.write("")
st.success("Data processed. Every analysis page now uses this dataset.", icon=":material/check_circle:")
next_steps()
st.write("")
removed_rows = result.raw_rows - result.final_rows
kpi_row(
    [
        dict(
            label="Rows kept",
            value=f"{result.final_rows:,}",
            icon="check",
            color=P.primary,
            comparison=f"{removed_rows:,} removed of {result.raw_rows:,}",
        ),
        dict(
            label="Units kept",
            value=compact_number(result.final_units),
            icon="units",
            color=P.slate,
            comparison=f"raw total {compact_number(result.raw_units)}",
        ),
        dict(
            label="Reconciliation",
            value="Balanced" if result.reconciles() else "Mismatch",
            icon="activity",
            color=P.accent,
            comparison="raw units − removed = kept",
        ),
    ]
)
st.write("")
with chart_card("Cleaning log", "Every step applied, in order."):
    table(
        ["Step", "Rows removed", "Units removed", "Reason"],
        [[e.step, f"{e.rows_removed:,}", f"{e.units_removed:,.0f}", e.reason] for e in result.log],
        numeric=["Rows removed", "Units removed"],
    )

# ---------------------------------------------------------------- 6. explore processed data
st.write("")
data = result.data
with chart_card("6 · Filter & aggregate", "Check the processed data at the planning level you need."):
    dmin, dmax = data["date"].min().date(), data["date"].max().date()
    fc1, fc2, fc3 = st.columns([2, 3, 1.4])
    with fc1:
        picked = st.date_input("Date range", (dmin, dmax), min_value=dmin, max_value=dmax)
    with fc2:
        products = st.multiselect("Products (empty = all)", sorted(data["product_id"].astype(str).unique()))
    with fc3:
        freq = st.selectbox("Aggregate", list(FREQ_LABELS), index=1, format_func=FREQ_LABELS.get)
    extra = {}
    if "category" in data.columns or "store" in data.columns:
        ec = st.columns(2)
        if "category" in data.columns:
            extra["categories"] = ec[0].multiselect(
                "Categories", sorted(data["category"].astype(str).unique())
            )
        if "store" in data.columns:
            extra["stores"] = ec[1].multiselect("Stores", sorted(data["store"].astype(str).unique()))

    start_d, end_d = picked if isinstance(picked, tuple) and len(picked) == 2 else (dmin, dmax)
    view = filter_data(data, pd.Timestamp(start_d), pd.Timestamp(end_d), products, **extra)
    if view.empty:
        st.info("No rows match these filters.")
    else:
        agg = aggregate_demand(view, freq, by=["product_id"])
        st.caption(
            f"{len(view):,} rows · {view['product_id'].nunique():,} products · "
            f"{compact_number(view['quantity'].sum())} units · {len(agg):,} product-periods"
        )
        st.dataframe(
            agg.rename(
                columns={
                    "period": "Period start",
                    "product_id": "Product",
                    "quantity": "Units",
                    "sales_amount": "Sales",
                    "records": "Rows",
                }
            ),
            hide_index=True,
        )
