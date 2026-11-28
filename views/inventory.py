"""Inventory planning: reorder points, safety stock and stock-risk flags from the forecast."""

from __future__ import annotations

import math

import pandas as pd
import streamlit as st

from demandsense.analysis import eda
from demandsense.analysis.demand_class import product_patterns
from demandsense.config import FORECAST, INVENTORY
from demandsense.config import PALETTE as P
from demandsense.exceptions import DemandSenseError
from demandsense.forecasting.engine import DEFAULT_MODELS, choose, run_forecast
from demandsense.forecasting.timeseries import MAX_HORIZON
from demandsense.inventory.planning import (
    ASSUMPTIONS,
    DAYS_PER_PERIOD,
    InventoryInputs,
    forecast_sigma,
    inventory_from_data,
    plan_inventory,
)
from demandsense.processing.aggregation import FREQ_LABELS
from demandsense.reporting.csv_export import to_csv_bytes
from demandsense.utils.formatting import compact_number, percent
from ui import charts, html
from ui import state as S
from ui.components import chart_card, kpi_row, page_header, table
from ui.filters import data_signature, filter_caption, filtered_data
from ui.forecast_view import PERIOD_NAME
from ui.memo import memo
from ui.pages_registry import get_page

page = get_page("views/inventory.py")
page_header(page)

if not S.has_dataset():
    st.info("Load and process a dataset on the Data page first.")
    st.page_link("views/data_management.py", label="Go to Data", icon=":material/arrow_forward:")
    st.stop()

filter_caption()
df = filtered_data()
volume = memo("product_volume", lambda d: eda.breakdown(d, "product_id"), df)
names = dict(zip(volume["group"], volume["name"], strict=True)) if "name" in volume.columns else {}
recorded = memo("inventory_from_data", inventory_from_data, df)
has_stock_data = "current_stock" in recorded.columns
has_lead_data = "lead_time_days" in recorded.columns

if has_stock_data:
    st.success(
        "Using the latest recorded inventory level from your data where available. You can override it.",
        icon=":material/inventory:",
    )
else:
    st.info(
        "Your dataset has no inventory column, so current stock is **not known**. Enter it below; "
        "nothing is assumed or estimated.",
        icon=":material/edit_note:",
    )


# ---------------------------------------------------------------- policy
with st.container(border=True):
    st.markdown("**Planning policy** · applies to every product")
    c1, c2, c3, c4, c5 = st.columns(5)
    service = (
        c1.slider(
            "Service level",
            80.0,
            99.5,
            INVENTORY.default_service_level * 100,
            0.5,
            format="%.1f%%",
            help="Target probability of NOT running out during the lead time.",
        )
        / 100
    )
    default_lead = c2.number_input(
        "Default lead time (days)",
        1,
        365,
        INVENTORY.default_lead_time_days,
        help="Days from placing an order to receiving it.",
    )
    review = c3.number_input(
        "Review period (days)", 0, 90, 7, help="How often stock is checked and orders placed."
    )
    overstock = c4.number_input("Overstock above (days of cover)", 7, 730, INVENTORY.overstock_days_threshold)
    freq = c5.selectbox("Forecast granularity", ["W", "D", "M"], format_func=FREQ_LABELS.get)


def horizon_for(lead_days: int) -> int:
    need = math.ceil((lead_days + review) / DAYS_PER_PERIOD[freq])
    return int(min(MAX_HORIZON[freq], max(FORECAST.default_horizon[freq], need)))


def forecast_for(product: str, lead_days: int):
    """(forecast mean, σ per period, model name, pattern) for a product; cached per settings."""
    h = horizon_for(lead_days)
    run = memo(
        "forecast_run",
        lambda _s: run_forecast(df, product, freq, h, DEFAULT_MODELS),
        (product, freq, h, None, DEFAULT_MODELS),
    )
    chosen, _, _ = choose(run.results, "combination")
    preds = chosen.predictions()
    sigma = forecast_sigma(preds["actual"], preds["forecast"])
    patterns = memo("patterns_W", product_patterns, df, "W").set_index("product_id")["pattern"]
    return run.forecast.mean, sigma, chosen.model, patterns.get(product), run


def _known(col: str, product: str):
    """Recorded value for a product, or None when the column is absent or the value is missing."""
    if col not in recorded.columns:
        return None
    v = recorded[col].get(product)
    return None if v is None or v != v else v


def _num(row: dict, key: str) -> str:
    v = row.get(key)
    return f"{v:,.0f}" if v is not None and v == v else "—"


tab_one, tab_all = st.tabs(["Single product", "All products"])

# ================================================================ single product
with tab_one:
    product = st.selectbox(
        "Product (largest first)",
        volume["group"].tolist(),
        format_func=lambda p: f"{p} · {names[p]}" if names.get(p) else p,
    )
    rec_stock = _known("current_stock", product)
    rec_lead = _known("lead_time_days", product)
    i1, i2, i3, i4, i5 = st.columns(5)
    stock = i1.number_input(
        "Current stock (units)",
        min_value=0.0,
        step=1.0,
        value=float(rec_stock) if rec_stock is not None and rec_stock == rec_stock else None,
        placeholder="Enter stock",
    )
    lead = i2.number_input(
        "Lead time (days)",
        1,
        365,
        int(rec_lead) if rec_lead is not None and rec_lead == rec_lead else int(default_lead),
    )
    on_order = i3.number_input("Already on order", min_value=0.0, value=0.0, step=1.0)
    moq = i4.number_input("Minimum order (MOQ)", min_value=0.0, value=0.0, step=1.0)
    pack = i5.number_input("Pack size", min_value=1.0, value=1.0, step=1.0)

    if stock is None:
        st.info("Enter the current stock for this product to see its reorder point and stock risk.")
    else:
        try:
            with st.spinner("Forecasting demand…"):
                fc, sigma, model, pattern, run = forecast_for(product, int(lead))
            inputs = InventoryInputs(
                current_stock=stock,
                lead_time_days=int(lead),
                service_level=service,
                review_period_days=int(review),
                on_order=on_order,
                moq=moq,
                pack_size=pack,
                overstock_days=int(overstock),
            )
            plan = plan_inventory(fc, sigma, freq, inputs, pattern)
        except (DemandSenseError, ValueError) as exc:
            st.warning(f"Cannot plan this product: {exc}", icon=":material/warning:")
        else:
            st.markdown(html.status_pill(plan.status, plan.status_kind), unsafe_allow_html=True)
            kpi_row(
                [
                    dict(
                        label="Reorder point",
                        value=compact_number(plan.reorder_point),
                        icon="alert",
                        color=P.amber,
                        comparison=f"lead-time demand {compact_number(plan.lead_time_demand)} + safety stock",
                    ),
                    dict(
                        label="Safety stock",
                        value=compact_number(plan.safety_stock),
                        icon="layers",
                        color=P.terracotta,
                        comparison=f"{service:.1%} service level · z = {plan.z:.2f}",
                    ),
                    dict(
                        label="Days of cover",
                        value=f"{plan.days_of_cover:,.0f}" if plan.days_of_cover is not None else "∞",
                        icon="calendar",
                        color=P.teal,
                        comparison="at the forecast demand rate",
                    ),
                    dict(
                        label="Stockout risk in lead time",
                        value=percent(plan.stockout_risk) if plan.stockout_risk is not None else "n/a",
                        icon="activity",
                        color=P.lavender,
                        comparison="if no order is placed now"
                        if plan.stockout_risk is not None
                        else f"not estimated ({pattern.lower()} demand)",
                    ),
                ]
            )
            st.write("")
            with chart_card(
                "Projected stock without new orders",
                f"Dotted vertical line = end of the {int(lead)}-day lead time. "
                "Band reflects backtest forecast error.",
            ):
                start = fc.index[0]
                st.plotly_chart(
                    charts.stock_projection_chart(
                        plan.projection, start, plan.reorder_point, plan.safety_stock, int(lead), service
                    ),
                    config=charts.PLOTLY_CONFIG,
                )

            st.write("")
            left, right = st.columns([1.2, 1], gap="medium")
            with left, chart_card("Recommendation"):
                if plan.suggested_order > 0:
                    st.markdown(
                        f"**Order {plan.suggested_order:,.0f} units now.** Stock plus on-order "
                        f"({stock + on_order:,.0f}) is at or below the reorder point "
                        f"({plan.reorder_point:,.0f}). This order lifts the position to about "
                        f"{plan.order_up_to:,.0f}, enough for the {int(lead)}-day lead time plus the "
                        f"{int(review)}-day review period at a {service:.1%} service level."
                    )
                else:
                    cover = (
                        f"about {plan.days_of_cover:,.0f} days"
                        if plan.days_of_cover
                        else "all forecast demand"
                    )
                    st.markdown(
                        f"**No order needed yet.** Current stock covers {cover}. Reorder when stock "
                        f"falls to **{plan.reorder_point:,.0f}** units."
                    )
                if plan.projected_stockout_day:
                    st.caption(
                        f"Without new orders, stock is expected to run out in about "
                        f"{plan.projected_stockout_day} days."
                    )
                for n in plan.notes:
                    st.caption(f"⚠ {n}")
                st.caption(f"Forecast: {model}, {PERIOD_NAME[freq]}ly. Planning suggestions, not guarantees.")
            with right, chart_card("How it was calculated"):
                dpp = DAYS_PER_PERIOD[freq]
                table(
                    ["Quantity", "Value"],
                    [
                        ["Lead-time demand (forecast)", f"{plan.lead_time_demand:,.1f}"],
                        [
                            f"Forecast error σ per {PERIOD_NAME[freq]} (backtest RMSE)",
                            f"{plan.sigma_period:,.1f}",
                        ],
                        [
                            "σ over lead time = σ × √(L ÷ days per period)",
                            f"{plan.sigma_period * math.sqrt(int(lead) / dpp):,.1f}",
                        ],
                        ["z for service level", f"{plan.z:.3f}"],
                        ["Safety stock = z × σ_L", f"{plan.safety_stock:,.1f}"],
                        ["Reorder point = LTD + SS", f"{plan.reorder_point:,.1f}"],
                        ["Order-up-to level (L + R)", f"{plan.order_up_to:,.1f}"],
                    ],
                    numeric=["Value"],
                )

    with st.expander("Assumptions behind these numbers", icon=":material/info:"):
        for a in ASSUMPTIONS:
            st.markdown(f"- {a}")

# ================================================================ all products
with tab_all:
    st.markdown(
        "Enter current stock for the products you want to check (top 100 by volume are listed). "
        "Products left blank are skipped."
    )
    top = volume.head(100)
    editor = pd.DataFrame(
        {
            "product_id": top["group"].values,
            "name": [names.get(p, "") for p in top["group"]],
            "current_stock": [_known("current_stock", p) for p in top["group"]],
            "lead_time_days": [int(_known("lead_time_days", p) or default_lead) for p in top["group"]],
            "on_order": 0.0,
        }
    )
    editor["current_stock"] = editor["current_stock"].astype(float)
    edited = st.data_editor(
        editor,
        key=f"inv_editor_{hash(data_signature()) & 0xFFFFFF}",
        hide_index=True,
        disabled=["product_id", "name"],
        column_config={
            "product_id": "Product",
            "name": "Name",
            "current_stock": st.column_config.NumberColumn("Current stock", min_value=0, step=1),
            "lead_time_days": st.column_config.NumberColumn(
                "Lead time (days)", min_value=1, max_value=365, step=1
            ),
            "on_order": st.column_config.NumberColumn("On order", min_value=0, step=1),
        },
    )
    ready = edited.dropna(subset=["current_stock"])
    go = st.button(
        f"Calculate for {len(ready)} product(s)",
        type="primary",
        disabled=ready.empty,
        icon=":material/calculate:",
    )
    if go:
        bar = st.progress(0.0)
        rows = []
        for i, r in enumerate(ready.itertuples(), start=1):
            bar.progress(i / len(ready), text=f"Planning {r.product_id} ({i}/{len(ready)})")
            try:
                fc, sigma, model, pattern, _ = forecast_for(r.product_id, int(r.lead_time_days))
                plan = plan_inventory(
                    fc,
                    sigma,
                    freq,
                    InventoryInputs(
                        current_stock=float(r.current_stock),
                        lead_time_days=int(r.lead_time_days),
                        service_level=service,
                        review_period_days=int(review),
                        on_order=float(r.on_order or 0),
                        overstock_days=int(overstock),
                    ),
                    pattern,
                )
            except (DemandSenseError, ValueError) as exc:
                rows.append(
                    {
                        "product_id": r.product_id,
                        "name": r.name,
                        "status": f"Skipped: {exc}",
                        "kind": "neutral",
                    }
                )
                continue
            rows.append(
                {
                    "product_id": r.product_id,
                    "name": r.name,
                    "current_stock": r.current_stock,
                    "reorder_point": plan.reorder_point,
                    "safety_stock": plan.safety_stock,
                    "days_of_cover": plan.days_of_cover,
                    "stockout_risk": plan.stockout_risk,
                    "suggested_order": plan.suggested_order,
                    "status": plan.status,
                    "kind": plan.status_kind,
                }
            )
        bar.empty()
        st.session_state["inventory_results"] = {
            "sig": (data_signature(), service, review, overstock, freq),
            "rows": rows,
        }

    saved = st.session_state.get("inventory_results")
    if saved and saved["sig"][0] == data_signature():
        res = pd.DataFrame(saved["rows"])
        if saved["sig"][1:] != (service, review, overstock, freq):
            st.caption("Policy changed since the last calculation; press Calculate to update.")
        counts = res["kind"].value_counts()
        kpi_row(
            [
                dict(
                    label="Stockout likely",
                    value=str(int(counts.get("risk", 0))),
                    icon="alert",
                    color=P.terracotta,
                    comparison="before replenishment arrives",
                ),
                dict(
                    label="Reorder now",
                    value=str(int(counts.get("warn", 0))),
                    icon="box",
                    color=P.amber,
                    comparison="at or below reorder point",
                ),
                dict(
                    label="Overstock",
                    value=str(int(counts.get("info", 0))),
                    icon="layers",
                    color=P.lavender,
                    comparison=f"over {int(overstock)} days of cover",
                ),
                dict(label="Healthy", value=str(int(counts.get("good", 0))), icon="check", color=P.sage),
            ]
        )
        st.write("")
        order = {"risk": 0, "warn": 1, "info": 2, "good": 3, "neutral": 4}
        res = res.sort_values("kind", key=lambda s: s.map(order))
        rows = []
        for r in res.to_dict("records"):
            rows.append(
                [
                    r["product_id"],
                    str(r.get("name") or "")[:28],
                    _num(r, "current_stock"),
                    _num(r, "reorder_point"),
                    _num(r, "safety_stock"),
                    _num(r, "days_of_cover"),
                    percent(r["stockout_risk"])
                    if r.get("stockout_risk") is not None and r["stockout_risk"] == r["stockout_risk"]
                    else "n/a",
                    _num(r, "suggested_order"),
                    html.status_pill(r["status"], r["kind"]),
                ]
            )
        with chart_card("Inventory plan", f"Service level {service:.1%} · review every {int(review)} days"):
            table(
                ["Product", "Name", "Stock", "Reorder pt", "Safety", "Days cover", "Risk", "Order", "Status"],
                rows,
                numeric=["Stock", "Reorder pt", "Safety", "Days cover", "Risk", "Order"],
                raw_html=["Status"],
            )
            st.download_button(
                "Download plan (CSV)",
                to_csv_bytes(res.drop(columns=["kind"])),
                file_name="inventory_plan.csv",
                mime="text/csv",
                icon=":material/download:",
            )
