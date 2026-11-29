"""Executive overview: KPIs and key charts, all computed from the processed dataset."""

from __future__ import annotations

import streamlit as st

from demandsense.analysis import eda
from demandsense.analysis.demand_class import attention_list, product_patterns
from demandsense.config import PALETTE as P
from demandsense.utils.formatting import compact_number, percent
from ui import charts, html
from ui import state as S
from ui.components import chart_card, info_card, kpi_row, next_steps, page_header, ranked_bars, table
from ui.filters import filter_caption, filtered_data
from ui.memo import memo
from ui.pages_registry import get_page
from ui.quickstart import sample_button

page = get_page("views/overview.py")
page_header(page)

if not S.has_dataset():
    st.info("No dataset loaded yet. KPIs and charts appear here once data is loaded and processed.")
    b1, b2 = st.columns([1, 3], vertical_alignment="center")
    with b1:
        sample_button("overview_sample")
    with b2:
        st.page_link("views/data_management.py", label="Or upload your own data", icon=":material/upload:")
    st.subheader("How DemandSense works", anchor=False)
    steps = [
        (
            "1 · Collect",
            "Upload historical sales (CSV/Excel) or use the sample dataset.",
            "upload",
            P.primary,
        ),
        (
            "2 · Validate",
            "Check dates, products, quantities, missing values and duplicates.",
            "check",
            P.accent,
        ),
        ("3 · Analyse", "Explore trends, seasonality and product / category demand.", "activity", P.slate),
        (
            "4 · Forecast",
            "Backtest models chronologically and forecast future demand.",
            "trend",
            P.primary,
        ),
        ("5 · Plan stock", "Estimate reorder points, safety stock and stock-risk flags.", "box", P.warning),
        ("6 · Report", "Export results as CSV or PDF for decision-makers.", "file", P.primary),
    ]
    for start in (0, 3):
        cols = st.columns(3, gap="medium")
        for col, (title, body, icon, color) in zip(cols, steps[start : start + 3], strict=True):
            with col:
                info_card(title, body, icon=icon, color=color)
        st.write("")
    st.stop()

filter_caption()
df = filtered_data()
with st.spinner("Analysing demand…"):
    k = memo("kpis", eda.compute_kpis, df)
    patterns = memo("patterns_W", product_patterns, df, "W")
attention = attention_list(patterns)
n_variable = int(patterns["pattern"].isin(["Lumpy", "Erratic"]).sum())

st.caption(
    f"{st.session_state[S.DATASET_NAME]} · {k.start:%d %b %Y} – {k.end:%d %b %Y} ({k.n_days:,} days). "
    "Change pills compare the last 28 days with the 28 days before."
)

cards = [
    dict(
        label="Total units sold",
        value=compact_number(k.total_units),
        icon="units",
        color=P.slate,
        change=k.growth,
        comparison="last 28 days vs prior",
        spark=k.weekly_spark,
    ),
]
if k.total_revenue is not None:
    cards.append(
        dict(
            label="Revenue",
            value=compact_number(k.total_revenue),
            icon="revenue",
            color=P.accent,
            comparison="from mapped sales / price",
            spark=k.revenue_spark,
        )
    )
cards.append(
    dict(
        label="Avg daily demand",
        value=compact_number(k.avg_daily_units),
        icon="activity",
        color=P.accent,
        comparison="units per calendar day",
    )
)
cards.append(
    dict(
        label="Products",
        value=f"{k.n_products:,}",
        icon="box",
        color=P.primary,
        comparison=f"{k.n_locations} {k.location_label.lower()}" if k.n_locations else "",
    )
)
kpi_row(cards)
st.write("")
kpi_row(
    [
        dict(
            label="Highly variable products",
            value=str(n_variable),
            icon="alert",
            color=P.warning,
            comparison=f"of {k.n_products} (erratic or lumpy weekly demand)",
        ),
        dict(
            label="Declining products",
            value=str(int((patterns["trend"] == "Decreasing").sum())),
            icon="trend",
            color=P.danger,
            comparison="significant downward weekly trend",
        ),
        dict(
            label="Products needing attention",
            value=str(len(attention)),
            icon="alert",
            color=P.slate,
            comparison="declining, variable or intermittent",
        ),
    ]
)

st.write("")
left, right = st.columns([1.7, 1], gap="medium")
weekly_full = memo("total_W", eda.total_demand, df, "W")
weekly, dropped = eda.drop_incomplete_last(weekly_full, df["date"].max(), "W")
with left, chart_card("Weekly demand", eda.describe_growth(k.growth, k.recent_units)):
    st.plotly_chart(
        charts.trend_chart(weekly, eda.moving_average(weekly, 4), "4-week moving average"),
        config=charts.PLOTLY_CONFIG,
    )
    if dropped:
        st.caption(f"The last week (from {weekly_full.index[-1]:%d %b %Y}) is incomplete and is not shown.")
top = memo("top_products", eda.breakdown, df, "product_id", 8)
with right, chart_card("Top products by units", eda.describe_breakdown(top, "product")):
    labels = [
        f"{g} · {n}" if "name" in top.columns and n else g
        for g, n in zip(top["group"], top.get("name", [""] * len(top)), strict=True)
    ]
    ranked_bars(list(zip(labels, top["units"], strict=True)), color=P.primary, value_format=compact_number)

st.write("")
c1, c2 = st.columns([1, 1.7], gap="medium")
with c1, chart_card("Demand patterns", "Weekly demand classified by regularity (Syntetos–Boylan)."):
    counts = patterns["pattern"].value_counts()
    st.plotly_chart(
        charts.donut(list(counts.index), list(counts.values), height=260), config=charts.PLOTLY_CONFIG
    )
with c2, chart_card("Products needing attention", "Based on weekly trend tests and demand patterns."):
    if attention.empty:
        st.success("No product shows a significant decline or highly irregular demand.")
    else:
        kinds = {"Declining demand": "risk", "Highly variable": "warn", "Intermittent": "info"}
        rows = []
        for _, r in attention.head(10).iterrows():
            pills = " ".join(html.status_pill(x, kinds[x]) for x in r["reason"].split(", "))
            name = r.get("name", "") or ""
            change = (
                percent(r["trend_change"], signed=True) if r["trend"] in ("Increasing", "Decreasing") else "—"
            )
            rows.append([r["product_id"], name[:32], compact_number(r["units"]), change, pills])
        table(
            ["Product", "Name", "Units", "Trend", "Why"], rows, numeric=["Units", "Trend"], raw_html=["Why"]
        )
        if len(attention) > 10:
            st.caption(f"Showing 10 of {len(attention)}. See the Explore page for all products.")

if "category" in df.columns or "store" in df.columns or "region" in df.columns:
    st.write("")
    cols = [c for c in ("category", "store", "region") if c in df.columns][:2]
    for col, area in zip(st.columns(len(cols), gap="medium"), cols, strict=True):
        b = memo(f"breakdown_{area}", eda.breakdown, df, area)
        with col, chart_card(f"Units by {area}", eda.describe_breakdown(b, area)):
            labels, values = list(b["group"].head(7)), list(b["units"].head(7))
            if len(b) > 7:
                labels.append(f"Other ({len(b) - 7})")
                values.append(float(b["units"].iloc[7:].sum()))
            st.plotly_chart(charts.donut(labels, values, height=260), config=charts.PLOTLY_CONFIG)

st.write("")
st.markdown("**Next steps**")
next_steps()
