"""Evaluation page: how accurate are the forecasts, measured honestly on past data."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from demandsense.analysis import eda
from demandsense.config import FORECAST
from demandsense.evaluation.metrics import METRIC_HELP, evaluate
from demandsense.evaluation.portfolio import INTERMITTENT_CLASSES, evaluate_portfolio
from demandsense.forecasting.engine import DEFAULT_MODELS
from demandsense.forecasting.timeseries import MAX_HORIZON
from demandsense.processing.aggregation import FREQ_LABELS
from demandsense.reporting.csv_export import to_csv_bytes
from demandsense.utils.formatting import compact_number, percent
from ui import charts, html
from ui import state as S
from ui.components import chart_card, info_card, page_header, require_dataset, table
from ui.filters import data_signature, filter_caption, filtered_data
from ui.forecast_view import LEADERBOARD_COLUMNS, LEADERBOARD_NUMERIC, PERIOD_NAME, fmt_pct, leaderboard_rows
from ui.pages_registry import get_page

page = get_page("views/evaluation.py")
page_header(page)

require_dataset("evaluate forecasts")

filter_caption()
df = filtered_data()
sig = data_signature()

# ---------------------------------------------------------------- metric guide
with st.expander("What the metrics mean", expanded=False, icon=":material/help:"):
    cols = st.columns(3, gap="medium")
    for i, (name, text) in enumerate(METRIC_HELP.items()):
        with cols[i % 3]:
            info_card(name, text)
            st.write("")

tab_product, tab_all = st.tabs(["This product", "All products"])

# ================================================================ this product
with tab_product:
    state = st.session_state.get(S.FORECAST_STATE)
    if not state or state["sig"] != sig:
        st.info("Run a forecast on the Forecast page; its evaluation appears here.")
        st.page_link("views/forecast.py", label="Go to Forecast", icon=":material/arrow_forward:")
    else:
        run, freq, period = state["run"], state["freq"], PERIOD_NAME[state["freq"]]
        label = state["product"] + (f" · {state['name']}" if state["name"] else "")
        st.markdown(
            f"**{label}** · {FREQ_LABELS[freq]} · horizon {state['horizon']} {period}s · "
            f"{run.folds} backtest folds · {len(run.series.y)} {period}s of history"
        )

        with chart_card("Model comparison", "Pooled over all backtest folds. Lower WAPE is better."):
            table(
                LEADERBOARD_COLUMNS,
                leaderboard_rows(run, state["displayed"], state["recommended"]),
                numeric=LEADERBOARD_NUMERIC,
                raw_html=[""],
            )

        evaluated = [r for r in run.results if r.metrics is not None]
        names = [r.model for r in evaluated]
        st.write("")
        pick = st.selectbox(
            "Inspect model",
            names,
            index=names.index(state["displayed"]) if state["displayed"] in names else 0,
        )
        res = next(r for r in evaluated if r.model == pick)
        preds = res.predictions()

        left, right = st.columns([1.6, 1], gap="medium")
        with (
            left,
            chart_card(
                "Actual vs predicted (backtest)",
                "Each fold's model was trained only on data before its window.",
            ),
        ):
            st.plotly_chart(charts.actual_vs_predicted(preds), config=charts.PLOTLY_CONFIG)
        with right, chart_card("Per-fold results"):
            rows = []
            for f in res.folds:
                fm = evaluate(f.actual.to_numpy(), f.forecast.to_numpy())
                rows.append(
                    [
                        f.number,
                        f"{f.train_end:%d %b %Y}",
                        f"{f.actual.index[0]:%d %b %Y} – {f.actual.index[-1]:%d %b %Y}",
                        fmt_pct(fm.wape),
                        compact_number(fm.mae),
                    ]
                )
            table(["Fold", "Trained up to", "Tested on", "WAPE", "MAE"], rows, numeric=["WAPE", "MAE"])
            st.caption("Errors vary between folds; the spread shows how stable the accuracy is.")

        st.write("")
        fold_rows = []
        for r in evaluated:
            for f in r.folds:
                fold_rows.append(
                    {
                        "model": r.model,
                        "fold": f.number,
                        "wape": evaluate(f.actual.to_numpy(), f.forecast.to_numpy()).wape,
                    }
                )
        fold_table = pd.DataFrame(fold_rows).dropna()
        with chart_card("Error by fold, all models", "Consistent models keep similar bars across folds."):
            st.plotly_chart(charts.fold_error_bars(fold_table), config=charts.PLOTLY_CONFIG)

        # ---- limitations computed from this run
        st.write("")
        m = res.metrics
        notes = []
        if run.folds < FORECAST.backtest_folds:
            notes.append(
                f"Only {run.folds} backtest fold(s) fit in the history, so the error estimate is uncertain."
            )
        if m.wape is not None and m.wape > 0.5:
            notes.append(
                f"WAPE is {percent(m.wape)}: forecasts miss about half of the volume or more. "
                "Use them as rough guidance and keep generous safety stock."
            )
        if m.mape_excluded:
            notes.append(
                f"MAPE ignores {m.mape_excluded} zero-demand {period}(s); prefer WAPE for this product."
            )
        if m.bias is not None and abs(m.bias) > 0.1:
            direction = "over" if m.bias > 0 else "under"
            notes.append(
                f"{pick} tended to {direction}-forecast by {percent(abs(m.bias))} of volume in the backtest."
            )
        if m.mase is not None and m.mase >= 1:
            notes.append(f"MASE is {m.mase:.2f}: no better than the naive method's in-sample error.")
        notes.append(
            "Accuracy is measured on past behaviour. Promotions, price changes, new competitors or "
            "stock-outs that affected recorded sales are not modelled."
        )
        with chart_card("Limitations"):
            for n in notes:
                st.markdown(f"- {n}")

# ================================================================ all products
with tab_all:
    st.markdown(
        "Backtest many products at once and compare strategies on data that played **no part** in any "
        "choice: "
        "the per-product 'best' model is picked on earlier folds and scored on the final fold."
    )
    volume = eda.breakdown(df, "product_id")
    n_products = len(volume)
    with st.container(border=True):
        a, b, c = st.columns([2, 1.2, 1.6])
        top_n = a.slider("Products (largest first)", 1, max(1, min(100, n_products)), min(20, n_products))
        p_freq = b.selectbox(
            "Granularity", list(FREQ_LABELS), index=1, format_func=FREQ_LABELS.get, key="pf_freq"
        )
        p_h = c.slider(
            f"Horizon ({PERIOD_NAME[p_freq]}s)",
            1,
            MAX_HORIZON[p_freq],
            FORECAST.default_horizon[p_freq],
            key="pf_h",
        )
        go = st.button("Evaluate products", type="primary", icon=":material/play_arrow:")

    settings = (sig, top_n, p_freq, p_h)
    if go:
        bar = st.progress(0.0, text="Starting…")
        result = evaluate_portfolio(
            df,
            volume["group"].head(top_n),
            p_freq,
            p_h,
            DEFAULT_MODELS,
            progress=lambda i, n, pid: bar.progress(i / n, text=f"Backtesting {pid} ({i}/{n})"),
        )
        bar.empty()
        st.session_state[S.PORTFOLIO_STATE] = {"settings": settings, "result": result}

    pstate = st.session_state.get(S.PORTFOLIO_STATE)
    if not pstate or pstate["settings"][0] != sig:
        st.caption("Choose settings and press **Evaluate products**. About 1 second per product (weekly).")
    else:
        result = pstate["result"]
        if pstate["settings"] != settings:
            st.caption("Settings changed since the last run; results below are for the previous settings.")
        if result.per_model.empty:
            st.warning("No product had enough history to evaluate with these settings.")
        else:
            classes = result.holdout["pattern"].value_counts()
            n_inter = int(classes.reindex(list(INTERMITTENT_CLASSES)).fillna(0).sum())
            scope = st.radio(
                "Products in the final-fold comparison",
                ["All products", "Intermittent + lumpy only"],
                horizontal=True,
                key="pf_scope",
                help="Demand class (Syntetos–Boylan) from each product's history before the final fold. "
                "Croston, SBA and TSB are designed for intermittent and lumpy demand.",
                disabled=n_inter == 0,
            )
            only_inter = scope != "All products" and n_inter > 0
            hs = result.holdout_summary(INTERMITTENT_CLASSES if only_inter else None)
            st.caption(
                "Demand classes: "
                + ", ".join(f"{k} {v}" for k, v in classes.items())
                + ("" if n_inter else ". No intermittent or lumpy products at this granularity.")
            )
            left, right = st.columns([1.2, 1], gap="medium")
            with (
                left,
                chart_card(
                    "Strategies on the untouched final fold",
                    f"Median WAPE across {n_inter if only_inter else len(result.holdout)} products. "
                    "Lower is better.",
                ),
            ):
                if not hs.empty:
                    st.plotly_chart(charts.strategy_bars(hs), config=charts.PLOTLY_CONFIG)
                    rows = [
                        [
                            r.strategy,
                            fmt_pct(r.median_wape),
                            percent(r.beats_naive)
                            if r.beats_naive == r.beats_naive and r.beats_naive is not None
                            else "—",
                            f"{r.median_srmse:.2f}" if r.median_srmse == r.median_srmse else "—",
                        ]
                        for r in hs.itertuples()
                    ]
                    table(
                        ["Strategy", "Median WAPE", "Beats naive on", "Scaled RMSE"],
                        rows,
                        numeric=["Median WAPE", "Beats naive on", "Scaled RMSE"],
                    )
                    st.caption(
                        "Scaled RMSE = RMSE ÷ average demand before the final fold; lower is better. "
                        "For products that rarely sell, WAPE favours forecasting zero, so judge "
                        "Croston, SBA and TSB on scaled RMSE too."
                    )
                else:
                    st.info("Needs at least 2 backtest folds per product for the final-fold comparison.")
            with right, chart_card("Models across products", "Pooled backtest WAPE (all folds)."):
                summ = result.summary()
                rows = [
                    [
                        model,
                        fmt_pct(r.median_wape),
                        f"{r.median_mase:.2f}" if r.median_mase == r.median_mase else "—",
                        int(r.lowest_wape),
                        int(r.products),
                    ]
                    for model, r in summ.iterrows()
                ]
                table(
                    ["Model", "Median WAPE", "Median MASE", "Best on", "Products"],
                    rows,
                    numeric=["Median WAPE", "Median MASE", "Best on", "Products"],
                )
                st.caption(
                    "'Best on' counts are optimistic: winners are picked and scored on the same folds."
                )
            if result.skipped:
                st.caption(
                    f"Skipped {len(result.skipped)} product(s): "
                    + "; ".join(f"{p} ({why})" for p, why in result.skipped[:5])
                )
            st.download_button(
                "Download per-product results (CSV)",
                to_csv_bytes(result.per_model),
                file_name=f"evaluation_{p_freq}_h{p_h}.csv",
                mime="text/csv",
                icon=":material/download:",
            )
            st.markdown(
                html.status_pill("Method", "info") + " Rolling-origin backtest, models re-fitted per fold; "
                "see docs/model_evaluation.md.",
                unsafe_allow_html=True,
            )
