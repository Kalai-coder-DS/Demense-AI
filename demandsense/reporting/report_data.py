"""Assemble report content from real analysis results (no UI, no rendering).

Each builder takes objects the app has already computed and returns a Section.
A section is only built when its inputs exist, so a report never contains
placeholder numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from demandsense.utils.formatting import compact_number, percent


@dataclass
class ReportTable:
    title: str
    columns: list[str]
    rows: list[list[str]]


@dataclass
class ReportChart:
    title: str
    series: dict[str, pd.Series]  # name -> values indexed by date
    y_label: str = "Units"


@dataclass
class Section:
    title: str
    paragraphs: list[str] = field(default_factory=list)
    tables: list[ReportTable] = field(default_factory=list)
    chart: ReportChart | None = None


@dataclass
class ReportContent:
    title: str
    dataset_name: str
    generated_at: datetime
    filters_text: str
    sections: list[Section]


def _pct(v) -> str:
    return percent(v) if v is not None and v == v else "-"


def _num(v) -> str:
    return compact_number(v) if v is not None and v == v else "-"


# ---------------------------------------------------------------- sections
def dataset_section(df: pd.DataFrame, dataset_name: str, mapping: dict | None) -> Section:
    s = Section("Dataset summary")
    s.paragraphs.append(
        f"{dataset_name}: {len(df):,} cleaned rows, {df['product_id'].nunique():,} products, "
        f"{df['date'].min():%d %b %Y} to {df['date'].max():%d %b %Y}."
    )
    if mapping:
        s.tables.append(
            ReportTable(
                "Column mapping",
                ["Role", "Column in file"],
                [[k.replace("_", " "), v] for k, v in mapping.items()],
            )
        )
    return s


def quality_section(report, clean_result) -> Section | None:
    if report is None and clean_result is None:
        return None
    s = Section("Data quality")
    if report is not None:
        s.paragraphs.append(
            f"{report.usable_rows:,} of {report.total_rows:,} rows had a valid date, product and quantity. "
            f"{len(report.issues)} check(s) raised findings: {report.count('error')} error(s), "
            f"{report.count('warning')} warning(s), {report.count('info')} informational."
        )
        if report.issues:
            s.tables.append(
                ReportTable(
                    "Validation findings",
                    ["Severity", "Check", "Rows"],
                    [[i.severity.title(), i.title, f"{i.count:,}"] for i in report.issues],
                )
            )
    if clean_result is not None:
        s.tables.append(
            ReportTable(
                "Cleaning log",
                ["Step", "Rows removed", "Units removed"],
                [[e.step, f"{e.rows_removed:,}", f"{e.units_removed:,.0f}"] for e in clean_result.log],
            )
        )
        s.paragraphs.append(
            f"Units reconcile: raw {clean_result.raw_units:,.0f} minus removed equals kept "
            f"{clean_result.final_units:,.0f} ({'balanced' if clean_result.reconciles() else 'MISMATCH'})."
        )
    return s


def trends_section(kpis, weekly: pd.Series, top_products: pd.DataFrame) -> Section:
    s = Section("Historical demand")
    growth = (
        f"last 28 days {'up' if kpis.growth > 0 else 'down'} {percent(abs(kpis.growth))} on the previous 28"
        if kpis.growth is not None
        else "not enough history for a 28-day comparison"
    )
    s.paragraphs.append(
        f"Total units {kpis.total_units:,.0f}"
        + (f", revenue {kpis.total_revenue:,.0f}" if kpis.total_revenue is not None else "")
        + f"; average {kpis.avg_daily_units:,.1f} units per day; {growth}."
    )
    rows = [
        [r["group"], str(r.get("name", "") or "")[:40], f"{r['units']:,.0f}", _pct(r["share"])]
        for r in top_products.head(10).to_dict("records")
    ]
    s.tables.append(ReportTable("Top products by units", ["Product", "Name", "Units", "Share"], rows))
    s.chart = ReportChart("Weekly demand (complete weeks)", {"Units": weekly})
    return s


def forecast_section(state: dict) -> Section | None:
    if not state:
        return None
    run = state["run"]
    period = {"D": "day", "W": "week", "M": "month"}[state["freq"]]
    s = Section(f"Forecast: {state['product']}" + (f" ({state['name']})" if state.get("name") else ""))
    fc = run.forecast
    s.paragraphs.append(
        f"Recommended model: {state['recommended']}. Forecast for the next {state['horizon']} {period}s: "
        f"{fc.mean.sum():,.0f} units in total. {run.reason}"
    )
    for w in run.warnings:
        s.paragraphs.append(f"Note: {w}")
    cols = ["Period start", "Forecast"] + (["Lower", "Upper"] if fc.lower is not None else [])
    rows = []
    for i, (d, v) in enumerate(fc.mean.items()):
        row = [f"{d:%d %b %Y}", f"{v:,.0f}"]
        if fc.lower is not None:
            row += [f"{fc.lower.iloc[i]:,.0f}", f"{fc.upper.iloc[i]:,.0f}"]
        rows.append(row)
    s.tables.append(ReportTable("Forecast values", cols, rows))
    s.chart = ReportChart("History and forecast", {"Actual": run.series.y.iloc[-104:], "Forecast": fc.mean})
    return s


def evaluation_section(state: dict) -> Section | None:
    if not state:
        return None
    run = state["run"]
    s = Section("Model evaluation")
    s.paragraphs.append(
        f"Rolling-origin backtest with {run.folds} fold(s) of {run.horizon} periods; "
        "each fold trained only on earlier data. "
        "WAPE = total absolute error / total actual demand (lower is better)."
    )
    board = run.leaderboard()
    rows = [
        [
            r.Model,
            _pct(r.WAPE),
            _num(r.MAE),
            _num(r.RMSE),
            _pct(r.MAPE),
            f"{r.MASE:.2f}" if r.MASE == r.MASE and r.MASE is not None else "-",
            "yes" if r.Chosen else "",
        ]
        for r in board.itertuples()
    ]
    s.tables.append(
        ReportTable("Leaderboard", ["Model", "WAPE", "MAE", "RMSE", "MAPE", "MASE", "Chosen"], rows)
    )
    return s


def products_section(patterns: pd.DataFrame, limit: int = 15) -> Section:
    s = Section("Product insights")
    counts = patterns["pattern"].value_counts()
    trends = patterns["trend"].value_counts()
    s.paragraphs.append(
        "Demand patterns: "
        + ", ".join(f"{k} {v}" for k, v in counts.items())
        + ". Trends: "
        + ", ".join(f"{k} {v}" for k, v in trends.items())
        + "."
    )
    rows = [
        [
            r["product_id"],
            str(r.get("name", "") or "")[:34],
            f"{r['units']:,.0f}",
            f"{r['cv']:.2f}" if r["cv"] == r["cv"] else "-",
            r["pattern"],
            r["trend"],
        ]
        for r in patterns.head(limit).to_dict("records")
    ]
    s.tables.append(
        ReportTable(
            f"Top {min(limit, len(patterns))} products",
            ["Product", "Name", "Units", "CV", "Pattern", "Trend"],
            rows,
        )
    )
    return s


def inventory_section(rows: list[dict] | None, service_level: float | None) -> Section | None:
    if not rows:
        return None
    s = Section("Inventory recommendations")
    s.paragraphs.append(
        (f"Service level {service_level:.1%}. " if service_level else "")
        + "Planning suggestions based on the forecast and its backtest error; not guaranteed outcomes."
    )
    table_rows = []
    for r in rows:
        risk = r.get("stockout_risk")
        table_rows.append(
            [
                r["product_id"],
                _num(r.get("current_stock")),
                _num(r.get("reorder_point")),
                _num(r.get("safety_stock")),
                _num(r.get("days_of_cover")),
                _pct(risk) if risk is not None else "n/a",
                _num(r.get("suggested_order")),
                r.get("status", ""),
            ]
        )
    s.tables.append(
        ReportTable(
            "Inventory plan",
            ["Product", "Stock", "Reorder pt", "Safety", "Days cover", "Risk", "Order", "Status"],
            table_rows,
        )
    )
    return s


def build_report(dataset_name: str, filters_text: str, sections: list[Section | None]) -> ReportContent:
    return ReportContent(
        title="DemandSense AI report",
        dataset_name=dataset_name,
        generated_at=datetime.now(),
        filters_text=filters_text,
        sections=[s for s in sections if s is not None],
    )
