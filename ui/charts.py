"""Plotly chart style shared by every page.

One template = consistent look: white chart background, subtle dotted grid,
readable date ticks, axis titles, smooth lines, rounded bars and a unified
hover tooltip.

Colour roles (Teal design system, see `Palette`):
  historical demand  → Slate Gray     forecast        → Deep Teal
  prediction interval→ Soft Aqua      trend / average → Vibrant Teal
  demand spikes      → Warm Amber     anomalies / dips→ Soft Coral
  secondary compare  → Muted Slate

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
        paper_bgcolor=P.card,
        plot_bgcolor=P.card,
        colorway=P.series,
        margin=dict(l=8, r=8, t=28, b=8),
        hovermode="x unified",
        hoverlabel=dict(bgcolor=P.card, bordercolor=P.border, font=dict(color=P.text, size=12)),
        legend=dict(
            orientation="h", yanchor="bottom", y=1.02, x=0, title=None, font=dict(color=P.text, size=12)
        ),
        xaxis=dict(
            showgrid=False,
            linecolor=P.border,
            ticks="outside",
            tickcolor=P.border,
            tickfont=dict(color=P.muted),
            title=dict(font=dict(color=P.muted, size=12)),
            automargin=True,
        ),
        yaxis=dict(
            gridcolor=P.grid,
            griddash="dot",
            zeroline=False,
            tickfont=dict(color=P.muted),
            title=dict(font=dict(color=P.muted, size=12)),
            automargin=True,
        ),
        barcornerradius=8,
        bargap=0.35,
    )
)
pio.templates[TEMPLATE_NAME] = _template


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha})"


def _date_axis(fig: go.Figure, title: str = "Date") -> None:
    """Readable date ticks (e.g. 'Mar 2011') and an x-axis title for time charts."""
    fig.update_xaxes(title_text=title, tickformat="%b %Y", hoverformat="%d %b %Y", nticks=8)


def _forecast_start(fig: go.Figure, x) -> None:
    """Dotted marker + label where history ends and the forecast begins."""
    fig.add_vline(x=x, line=dict(color=P.slate, dash="dot", width=1.2))
    fig.add_annotation(
        x=x,
        y=1,
        yref="paper",
        text="Forecast starts",
        showarrow=False,
        xanchor="left",
        yanchor="bottom",
        xshift=4,
        font=dict(color=P.slate, size=11),
    )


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
    color: str = P.primary,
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
            marker=dict(colors=P.series, line=dict(color=P.card, width=3)),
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
    # Teal = easy to forecast; amber / coral = harder patterns that need attention.
    "Smooth": P.primary,
    "Intermittent": P.accent,
    "Erratic": P.warning,
    "Lumpy": P.danger,
    "Insufficient data": "#94A3B8",
}


def trend_chart(
    series,
    moving_avg=None,
    ma_label: str = "Moving average",
    outliers=None,
    height: int = 340,
    y_title: str = "Units",
) -> go.Figure:
    """Historical demand (slate, soft fill) + trailing average (teal) + spikes (amber) / dips (coral)."""
    fig = go.Figure()
    fig.add_scatter(
        x=series.index,
        y=series.values,
        name="Demand",
        mode="lines",
        line=dict(color=P.history, width=2, shape="spline", smoothing=0.6),
        fill="tozeroy",
        fillcolor=_rgba(P.history, 0.08),
    )
    if moving_avg is not None:
        fig.add_scatter(
            x=moving_avg.index,
            y=moving_avg.values,
            name=ma_label,
            mode="lines",
            line=dict(color=P.trend, width=2.6, shape="spline"),
        )
    if outliers is not None and len(outliers):
        z = outliers["robust_z"] if "robust_z" in outliers else pd.Series(1.0, index=outliers.index)
        for name, mask, color in (
            ("Demand spike", z > 0, P.spike),
            ("Unusual dip", z <= 0, P.anomaly),
        ):
            part = outliers[mask]
            if len(part):
                fig.add_scatter(
                    x=part["period"],
                    y=part["value"],
                    name=name,
                    mode="markers",
                    marker=dict(color=color, size=9, line=dict(color=P.card, width=1.5)),
                )
    fig.update_layout(template=TEMPLATE_NAME, height=height, yaxis_title=y_title)
    _date_axis(fig)
    return fig


def profile_bars(labels, values, height: int = 280, y_title: str = "Avg units") -> go.Figure:
    """Rounded bars; the highest bar is highlighted in deep teal, the rest in soft aqua-teal."""
    values = list(values)
    top = max(range(len(values)), key=values.__getitem__) if values else -1
    colors = [P.primary if i == top else "#5EEAD4" for i in range(len(values))]
    fig = go.Figure(
        go.Bar(x=list(labels), y=values, marker_color=colors, hovertemplate="%{x}: %{y:,.1f}<extra></extra>")
    )
    fig.update_layout(template=TEMPLATE_NAME, height=height, showlegend=False, yaxis_title=y_title)
    return fig


def histogram(values, nbins: int = 40, height: int = 300, x_title: str = "Units per period") -> go.Figure:
    fig = go.Figure(go.Histogram(x=list(values), nbinsx=nbins, marker_color=P.accent, opacity=0.9))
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
    fig.update_layout(template=TEMPLATE_NAME, height=height, xaxis_title="Month", yaxis_title="Units")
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
    """History (slate), forecast (deep teal, dashed), aqua interval band, backtest predictions (muted slate).

    `forecast` is a ForecastResult; `backtest` a DataFrame with period / forecast / fold columns.
    """
    fig = go.Figure()
    fig.add_scatter(
        x=history.index,
        y=history.values,
        name="Actual demand",
        mode="lines",
        line=dict(color=P.history, width=2, shape="spline", smoothing=0.5),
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
            fillcolor=_rgba(P.interval, 0.45),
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
                line=dict(color=P.comparison, width=1.6, dash="dot"),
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
        line=dict(color=P.forecast, width=2.8, dash="dash"),
        marker=dict(size=5, color=P.forecast),
    )
    _forecast_start(fig, history.index[-1])
    fig.update_layout(template=TEMPLATE_NAME, height=height, yaxis_title="Units")
    _date_axis(fig)
    return fig


def actual_vs_predicted(preds, height: int = 320) -> go.Figure:
    """Backtest: actual vs predicted per fold. preds: period, actual, forecast, fold."""
    fig = go.Figure()
    fig.add_scatter(
        x=preds["period"],
        y=preds["actual"],
        name="Actual",
        mode="lines+markers",
        line=dict(color=P.history, width=2),
        marker=dict(size=5),
    )
    fold_colors = [P.primary, P.accent, "#134E4A", "#5EEAD4", P.slate]
    for i, (fold, part) in enumerate(preds.groupby("fold")):
        fig.add_scatter(
            x=part["period"],
            y=part["forecast"],
            name=f"Predicted (fold {fold})",
            mode="lines+markers",
            line=dict(color=fold_colors[i % len(fold_colors)], width=2, dash="dash"),
            marker=dict(size=5),
        )
    fig.update_layout(template=TEMPLATE_NAME, height=height, yaxis_title="Units")
    _date_axis(fig)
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
        template=TEMPLATE_NAME,
        height=height,
        barmode="group",
        yaxis_tickformat=".0%",
        yaxis_title="WAPE (lower is better)",
        xaxis_title="Backtest fold",
    )
    return fig


def strategy_bars(summary, height: int = 280) -> go.Figure:
    """Median last-fold WAPE per strategy (lower is better)."""
    by_name = {"Naive": P.muted, "Combination (fixed default)": P.primary}
    colors = [
        by_name.get(n, P.accent if n.startswith(("SBA", "TSB")) else P.slate) for n in summary["strategy"]
    ]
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
        xaxis_title="Strategy",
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
        fillcolor=_rgba(P.interval, 0.45),
        name=f"{level:.0%} range",
    )
    fig.add_scatter(
        x=dates,
        y=projection["expected"],
        mode="lines",
        name="Expected stock (no new orders)",
        line=dict(color=P.primary, width=2.6),
    )
    fig.add_hline(
        y=reorder_point,
        line=dict(color=P.warning, dash="dash", width=1.6),
        annotation_text="Reorder point",
        annotation_position="top left",
    )
    fig.add_hline(
        y=safety_stock,
        line=dict(color=P.danger, dash="dot", width=1.4),
        annotation_text="Safety stock",
        annotation_position="bottom left",
    )
    fig.add_hline(y=0, line=dict(color=P.muted, width=1))
    fig.add_vline(
        x=start_date + pd.Timedelta(days=lead_time_days), line=dict(color=P.muted, dash="dot", width=1)
    )
    fig.update_layout(template=TEMPLATE_NAME, height=height, yaxis_title="Units in stock")
    _date_axis(fig)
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
    _date_axis(fig, "Week")
    return fig
