"""Exploratory data analysis page. Every chart is computed from the processed dataset."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from demandsense.analysis import eda
from demandsense.analysis.demand_class import ADI_CUTOFF, CV2_CUTOFF, product_patterns
from demandsense.config import PALETTE as P
from demandsense.processing.aggregation import FREQ_LABELS, filter_data
from demandsense.utils.formatting import compact_number, percent
from ui import charts, html
from ui import state as S
from ui.components import chart_card, kpi_row, page_header, ranked_bars, table
from ui.memo import memo
from ui.pages_registry import get_page

page = get_page("views/explore.py")
page_header(page)

if not S.has_dataset():
    st.info("Load and process a dataset on the Data page to explore it.")
    st.page_link("views/data_management.py", label="Go to Data", icon=":material/arrow_forward:")
    st.stop()

df_all = st.session_state[S.PROCESSED_DF]
PERIOD_NAME = {"D": "day", "W": "week", "M": "month"}
MA_WINDOW = {"D": (7, "7-day"), "W": (4, "4-week"), "M": (3, "3-month")}
OUTLIER_WINDOW = {"D": 7, "W": 5, "M": 3}

# ---------------------------------------------------------------- filters
with st.container(border=True):
    f1, f2, f3 = st.columns([1.2, 2, 3])
    freq = f1.selectbox("Granularity", list(FREQ_LABELS), index=1, format_func=FREQ_LABELS.get)
    dmin, dmax = df_all["date"].min().date(), df_all["date"].max().date()
    picked = f2.date_input("Date range", (dmin, dmax), min_value=dmin, max_value=dmax)
    top_ids = memo("all_products", lambda d: eda.breakdown(d, "product_id")["group"].tolist(), df_all)
    products = f3.multiselect("Products (empty = all, listed by volume)", top_ids)

start_d, end_d = picked if isinstance(picked, tuple) and len(picked) == 2 else (dmin, dmax)
filters = (str(start_d), str(end_d), tuple(products))
df = memo(
    "filtered",
    lambda d, f: filter_data(d, pd.Timestamp(f[0]), pd.Timestamp(f[1]), list(f[2])),
    df_all,
    filters,
)
if df.empty:
    st.warning("No data for these filters.")
    st.stop()

series_full = memo("series", lambda d, fr, _f: eda.total_demand(d, fr), df, freq, filters)
series, dropped = eda.drop_incomplete_last(series_full, df["date"].max(), freq)
period = PERIOD_NAME[freq]
dist = eda.distribution_summary(series)

kpi_row(
    [
        dict(
            label="Units",
            value=compact_number(df["quantity"].sum()),
            icon="units",
            color=P.lavender,
            spark=series.iloc[-12:].tolist(),
        ),
        dict(
            label=f"Median per {period}",
            value=compact_number(dist.median),
            icon="activity",
            color=P.teal,
            comparison=f"mean {compact_number(dist.mean)}",
        ),
        dict(
            label="Variability (CV)",
            value=f"{dist.cv:.2f}" if dist.cv is not None else "—",
            icon="layers",
            color=P.amber,
            comparison=f"std ÷ mean of {period}ly totals",
        ),
        dict(
            label="Products in view",
            value=f"{df['product_id'].nunique():,}",
            icon="box",
            color=P.sage,
            comparison=f"{len(series):,} {period}s",
        ),
    ]
)
st.write("")

tab_names = ["Trends", "Breakdown", "Distribution & outliers", "Seasonality", "Product patterns"]
has_promo = "promotion" in df.columns
if has_promo:
    tab_names.append("Promotions")
tabs = st.tabs(tab_names)

# ---------------------------------------------------------------- trends
with tabs[0]:
    win, win_label = MA_WINDOW[freq]
    outliers = eda.robust_outliers(series, OUTLIER_WINDOW[freq])
    with chart_card(
        f"{FREQ_LABELS[freq]} demand",
        f"Shaded line = demand; dashed = trailing {win_label} average; amber dots = unusual periods.",
    ):
        st.plotly_chart(
            charts.trend_chart(series, eda.moving_average(series, win), f"{win_label} average", outliers),
            config=charts.PLOTLY_CONFIG,
        )
        if dropped:
            st.caption(
                f"The last {period} (from {series_full.index[-1]:%d %b %Y}) is incomplete and is not shown."
            )
    monthly = eda.total_demand(df, "M")
    monthly, _ = eda.drop_incomplete_last(monthly, df["date"].max(), "M")
    yoy = eda.year_over_year(monthly)
    if yoy.shape[1] >= 2:
        st.write("")
        with chart_card(
            "Year over year", "Monthly units, one line per year. Gaps = months outside the data range."
        ):
            st.plotly_chart(charts.year_lines(yoy, eda.MONTHS), config=charts.PLOTLY_CONFIG)

# ---------------------------------------------------------------- breakdown
with tabs[1]:
    prod = eda.breakdown(df, "product_id")
    c1, c2 = st.columns([1.3, 1], gap="medium")
    with c1, chart_card("Top 15 products", eda.describe_breakdown(prod, "product")):
        top = prod.head(15)
        labels = [
            f"{g} · {n}" if "name" in top.columns and n else g
            for g, n in zip(top["group"], top.get("name", [""] * len(top)), strict=True)
        ]
        ranked_bars(list(zip(labels, top["units"], strict=True)), value_format=compact_number)
    with c2, chart_card("Concentration", "Share of units from the top products (Pareto view)."):
        cum = prod["share"].cumsum()
        n80 = int((cum < 0.8).sum()) + 1
        st.metric("Products making up 80% of units", f"{min(n80, len(prod))} of {len(prod)}")
        st.caption(f"That is {percent(min(n80, len(prod)) / len(prod))} of products.")
    for area in [c for c in ("category", "store", "region") if c in df.columns]:
        b = eda.breakdown(df, area)
        st.write("")
        with chart_card(f"Units by {area}", eda.describe_breakdown(b, area)):
            show = b.head(15)
            st.plotly_chart(
                charts.rounded_bars(
                    show["group"],
                    show["units"],
                    color=P.teal,
                    horizontal=True,
                    height=max(220, 32 * len(show)),
                ),
                config=charts.PLOTLY_CONFIG,
            )

# ---------------------------------------------------------------- distribution
with tabs[2]:
    c1, c2 = st.columns([1.4, 1], gap="medium")
    with c1, chart_card(f"Distribution of {period}ly demand", eda.describe_distribution(dist, period)):
        st.plotly_chart(
            charts.histogram(series.values, x_title=f"Units per {period}"), config=charts.PLOTLY_CONFIG
        )
    with c2, chart_card("Summary statistics"):
        table(
            ["Statistic", "Value"],
            [
                ["Mean", compact_number(dist.mean)],
                ["Median", compact_number(dist.median)],
                ["Standard deviation", compact_number(dist.std)],
                ["95th percentile", compact_number(dist.p95)],
                ["Skewness", f"{dist.skew:.2f}"],
                [f"Zero-demand {period}s", percent(dist.zero_share)],
            ],
            numeric=["Value"],
        )
    st.write("")
    outliers = eda.robust_outliers(series, OUTLIER_WINDOW[freq])
    with chart_card(
        f"Unusual {period}s ({len(outliers)})",
        "Far from the local median (robust z-score > 3.5). Flagged for review, never removed.",
    ):
        if outliers.empty:
            st.success(f"No unusual {period}s detected.")
        else:
            rows = [
                [
                    f"{r.period:%d %b %Y}",
                    compact_number(r.value),
                    compact_number(r.expected),
                    f"{r.robust_z:+.1f}",
                    html.status_pill(
                        "Spike" if r.robust_z > 0 else "Dip", "warn" if r.robust_z > 0 else "info"
                    ),
                ]
                for r in outliers.head(15).itertuples()
            ]
            table(
                ["Period", "Units", "Local median", "Robust z", "Type"],
                rows,
                numeric=["Units", "Local median", "Robust z"],
                raw_html=["Type"],
            )

# ---------------------------------------------------------------- seasonality
with tabs[3]:
    daily = eda.total_demand(df, "D")
    wp = eda.weekday_profile(daily)
    c1, c2 = st.columns(2, gap="medium")
    with c1, chart_card("Day of week", eda.describe_profile(wp, "weekday")):
        st.plotly_chart(charts.profile_bars(wp.labels, wp.mean_units), config=charts.PLOTLY_CONFIG)
    monthly = eda.total_demand(df, "M")
    monthly, _ = eda.drop_incomplete_last(monthly, df["date"].max(), "M")
    with c2:
        if len(monthly) >= 12:
            mp = eda.month_profile(monthly)
            with chart_card("Month of year", eda.describe_profile(mp, "month")):
                st.plotly_chart(
                    charts.profile_bars(mp.labels, mp.mean_units, y_title="Avg units / month"),
                    config=charts.PLOTLY_CONFIG,
                )
        else:
            with chart_card("Month of year"):
                st.info(f"Needs at least 12 complete months of data (this view has {len(monthly)}).")
    st.caption("Profiles are averages over every period in range, including zero-sales periods.")

# ---------------------------------------------------------------- product patterns
with tabs[4]:
    # Daily patterns are dominated by day-to-day noise (and slow for thousands of products),
    # so the daily view classifies products on weekly data.
    pat_freq = "W" if freq == "D" else freq
    pat_period = PERIOD_NAME[pat_freq]
    pat = memo("patterns_view", lambda d, fr, _f: product_patterns(d, fr), df, pat_freq, filters)
    with chart_card(
        "Demand pattern map",
        f"Each dot is a product ({pat_period}ly data). Dotted lines: ADI = {ADI_CUTOFF}, CV² = {CV2_CUTOFF}. "
        "Bottom-left = smooth (easiest to forecast); top-right = lumpy (hardest).",
    ):
        st.plotly_chart(charts.pattern_scatter(pat, ADI_CUTOFF, CV2_CUTOFF), config=charts.PLOTLY_CONFIG)
    st.write("")
    with chart_card(
        "All products",
        "Trend = linear fit over the product's history; labelled only when "
        "statistically significant (p < 0.05) and at least ±20% of its mean.",
    ):
        show = pat.copy()
        show["cv"] = show["cv"].round(2)
        show["adi"] = show["adi"].round(2)
        show["cv2"] = show["cv2"].round(2)
        show["zero_share"] = (show["zero_share"] * 100).round(1)
        show["trend_change"] = (show["trend_change"] * 100).round(1)
        st.dataframe(
            show.drop(columns=["trend_p"]).rename(
                columns={
                    "product_id": "Product",
                    "name": "Name",
                    "periods": "Periods",
                    "units": "Units",
                    "mean": "Mean",
                    "cv": "CV",
                    "adi": "ADI",
                    "cv2": "CV²",
                    "zero_share": "Zero %",
                    "pattern": "Pattern",
                    "trend": "Trend",
                    "trend_change": "Trend change %",
                }
            ),
            hide_index=True,
        )

# ---------------------------------------------------------------- promotions
if has_promo:
    with tabs[5]:
        up = eda.promotion_uplift(df)
        with chart_card(
            "Promotion vs no promotion",
            "Average units per product-day. Descriptive only: "
            "promotions may coincide with seasons or chosen products.",
        ):
            if up is None or len(up) < 2:
                st.info("Not enough promotion and non-promotion days to compare.")
            else:
                st.plotly_chart(
                    charts.rounded_bars(list(up.index), list(up["mean"]), color=P.terracotta),
                    config=charts.PLOTLY_CONFIG,
                )
                base, promo = up.loc["No promotion", "mean"], up.loc["Promotion", "mean"]
                st.caption(
                    f"Promotion days average {percent((promo - base) / base, signed=True)} units vs "
                    f"non-promotion days ({int(up.loc['Promotion', 'count']):,} promotion product-days)."
                )
