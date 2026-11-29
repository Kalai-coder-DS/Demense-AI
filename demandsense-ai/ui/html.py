"""HTML builders for design-system components (pure, no Streamlit import).

Every builder returns an HTML string. All user-supplied text is escaped.
ui/components.py renders these strings inside Streamlit; tests and the
static design preview use them directly.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from html import escape

from demandsense.config import PALETTE as P
from demandsense.utils.formatting import percent

# --------------------------------------------------------------------------
# Icons: small stroke icons (24x24 viewBox), drawn with currentColor
# --------------------------------------------------------------------------
_ICON_PATHS: dict[str, str] = {
    "units": '<path d="M21 8l-9-5-9 5v8l9 5 9-5V8z"/><path d="M3 8l9 5 9-5"/><path d="M12 13v8"/>',
    "revenue": '<circle cx="12" cy="12" r="9"/><path d="M14.8 9.3c-.6-.9-1.6-1.3-2.8-1.3-1.5 0-2.7.8'
    '-2.7 2s1.2 1.7 2.7 2 2.7.8 2.7 2-1.2 2-2.7 2c-1.2 0-2.2-.5-2.8-1.4"/>'
    '<path d="M12 6.5V8M12 16v1.5"/>',
    "trend": '<polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/>',
    "activity": '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
    "alert": '<path d="M12 3l10 18H2L12 3z"/><path d="M12 10v4"/><path d="M12 17.5h.01"/>',
    "store": '<path d="M3 9l1.5-5h15L21 9"/><path d="M4 9v11h16V9"/><path d="M9 20v-6h6v6"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "layers": '<path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 13l9 5 9-5"/>',
    "upload": '<path d="M12 16V4"/><path d="M7 9l5-5 5 5"/><path d="M4 20h16"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.5 2.5L16 9.5"/>',
    "database": '<ellipse cx="12" cy="5.5" rx="8" ry="2.5"/><path d="M4 5.5v13c0 1.4 3.6 2.5 8 2.5s8-1.1'
    ' 8-2.5v-13"/><path d="M4 12c0 1.4 3.6 2.5 8 2.5s8-1.1 8-2.5"/>',
    "file": '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>',
    "box": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M3 11h18M9 4h6l2 3H7z"/>',
}

ICON_NAMES = tuple(_ICON_PATHS)


def icon_svg(name: str) -> str:
    if name not in _ICON_PATHS:
        raise KeyError(f"Unknown icon '{name}'. Available: {', '.join(ICON_NAMES)}")
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_ICON_PATHS[name]}</svg>'
    )


def _hex_to_rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def icon_chip(name: str, color: str = P.primary) -> str:
    """Round tinted chip with a coloured icon (as in the reference KPI cards)."""
    return (
        f'<span class="ds-chip" style="background:{_hex_to_rgba(color, 0.15)};color:{color}">'
        f"{icon_svg(name)}</span>"
    )


# --------------------------------------------------------------------------
# Sparkline: smooth curve (Catmull-Rom converted to cubic Bezier) + soft area
# --------------------------------------------------------------------------
_ids = itertools.count()


def smooth_path(points: Sequence[tuple[float, float]]) -> str:
    """SVG path data for a smooth curve passing through every point."""
    if len(points) < 2:
        raise ValueError("A curve needs at least two points")
    d = f"M{points[0][0]:.2f},{points[0][1]:.2f}"
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1, p2 = points[i], points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{c1[0]:.2f},{c1[1]:.2f} {c2[0]:.2f},{c2[1]:.2f} {p2[0]:.2f},{p2[1]:.2f}"
    return d


def sparkline_svg(values: Sequence[float], color: str = P.primary, width: int = 110, height: int = 38) -> str:
    """Tiny smooth trend line. Returns '' when there are fewer than 2 values."""
    vals = [float(v) for v in values if v is not None]
    if len(vals) < 2:
        return ""
    pad = 3
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    step = (width - 2 * pad) / (len(vals) - 1)
    pts = [(pad + i * step, height - pad - (v - lo) / span * (height - 2 * pad)) for i, v in enumerate(vals)]
    line = smooth_path(pts)
    area = f"{line} L{pts[-1][0]:.2f},{height} L{pts[0][0]:.2f},{height} Z"
    gid = f"dsg{next(_ids)}"
    return (
        f'<svg class="ds-spark" viewBox="0 0 {width} {height}" preserveAspectRatio="none" aria-hidden="true">'
        f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{color}" stop-opacity="0.22"/>'
        f'<stop offset="100%" stop-color="{color}" stop-opacity="0"/></linearGradient></defs>'
        f'<path d="{area}" fill="url(#{gid})" stroke="none"/>'
        f'<path d="{line}" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/></svg>'
    )


# --------------------------------------------------------------------------
# Delta pill
# --------------------------------------------------------------------------
_ARROW_UP = '<svg viewBox="0 0 12 12" fill="currentColor"><path d="M6 2l4 5H7.2v3H4.8V7H2z"/></svg>'
_ARROW_DOWN = '<svg viewBox="0 0 12 12" fill="currentColor"><path d="M6 10L2 5h2.8V2h2.4v3H10z"/></svg>'


def delta_pill(change: float | None, flat_threshold: float = 0.005) -> str:
    """Rounded pill: teal ▲ for increase, coral ▼ for decrease.

    `change` is a fraction (0.125 = +12.5%). None -> '' (nothing shown,
    because an undefined change must not be displayed as 0%).
    """
    if change is None:
        return ""
    if abs(change) < flat_threshold:
        return f'<span class="ds-delta flat">{percent(0.0)}</span>'
    kind, arrow = ("up", _ARROW_UP) if change > 0 else ("down", _ARROW_DOWN)
    return f'<span class="ds-delta {kind}">{arrow}{percent(abs(change))}</span>'


# --------------------------------------------------------------------------
# KPI card
# --------------------------------------------------------------------------
def kpi_card(
    label: str,
    value: str,
    icon: str = "units",
    color: str = P.primary,
    change: float | None = None,
    comparison: str = "",
    spark: Sequence[float] | None = None,
) -> str:
    """KPI card: icon chip + label, big value, sparkline, delta pill + comparison text."""
    spark_html = sparkline_svg(spark, color) if spark is not None else ""
    foot = delta_pill(change)
    if comparison:
        foot += f"<span>{escape(comparison)}</span>"
    foot_html = f'<div class="ds-kpi-foot">{foot}</div>' if foot else ""
    return (
        f'<div class="ds-card ds-kpi" style="--ds-accent:{color}">'
        f'<div class="ds-card-head">{icon_chip(icon, color)}'
        f'<span class="ds-kpi-label">{escape(label)}</span></div>'
        f'<div class="ds-kpi-row"><span class="ds-kpi-value">{escape(value)}</span>{spark_html}</div>'
        f"{foot_html}</div>"
    )


# --------------------------------------------------------------------------
# Info card, status pill, ranked bars, table
# --------------------------------------------------------------------------
def info_card(title: str, body: str, icon: str | None = None, color: str = P.primary) -> str:
    chip = icon_chip(icon, color) if icon else ""
    return (
        f'<div class="ds-card"><div class="ds-card-head">{chip}'
        f'<p class="ds-card-title">{escape(title)}</p></div>'
        f'<p class="ds-card-body">{escape(body)}</p></div>'
    )


STATUS_KINDS = ("good", "warn", "risk", "info", "neutral")


def status_pill(text: str, kind: str = "neutral") -> str:
    if kind not in STATUS_KINDS:
        raise ValueError(f"kind must be one of {STATUS_KINDS}")
    return f'<span class="ds-pill {kind}">{escape(text)}</span>'


def ranked_bars(
    items: Sequence[tuple[str, float]],
    color: str = P.primary,
    value_format=lambda v: f"{v:,.0f}",
) -> str:
    """Horizontal pill bars scaled to the largest value (like 'Top Pages')."""
    if not items:
        return ""
    top = max(v for _, v in items) or 1.0
    rows = []
    for label, v in items:
        width = max(0.0, min(100.0, v / top * 100))
        rows.append(
            f'<span class="ds-rank-label" title="{escape(label)}">{escape(label)}</span>'
            f'<div class="ds-rank-track"><div class="ds-rank-fill" '
            f'style="width:{width:.1f}%;background:{color}"></div></div>'
            f'<span class="ds-rank-value">{escape(value_format(v))}</span>'
        )
    return f'<div class="ds-rank">{"".join(rows)}</div>'


def html_table(
    columns: Sequence[str],
    rows: Sequence[Sequence[object]],
    numeric: Sequence[str] = (),
    raw_html: Sequence[str] = (),
) -> str:
    """Clean table. Columns in `raw_html` hold pre-built HTML (e.g. status pills);
    every other cell is escaped."""
    head = "".join(f'<th class="{"num" if c in numeric else ""}">{escape(c)}</th>' for c in columns)
    body = []
    for row in rows:
        cells = []
        for col, val in zip(columns, row, strict=True):
            content = str(val) if col in raw_html else escape(str(val))
            cells.append(f'<td class="{"num" if col in numeric else ""}">{content}</td>')
        body.append(f"<tr>{''.join(cells)}</tr>")
    return (
        '<div class="ds-table-wrap"><table class="ds-table">'
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"
    )
