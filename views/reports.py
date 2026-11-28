"""Reports: a PDF summary and CSV exports, all built from the current (filtered) results."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from demandsense.analysis import eda
from demandsense.analysis.demand_class import product_patterns
from demandsense.processing.aggregation import aggregate_demand
from demandsense.processing.filters import describe_filters
from demandsense.reporting import report_data as R
from demandsense.reporting.csv_export import to_csv_bytes
from demandsense.reporting.pdf_report import render_pdf
from ui import html
from ui import state as S
from ui.components import chart_card, page_header
from ui.filters import current_filters, data_signature, filter_caption, filtered_data
from ui.memo import memo
from ui.pages_registry import get_page

page = get_page("views/reports.py")
page_header(page)

if not S.has_dataset():
    st.info("Load and process a dataset on the Data page first.")
    st.page_link("views/data_management.py", label="Go to Data", icon=":material/arrow_forward:")
    st.stop()

filter_caption()
df = filtered_data()
sig = data_signature()
name = st.session_state.get(S.DATASET_NAME) or "dataset"
report = st.session_state.get(S.REPORT)
clean_result = st.session_state.get(S.CLEAN_RESULT)
mapping = st.session_state.get(S.COLUMN_MAPPING)
fstate = st.session_state.get(S.FORECAST_STATE)
fstate = fstate if fstate and fstate.get("sig") == sig else None
inv = st.session_state.get("inventory_results")
inv_ok = bool(inv and inv["sig"][0] == sig)

patterns = memo("patterns_W", product_patterns, df, "W")

# ---------------------------------------------------------------- availability
SECTIONS = [
    ("dataset", "Dataset summary", True, ""),
    (
        "quality",
        "Data quality and cleaning log",
        report is not None or clean_result is not None,
        "Process the data on the Data page",
    ),
    ("trends", "Historical demand", True, ""),
    ("forecast", "Forecast and model evaluation", fstate is not None, "Run a forecast on the Forecast page"),
    ("products", "Product insights", True, ""),
    ("inventory", "Inventory recommendations", inv_ok, "Calculate the plan on Inventory → All products"),
]

with chart_card("PDF report", "Choose the sections. Only sections with real results can be included."):
    chosen = {}
    cols = st.columns(3)
    for i, (key, label, available, how) in enumerate(SECTIONS):
        with cols[i % 3]:
            chosen[key] = st.checkbox(
                label,
                value=available,
                disabled=not available,
                key=f"rep_{key}",
                help=None if available else f"Not available yet: {how}.",
            )
            if not available:
                st.caption(f"↳ {how}")
    if st.button("Build PDF report", type="primary", icon=":material/picture_as_pdf:"):
        with st.spinner("Building report…"):
            weekly, _ = eda.drop_incomplete_last(eda.total_demand(df, "W"), df["date"].max(), "W")
            sections = [
                R.dataset_section(df, name, mapping) if chosen["dataset"] else None,
                R.quality_section(report, clean_result) if chosen["quality"] else None,
                R.trends_section(eda.compute_kpis(df), weekly, eda.breakdown(df, "product_id"))
                if chosen["trends"]
                else None,
                R.forecast_section(fstate) if chosen["forecast"] else None,
                R.evaluation_section(fstate) if chosen["forecast"] else None,
                R.products_section(patterns) if chosen["products"] else None,
                R.inventory_section(inv["rows"], inv["sig"][1]) if chosen["inventory"] else None,
            ]
            content = R.build_report(name, describe_filters(current_filters()), sections)
            st.session_state["report_pdf"] = {
                "sig": (sig, tuple(sorted(chosen.items()))),
                "bytes": render_pdf(content),
                "sections": len(content.sections),
            }
    built = st.session_state.get("report_pdf")
    if built and built["sig"][0] == sig:
        stale = built["sig"][1] != tuple(sorted(chosen.items()))
        st.download_button(
            f"Download PDF ({built['sections']} sections, {len(built['bytes']) // 1024} KB)",
            built["bytes"],
            file_name="demandsense_report.pdf",
            mime="application/pdf",
            icon=":material/download:",
        )
        if stale:
            st.caption("Section choice changed since this PDF was built; press Build again to update it.")

# ---------------------------------------------------------------- CSV exports
st.write("")
with chart_card("CSV exports", "Spreadsheet-safe (formula injection neutralised), UTF-8 for Excel."):
    exports = [
        ("Cleaned data", "Processed rows (filtered)", lambda: df, True),
        ("Weekly demand by product", "Units per product per week", lambda: aggregate_demand(df, "W"), True),
        ("Product patterns", "Trend, CV, ADI/CV², demand class", lambda: patterns, True),
        (
            "Validation findings",
            "Data-quality checks",
            lambda: (
                pd.DataFrame([vars(i) | {"examples": ", ".join(i.examples)} for i in report.issues])
                if report
                else None
            ),
            report is not None,
        ),
        (
            "Cleaning log",
            "Every cleaning step",
            lambda: clean_result.log_frame() if clean_result else None,
            clean_result is not None,
        ),
        (
            "Forecast",
            "Latest forecast values",
            lambda: (
                fstate["run"]
                .forecast.mean.rename("forecast")
                .reset_index()
                .rename(columns={"index": "period_start"})
                if fstate
                else None
            ),
            fstate is not None,
        ),
        (
            "Model leaderboard",
            "Backtest metrics",
            lambda: fstate["run"].leaderboard() if fstate else None,
            fstate is not None,
        ),
        (
            "Inventory plan",
            "Reorder points and status",
            lambda: pd.DataFrame(inv["rows"]).drop(columns=["kind"], errors="ignore") if inv_ok else None,
            inv_ok,
        ),
    ]
    cols = st.columns(2, gap="medium")
    for i, (title, desc, make, available) in enumerate(exports):
        with cols[i % 2]:
            if available:
                data = memo(f"csv_{title}", lambda _t, f=make: to_csv_bytes(f()), title)
                st.download_button(
                    f"{title} · {desc}",
                    data,
                    file_name=f"{title.lower().replace(' ', '_')}.csv",
                    mime="text/csv",
                    icon=":material/download:",
                    key=f"dl_{i}",
                )
            else:
                st.markdown(
                    f"{html.status_pill('Not available', 'neutral')} {title}: {desc}", unsafe_allow_html=True
                )
