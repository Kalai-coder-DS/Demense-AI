"""Product demand intelligence: one product in depth, or several side by side."""

from __future__ import annotations

import streamlit as st

from demandsense.analysis import eda
from demandsense.analysis.product_insights import (
    compare_products,
    insights,
    product_profile,
    variability_label,
)
from demandsense.config import PALETTE as P
from demandsense.exceptions import DemandSenseError
from demandsense.forecasting.engine import DEFAULT_MODELS, run_forecast
from demandsense.utils.formatting import compact_number, percent
from ui import charts, html
from ui import state as S
from ui.components import chart_card, kpi_row, page_header, table
from ui.filters import filter_caption, filtered_data
from ui.memo import memo
from ui.pages_registry import get_page

page = get_page("views/products.py")
page_header(page)

if not S.has_dataset():
    st.info("Load and process a dataset on the Data page first.")
    st.page_link("views/data_management.py", label="Go to Data", icon=":material/arrow_forward:")
    st.stop()

filter_caption()
df = filtered_data()
volume = memo("product_volume", lambda d: eda.breakdown(d, "product_id"), df)
names = dict(zip(volume["group"], volume["name"], strict=True)) if "name" in volume.columns else {}
label = lambda p: f"{p} · {names[p]}" if names.get(p) else p  # noqa: E731

tab_one, tab_compare = st.tabs(["Product profile", "Compare products"])

# ================================================================ single product
with tab_one:
    product = st.selectbox("Product (largest first)", volume["group"].tolist(), format_func=label)
    prof = memo("product_profile", product_profile, df, product)

    forecast_change, run = None, None
    try:
        run = memo(
            "forecast_run",
            lambda _s: run_forecast(df, product, "W", 12, DEFAULT_MODELS),
            (product, "W", 12, None, DEFAULT_MODELS),
        )
        last12 = float(run.series.y.iloc[-12:].sum())
        forecast_change = (float(run.forecast.mean.sum()) - last12) / last12 if last12 > 0 else None
    except DemandSenseError:
        pass

    kpi_row(
        [
            dict(
                label="Units sold",
                value=compact_number(prof.units),
                icon="units",
                color=P.lavender,
                comparison=f"{percent(prof.share)} of all units",
                spark=prof.weekly.iloc[-12:].tolist(),
            ),
            dict(
                label="Trend",
                value=prof.trend,
                icon="trend",
                color=P.sage
                if prof.trend == "Increasing"
                else P.terracotta
                if prof.trend == "Decreasing"
                else P.teal,
                change=prof.recent_change,
                comparison="last 12 weeks vs previous 12",
            ),
            dict(
                label="Variability",
                value=f"{prof.cv:.2f}" if prof.cv is not None else "—",
                icon="layers",
                color=P.amber,
                comparison=f"CV · {variability_label(prof.cv).lower()}",
            ),
            dict(
                label="Demand pattern",
                value=prof.pattern,
                icon="activity",
                color=P.teal,
                comparison=f"{percent(prof.zero_share)} of weeks without sales",
            ),
        ]
    )
    st.write("")

    left, right = st.columns([1.6, 1], gap="medium")
    with (
        left,
        chart_card(
            "Weekly demand and 12-week forecast",
            "Forecast: combination of naive, moving average and ETS (see Forecast page).",
        ),
    ):
        if run is not None:
            hist = run.series.y.iloc[-104:]
            st.plotly_chart(charts.forecast_chart(hist, run.forecast), config=charts.PLOTLY_CONFIG)
        else:
            st.plotly_chart(
                charts.trend_chart(prof.weekly, eda.moving_average(prof.weekly, 4), "4-week average"),
                config=charts.PLOTLY_CONFIG,
            )
            st.caption("Not enough history for a backtested forecast; showing history only.")
    with right, chart_card("Insights", "Generated from this product's numbers."):
        for kind, sentence in insights(prof, forecast_change):
            pill = {
                "good": "Positive",
                "risk": "Attention",
                "warn": "Caution",
                "info": "Note",
                "neutral": "Info",
            }[kind]
            st.markdown(f"{html.status_pill(pill, kind)} {sentence}", unsafe_allow_html=True)
        st.caption(
            f"First sale {prof.first_sale:%d %b %Y} · last sale {prof.last_sale:%d %b %Y} · "
            f"{len(prof.weekly)} complete weeks"
        )

    st.write("")
    with chart_card(
        "Seasonality by month", "Average month indexed to this product's overall monthly average."
    ):
        if prof.month_index:
            labels = list(prof.month_index)
            st.plotly_chart(
                charts.profile_bars(
                    labels,
                    [v * 100 for v in prof.month_index.values()],
                    y_title="Index (average month = 100)",
                ),
                config=charts.PLOTLY_CONFIG,
            )
        else:
            st.info("Needs at least 24 complete months of history to show a monthly pattern.")

# ================================================================ comparison
with tab_compare:
    default = volume["group"].head(3).tolist()
    chosen = st.multiselect(
        "Products to compare (2–4)",
        volume["group"].tolist(),
        default=default,
        max_selections=4,
        format_func=label,
    )
    if len(chosen) < 2:
        st.info("Select at least two products.")
    else:
        normalise = st.toggle("Index each product to its own average (compare shape, not size)", value=False)
        summary, weekly = memo("compare", lambda _p: compare_products(df, list(_p)), tuple(chosen))
        with chart_card(
            "Weekly demand", "Indexed view: 100 = the product's average week." if normalise else None
        ):
            st.plotly_chart(charts.compare_lines(weekly, normalise), config=charts.PLOTLY_CONFIG)
        st.write("")
        trend_kind = {"Increasing": "good", "Decreasing": "risk", "Stable": "neutral"}
        rows = []
        for r in summary.to_dict("records"):
            rows.append(
                [
                    r["product_id"],
                    (r["name"] or "")[:30],
                    compact_number(r["units"]),
                    percent(r["share"]),
                    compact_number(r["mean_weekly"]),
                    f"{r['cv']:.2f}" if r["cv"] is not None else "—",
                    r["pattern"],
                    html.status_pill(r["trend"], trend_kind.get(r["trend"], "neutral")),
                    percent(r["recent_change"], signed=True) if r["recent_change"] is not None else "—",
                    r["best_month"] or "—",
                ]
            )
        with chart_card("Side by side"):
            table(
                [
                    "Product",
                    "Name",
                    "Units",
                    "Share",
                    "Avg / week",
                    "CV",
                    "Pattern",
                    "Trend",
                    "Last 12 wks",
                    "Peak month",
                ],
                rows,
                numeric=["Units", "Share", "Avg / week", "CV", "Last 12 wks"],
                raw_html=["Trend"],
            )
            st.caption("Last 12 wks = change vs the 12 weeks before. Peak month needs 2 years of history.")
