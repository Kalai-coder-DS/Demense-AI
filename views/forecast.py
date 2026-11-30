"""Forecast page: choose a product and horizon, see the backtested forecast."""

from __future__ import annotations

import streamlit as st

from demandsense.analysis import eda
from demandsense.analysis.demand_class import pattern_of
from demandsense.config import FORECAST
from demandsense.config import PALETTE as P
from demandsense.exceptions import DemandSenseError
from demandsense.forecasting.engine import (
    DEFAULT_MODELS,
    MODEL_CLASSES,
    choose,
    key_for,
    refit_forecast,
    run_forecast,
)
from demandsense.forecasting.timeseries import MAX_HORIZON
from demandsense.processing.aggregation import FREQ_LABELS
from demandsense.reporting.csv_export import to_csv_bytes
from demandsense.utils.formatting import compact_number, percent
from ui import charts
from ui import state as S
from ui.components import chart_card, kpi_row, page_header, require_dataset, table
from ui.filters import data_signature, filter_caption, filtered_data
from ui.forecast_view import (
    HISTORY_SHOWN,
    LEADERBOARD_COLUMNS,
    LEADERBOARD_NUMERIC,
    PERIOD_NAME,
    forecast_table,
    leaderboard_rows,
)
from ui.memo import memo
from ui.pages_registry import get_page

page = get_page("views/forecast.py")
page_header(page)

require_dataset("create forecasts")

filter_caption()
df = filtered_data()
volume = memo("product_volume", lambda d: eda.breakdown(d, "product_id"), df)
names = dict(zip(volume["group"], volume["name"], strict=True)) if "name" in volume.columns else {}
STRATEGY_LABELS = {"combination": "Combination (recommended)", "best": "Best backtest model"}

# ---------------------------------------------------------------- controls
with st.container(border=True):
    c1, c2, c3 = st.columns([2.4, 1.2, 2])
    product = c1.selectbox(
        "Product (largest first)",
        volume["group"].tolist(),
        format_func=lambda p: f"{p} · {names[p]}" if names.get(p) else p,
    )
    freq = c2.selectbox("Granularity", list(FREQ_LABELS), index=1, format_func=FREQ_LABELS.get)
    horizon = c3.slider(
        f"Horizon ({PERIOD_NAME[freq]}s ahead)", 1, MAX_HORIZON[freq], FORECAST.default_horizon[freq]
    )
    c4, c5, c6 = st.columns([2.4, 1.2, 2])
    strategy = c4.radio(
        "Strategy",
        list(STRATEGY_LABELS),
        format_func=STRATEGY_LABELS.get,
        horizontal=True,
        help="Combination = average of naive, moving average and ETS. It proved more reliable "
        "than picking a 'best' model per product (see docs/model_evaluation.md).",
    )
    store = None
    if "store" in df.columns:
        stores = ["All stores", *sorted(df["store"].astype(str).unique())]
        pick = c5.selectbox("Store", stores)
        store = None if pick == "All stores" else pick
    include_rf = c6.checkbox("Also evaluate random forest (slower)", value=False)

models = DEFAULT_MODELS + (("random_forest",) if include_rf else ())
settings = (product, freq, horizon, store, models)
try:
    with st.spinner("Backtesting models on past data…"):
        run = memo(
            "forecast_run", lambda _s: run_forecast(df, product, freq, horizon, models, store=store), settings
        )
except DemandSenseError as exc:
    st.warning(f"Cannot forecast this product: {exc}", icon=":material/warning:")
    st.stop()
except ValueError as exc:
    st.warning(str(exc), icon=":material/warning:")
    st.stop()

recommended, reason, note = choose(run.results, strategy)
evaluated = [r.model for r in run.results if r.metrics is not None]
displayed = st.selectbox(
    "Show forecast from",
    evaluated,
    index=evaluated.index(recommended.model),
    help="Compare any evaluated model. The recommendation follows the strategy above.",
)
forecast = (
    run.forecast
    if displayed == run.chosen
    else memo("refit", lambda _s: refit_forecast(run.series, displayed, horizon), (*settings, displayed))
)
shown = next(r for r in run.results if r.model == displayed)
st.session_state[S.FORECAST_STATE] = {
    "sig": data_signature(),
    "product": product,
    "name": names.get(product, ""),
    "freq": freq,
    "horizon": horizon,
    "run": run,
    "displayed": displayed,
    "recommended": recommended.model,
}

# ---------------------------------------------------------------- KPIs
period = PERIOD_NAME[freq]
y = run.series.y
total_fc = float(forecast.mean.sum())
recent = float(y.iloc[-horizon:].sum()) if len(y) >= horizon else None
change = (total_fc - recent) / recent if recent else None
m = shown.metrics
kpi_row(
    [
        dict(
            label="Model",
            value=displayed.split(" (")[0],
            icon="activity",
            color=P.slate,
            comparison="recommended"
            if displayed == recommended.model
            else f"recommended: {recommended.model}",
        ),
        dict(
            label=f"Forecast, next {horizon} {period}s",
            value=compact_number(total_fc),
            icon="trend",
            color=P.primary,
            change=change,
            comparison=f"vs last {horizon} {period}s",
            spark=forecast.mean.tolist(),
        ),
        dict(
            label="Backtest error (WAPE)",
            value=percent(m.wape) if m.wape is not None else "—",
            icon="check",
            color=P.accent,
            comparison=f"MAE {compact_number(m.mae)} units per {period} · {len(shown.folds)} folds",
        ),
        dict(
            label="Bias",
            value=percent(m.bias, signed=True) if m.bias is not None else "—",
            icon="layers",
            color=P.warning,
            comparison="over-forecasting" if (m.bias or 0) > 0 else "under-forecasting",
        ),
    ]
)
st.write("")

# ---------------------------------------------------------------- chart
title = f"{product}" + (f" · {names[product]}" if names.get(product) else "")
with chart_card(title, f"{FREQ_LABELS[freq]} demand, forecast for the next {horizon} {period}s"):
    show_bt = st.checkbox(
        "Show backtest predictions (what the model would have forecast in the past)", value=True
    )
    hist = y.iloc[-HISTORY_SHOWN[freq] :]
    bt = shown.predictions() if show_bt else None
    st.plotly_chart(charts.forecast_chart(hist, forecast, bt), config=charts.PLOTLY_CONFIG)
    if forecast.lower is not None:
        st.caption(
            f"Aqua band: {forecast.interval_level:.0%} prediction interval. "
            "If the model's assumptions hold, "
            f"actual demand should fall inside it about {round(forecast.interval_level * 10)} times in 10."
        )
    else:
        st.caption(
            f"{displayed} does not produce a prediction interval, so none is shown. "
            "Choose exponential smoothing (ETS) to see one."
        )

# ---------------------------------------------------------------- explanation
st.write("")
with chart_card("Why this forecast"):
    if displayed == recommended.model:
        st.markdown(reason)
    else:
        st.markdown(
            f"You are viewing **{displayed}**, chosen manually. The **{STRATEGY_LABELS[strategy]}** "
            f"strategy recommends **{recommended.model}**: {reason}"
        )
    st.markdown(f"**{displayed}** · {MODEL_CLASSES[key_for(displayed)].description}")
    if forecast.details:
        st.caption(f"Fitted on all {len(y)} {period}s of history · {forecast.details}")
    for w in [*run.warnings, *([note] if note else [])]:
        st.caption(f"⚠ {w}")
    pattern = pattern_of(y.to_numpy())
    if pattern in ("Intermittent", "Lumpy"):
        st.caption(
            f"ⓘ This product's {FREQ_LABELS[freq].split()[0].lower()} demand is "
            f"**{pattern.lower()}** (many {period}s without sales). "
            "Croston, SBA and TSB in the model comparison are designed for this pattern; "
            "compare their backtest error with the recommended model."
        )
    st.caption(
        "Forecasts are statistical estimates, not guarantees. Errors measured in the backtest above "
        "are a realistic guide to how far off future forecasts may be."
    )

# ---------------------------------------------------------------- tables
st.write("")
left, right = st.columns([1, 1.6], gap="medium")
with left, chart_card("Forecast values"):
    ft = forecast_table(forecast)
    level = f" ({forecast.interval_level:.0%})" if forecast.interval_level else ""
    shown_ft = ft.rename(
        columns={
            "period_start": "Period start",
            "forecast": "Forecast",
            "lower": f"Lower{level}",
            "upper": f"Upper{level}",
        }
    )
    st.dataframe(shown_ft, hide_index=True, height=min(420, 38 + 35 * len(ft)))
    export = ft.assign(product_id=product, model=displayed)
    st.download_button(
        "Download forecast (CSV)",
        to_csv_bytes(export),
        file_name=f"forecast_{product}_{freq}.csv",
        mime="text/csv",
        icon=":material/download:",
    )
with (
    right,
    chart_card(
        "Model comparison (rolling backtest)",
        f"{run.folds} folds × {horizon} {period}s, each trained only on earlier data. Lower WAPE is better.",
    ),
):
    table(
        LEADERBOARD_COLUMNS,
        leaderboard_rows(run, displayed, recommended.model),
        numeric=LEADERBOARD_NUMERIC,
        raw_html=[""],
    )
    st.page_link(
        "views/evaluation.py",
        label="Metric explanations and detailed evaluation",
        icon=":material/arrow_forward:",
    )
