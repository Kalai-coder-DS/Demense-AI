"""Plotly chart style shared by every page.

One template = consistent look: white card background, light dashed grid,
smooth (spline) lines with a soft area fill, rounded bars, thin donuts and a
unified hover tooltip like the reference dashboards.

Chart helpers only *draw* data they are given; they never create values.
"""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from demandsense.config import PALETTE as P

TEMPLATE_NAME = "demandsense"

_template = go.layout.Template(
    layout=go.Layout(
        font=dict(family="Inter, Segoe UI, sans-serif", size=12, color=P.text),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=P.series,
        margin=dict(l=8, r=8, t=24, b=8),
        hovermode="x unified",
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=P.border, font=dict(color=P.text, size=12)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None, font=dict(color=P.muted)),
        xaxis=dict(showgrid=False, linecolor=P.border, tickfont=dict(color=P.muted), title=None),
        yaxis=dict(
            gridcolor="#EFEAE1", griddash="dot", zeroline=False, tickfont=dict(color=P.muted), title=None
        ),
        barcornerradius=8,
        bargap=0.35,
    )
)
pio.templates[TEMPLATE_NAME] = _template


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha})"


def smooth_line(
    x: Sequence,
    series: dict[str, Sequence[float]],
    colors: Sequence[str] | None = None,
    fill: bool = True,
    height: int = 320,
) -> go.Figure:
    """Smooth multi-series line chart. The first series gets a soft area fill."""
    colors = list(colors or P.series)
    fig = go.Figure()
    for i, (name, y) in enumerate(series.items()):
        c = colors[i % len(colors)]
        fig.add_scatter(
            x=list(x),
            y=list(y),
            name=name,
            mode="lines",
            line=dict(color=c, width=2.4, shape="spline", smoothing=0.8),
            fill="tozeroy" if (fill and i == 0) else None,
            fillcolor=_rgba(c, 0.10),
        )
    fig.update_layout(template=TEMPLATE_NAME, height=height)
    return fig


def rounded_bars(
    labels: Sequence,
    values: Sequence[float],
    color: str = P.sage,
    horizontal: bool = False,
    height: int = 320,
) -> go.Figure:
    """Bar chart with rounded corners."""
    bar = (
        go.Bar(y=list(labels), x=list(values), orientation="h", marker_color=color)
        if horizontal
        else go.Bar(x=list(labels), y=list(values), marker_color=color)
    )
    fig = go.Figure(bar)
    fig.update_layout(template=TEMPLATE_NAME, height=height, showlegend=False)
    if horizontal:
        fig.update_yaxes(autorange="reversed")
    return fig


def donut(labels: Sequence[str], values: Sequence[float], height: int = 300) -> go.Figure:
    """Thin donut with legend on the right and percentages in hover."""
    fig = go.Figure(
        go.Pie(
            labels=list(labels),
            values=list(values),
            hole=0.64,
            sort=False,
            textinfo="none",
            marker=dict(colors=P.series, line=dict(color="#FFFFFF", width=3)),
            hovertemplate="%{label}: %{value:,.0f} (%{percent})<extra></extra>",
        )
    )
    fig.update_layout(
        template=TEMPLATE_NAME,
        height=height,
        legend=dict(orientation="v", x=1.02, y=0.5, yanchor="middle"),
    )
    return fig


PLOTLY_CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]}


# ---------------------------------------------------------------- Phase 3 charts
PATTERN_COLORS = {
    "Smooth": P.sage,
    "Erratic": P.amber,
    "Intermittent": P.lavender,
    "Lumpy": P.terracotta,
    "Insufficient data": P.muted,
}


def trend_chart(
    series,
    moving_avg=None,
    ma_label: str = "Moving average",
    outliers=None,
    height: int = 340,
    y_title: str = "Units",
) -> go.Figure:
    """Demand over time (smooth, filled) + optional trailing moving average and outlier markers."""
    fig = go.Figure()
    fig.add_scatter(
        x=series.index,
        y=series.values,
        name="Demand",
        mode="lines",
        line=dict(color=P.sage, width=2, shape="spline", smoothing=0.6),
        fill="tozeroy",
        fillcolor=_rgba(P.sage, 0.10),
    )
    if moving_avg is not None:
        fig.add_scatter(
            x=moving_avg.index,
            y=moving_avg.values,
            name=ma_label,
            mode="lines",
            line=dict(color=P.terracotta, width=2.2, dash="dash", shape="spline"),
        )
    if outliers is not None and len(outliers):
        fig.add_scatter(
            x=outliers["period"],
            y=outliers["value"],
            name="Unusual",
            mode="markers",
            marker=dict(color=P.amber, size=9, line=dict(color="#FFFFFF", width=1.5)),
        )
    fig.update_layout(template=TEMPLATE_NAME, height=height, yaxis_title=y_title)
    return fig


def profile_bars(labels, values, height: int = 280, y_title: str = "Avg units") -> go.Figure:
    """Rounded bars; the highest bar is highlighted."""
    values = list(values)
    top = max(range(len(values)), key=values.__getitem__) if values else -1
    colors = [P.terracotta if i == top else P.sage for i in range(len(values))]
    fig = go.Figure(
        go.Bar(x=list(labels), y=values, marker_color=colors, hovertemplate="%{x}: %{y:,.1f}<extra></extra>")
    )
    fig.update_layout(template=TEMPLATE_NAME, height=height, showlegend=False, yaxis_title=y_title)
    return fig


def histogram(values, nbins: int = 40, height: int = 300, x_title: str = "Units per period") -> go.Figure:
    fig = go.Figure(go.Histogram(x=list(values), nbinsx=nbins, marker_color=P.lavender, opacity=0.9))
    fig.update_layout(
        template=TEMPLATE_NAME,
        height=height,
        showlegend=False,
        bargap=0.08,
        xaxis_title=x_title,
        yaxis_title="Periods",
    )
    return fig


def year_lines(pivot, month_labels, height: int = 300) -> go.Figure:
    """One smooth line per year (rows = month 1..12)."""
    fig = go.Figure()
    for i, year in enumerate(pivot.columns):
        fig.add_scatter(
            x=[month_labels[m - 1] for m in pivot.index],
            y=pivot[year].values,
            name=str(year),
            mode="lines+markers",
            line=dict(color=P.series[i % len(P.series)], width=2.2, shape="spline"),
            marker=dict(size=5),
            connectgaps=False,
        )
    fig.update_layout(template=TEMPLATE_NAME, height=height)
    return fig


def pattern_scatter(patterns, adi_cut: float, cv2_cut: float, height: int = 380) -> go.Figure:
    """ADI vs CV² per product with the Syntetos–Boylan quadrant lines."""
    fig = go.Figure()
    data = patterns.dropna(subset=["adi", "cv2"])
    for pattern, color in PATTERN_COLORS.items():
        part = data[data["pattern"] == pattern]
        if part.empty:
            continue
        fig.add_scatter(
            x=part["adi"],
            y=part["cv2"],
            name=pattern,
            mode="markers",
            text=part["product_id"],
            marker=dict(color=color, size=10, opacity=0.85, line=dict(color="#FFFFFF", width=1)),
            hovertemplate="%{text}<br>ADI %{x:.2f} · CV² %{y:.2f}<extra></extra>",
        )
    fig.add_vline(x=adi_cut, line=dict(color=P.muted, dash="dot", width=1))
    fig.add_hline(y=cv2_cut, line=dict(color=P.muted, dash="dot", width=1))
    fig.update_layout(
        template=TEMPLATE_NAME,
        height=height,
        hovermode="closest",
        xaxis_title="ADI (avg periods between sales)",
        yaxis_title="CV² of sale sizes",
    )
    return fig


# ---------------------------------------------------------------- Phase 5 charts
def forecast_chart(history, forecast, backtest=None, height: int = 400) -> go.Figure:
    """History (sage), forecast (terracotta, dashed), interval band if any, backtest predictions (lavender).

    `forecast` is a ForecastResult; `backtest` a DataFrame with period / forecast / fold columns.
    """
    fig = go.Figure()
    fig.add_scatter(
        x=history.index,
        y=history.values,
        name="Actual demand",
        mode="lines",
        line=dict(color=P.sage, width=2, shape="spline", smoothing=0.5),
    )
    if forecast.lower is not None and forecast.upper is not None:
        level = f"{forecast.interval_level:.0%}" if forecast.interval_level else ""
        fig.add_scatter(
            x=forecast.upper.index,
            y=forecast.upper.values,
            mode="lines",
            line=dict(width=0),
            showlegend=False,
            hoverinfo="skip",
        )
        fig.add_scatter(
            x=forecast.lower.index,
            y=forecast.lower.values,
            mode="lines",
            line=dict(width=0),
            fill="tonexty",
            fillcolor=_rgba(P.terracotta, 0.16),
            name=f"{level} prediction interval",
        )
    if backtest is not None and len(backtest):
        for i, (fold, part) in enumerate(backtest.groupby("fold")):
            fig.add_scatter(
                x=part["period"],
                y=part["forecast"],
                mode="lines+markers",
                name="Backtest predictions",
                legendgroup="bt",
                showlegend=i == 0,
                line=dict(color=P.lavender, width=1.8),
                marker=dict(size=4),
                hovertemplate=f"Fold {fold}: %{{y:,.0f}}<extra></extra>",
            )
    # connect the last actual point to the first forecast point so the lines meet
    fx = [history.index[-1], *forecast.mean.index]
    fy = [history.values[-1], *forecast.mean.values]
    fig.add_scatter(
        x=fx,
        y=fy,
        name="Forecast",
        mode="lines+markers",
        line=dict(color=P.terracotta, width=2.6, dash="dash"),
        marker=dict(size=5),
    )
    fig.add_vline(x=history.index[-1], line=dict(color=P.muted, dash="dot", width=1))
    fig.update_layout(template=TEMPLATE_NAME, height=height, yaxis_title="Units")
    return fig


def actual_vs_predicted(preds, height: int = 320) -> go.Figure:
    """Backtest: actual vs predicted per fold. preds: period, actual, forecast, fold."""
    fig = go.Figure()
    fig.add_scatter(
        x=preds["period"],
        y=preds["actual"],
        name="Actual",
        mode="lines+markers",
        line=dict(color=P.sage, width=2),
        marker=dict(size=5),
    )
    for i, (fold, part) in enumerate(preds.groupby("fold")):
        fig.add_scatter(
            x=part["period"],
            y=part["forecast"],
            name=f"Predicted (fold {fold})",
            mode="lines+markers",
            line=dict(color=P.series[(i + 1) % len(P.series)], width=2, dash="dash"),
            marker=dict(size=5),
        )
    fig.update_layout(template=TEMPLATE_NAME, height=height, yaxis_title="Units")
    return fig


def fold_error_bars(table, height: int = 320) -> go.Figure:
    """Grouped bars of WAPE per fold. table: model, fold, wape."""
    fig = go.Figure()
    for i, (model, part) in enumerate(table.groupby("model", sort=False)):
        fig.add_bar(
            x=[f"Fold {f}" for f in part["fold"]],
            y=part["wape"],
            name=model,
            marker_color=P.series[i % len(P.series)],
            hovertemplate=f"{model}<br>%{{x}}: %{{y:.1%}}<extra></extra>",
        )
    fig.update_layout(
        template=TEMPLATE_NAME, height=height, barmode="group", yaxis_tickformat=".0%", yaxis_title="WAPE"
    )
    return fig


def strategy_bars(summary, height: int = 280) -> go.Figure:
    """Median last-fold WAPE per strategy (lower is better)."""
    colors = [P.muted, P.lavender, P.sage][: len(summary)]
    fig = go.Figure(
        go.Bar(
            x=summary["strategy"],
            y=summary["median_wape"],
            marker_color=colors,
            text=[f"{v:.1%}" for v in summary["median_wape"]],
            textposition="outside",
            hovertemplate="%{x}: %{y:.1%}<extra></extra>",
        )
    )
    fig.update_layout(
        template=TEMPLATE_NAME,
        height=height,
        showlegend=False,
        yaxis_tickformat=".0%",
        yaxis_title="Median WAPE (last fold)",
    )
    return fig


# ---------------------------------------------------------------- Phase 6 chart
def stock_projection_chart(
    projection,
    start_date,
    reorder_point: float,
    safety_stock: float,
    lead_time_days: int,
    level: float,
    height: int = 360,
) -> go.Figure:
    """Expected stock if no order is placed, with an uncertainty band and policy lines."""
    dates = [start_date + pd.Timedelta(days=int(d)) for d in projection["day"]]
    fig = go.Figure()
    fig.add_scatter(
        x=dates, y=projection["upper"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"
    )
    fig.add_scatter(
        x=dates,
        y=projection["lower"],
        mode="lines",
        line=dict(width=0),
        fill="tonexty",
        fillcolor=_rgba(P.lavender, 0.18),
        name=f"{level:.0%} range",
    )
    fig.add_scatter(
        x=dates,
        y=projection["expected"],
        mode="lines",
        name="Expected stock (no new orders)",
        line=dict(color=P.sage, width=2.6),
    )
    fig.add_hline(
        y=reorder_point,
        line=dict(color=P.amber, dash="dash", width=1.6),
        annotation_text="Reorder point",
        annotation_position="top left",
    )
    fig.add_hline(
        y=safety_stock,
        line=dict(color=P.terracotta, dash="dot", width=1.4),
        annotation_text="Safety stock",
        annotation_position="bottom left",
    )
    fig.add_hline(y=0, line=dict(color=P.muted, width=1))
    fig.add_vline(
        x=start_date + pd.Timedelta(days=lead_time_days), line=dict(color=P.muted, dash="dot", width=1)
    )
    fig.update_layout(template=TEMPLATE_NAME, height=height, yaxis_title="Units in stock")
    return fig


# ---------------------------------------------------------------- Phase 7 chart
def compare_lines(weekly, normalise: bool = False, height: int = 360) -> go.Figure:
    """Weekly demand of several products; optionally indexed to each product's own mean (= 100)."""
    fig = go.Figure()
    for i, col in enumerate(weekly.columns):
        y = weekly[col]
        if normalise and y.mean() > 0:
            y = y / y.mean() * 100
        fig.add_scatter(
            x=weekly.index,
            y=y,
            name=str(col),
            mode="lines",
            line=dict(color=P.series[i % len(P.series)], width=2, shape="spline", smoothing=0.6),
        )
    fig.update_layout(
        template=TEMPLATE_NAME,
        height=height,
        yaxis_title="Index (product mean = 100)" if normalise else "Units per week",
    )
    return fig
