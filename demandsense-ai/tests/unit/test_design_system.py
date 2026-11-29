"""Tests for formatting helpers and design-system HTML builders."""

from __future__ import annotations

import math
import re

import pytest

from demandsense.utils.formatting import compact_number, pct_change, percent
from ui import html
from ui.styles import CSS


# ---------------- formatting ----------------
@pytest.mark.parametrize(
    "value, expected",
    [
        (950, "950"),
        (24_830, "24.8K"),
        (1_000, "1K"),
        (1_250_000, "1.2M"),
        (-3_400, "-3.4K"),
        (2_500_000_000, "2.5B"),
        (12.345, "12.3"),
        (None, "—"),
        (math.nan, "—"),
    ],
)
def test_compact_number(value, expected):
    assert compact_number(value) == expected


def test_percent_and_signed():
    assert percent(0.125) == "12.5%"
    assert percent(0.125, signed=True) == "+12.5%"
    assert percent(-0.03, signed=True) == "-3.0%"
    assert percent(None) == "—"


def test_pct_change_handles_zero_baseline():
    assert pct_change(110, 100) == pytest.approx(0.10)
    assert pct_change(5, 0) is None  # undefined, never shown as 0%


# ---------------- sparkline ----------------
def test_smooth_path_passes_through_every_point():
    pts = [(0, 10), (10, 0), (20, 5), (30, 2)]
    d = html.smooth_path(pts)
    assert d.startswith("M0.00,10.00")
    for x, y in pts[1:]:
        assert f"{x:.2f},{y:.2f}" in d
    assert d.count("C") == len(pts) - 1


def test_smooth_path_needs_two_points():
    with pytest.raises(ValueError):
        html.smooth_path([(0, 0)])


def test_sparkline_empty_for_short_series_and_unique_gradient_ids():
    assert html.sparkline_svg([5]) == ""
    a, b = html.sparkline_svg([1, 2, 3]), html.sparkline_svg([3, 2, 1])
    ids = re.findall(r'id="(dsg\d+)"', a + b)
    assert len(ids) == 2 and ids[0] != ids[1]


def test_sparkline_flat_series_does_not_divide_by_zero():
    assert "<path" in html.sparkline_svg([4, 4, 4])


# ---------------- delta pill ----------------
def test_delta_pill_direction_and_colour_class():
    assert 'class="ds-delta up"' in html.delta_pill(0.125) and "12.5%" in html.delta_pill(0.125)
    assert 'class="ds-delta down"' in html.delta_pill(-0.08) and "8.0%" in html.delta_pill(-0.08)
    assert 'class="ds-delta flat"' in html.delta_pill(0.001)
    assert html.delta_pill(None) == ""


# ---------------- cards, pills, bars, tables ----------------
def test_kpi_card_escapes_text_and_omits_missing_parts():
    out = html.kpi_card("<b>Units</b>", "24.8K")
    assert "&lt;b&gt;Units&lt;/b&gt;" in out
    assert "ds-spark" not in out and "ds-kpi-foot" not in out
    full = html.kpi_card("Units", "24.8K", change=0.1, comparison="vs prior 4 weeks", spark=[1, 3, 2])
    assert "ds-spark" in full and "ds-delta up" in full and "vs prior 4 weeks" in full


def test_unknown_icon_and_status_kind_raise():
    with pytest.raises(KeyError):
        html.icon_svg("nope")
    with pytest.raises(ValueError):
        html.status_pill("x", "loud")


def test_every_icon_renders():
    for name in html.ICON_NAMES:
        assert html.icon_svg(name).startswith("<svg")


def test_ranked_bars_scale_to_largest_value():
    out = html.ranked_bars([("A", 200), ("B", 50)])
    assert "width:100.0%" in out and "width:25.0%" in out
    assert html.ranked_bars([]) == ""


def test_html_table_escapes_cells_but_keeps_pill_html():
    pill = html.status_pill("Reorder", "risk")
    out = html.html_table(
        ["Product", "Units", "Status"], [["<x>", "1,200", pill]], numeric=["Units"], raw_html=["Status"]
    )
    assert "&lt;x&gt;" in out
    assert 'class="ds-pill risk"' in out
    assert '<td class="num">1,200</td>' in out


def test_css_uses_palette_and_defines_components():
    for cls in (
        ".ds-kpi",
        ".ds-delta.up",
        ".ds-delta.down",
        ".ds-pill",
        ".ds-rank",
        ".ds-table",
        ".ds-spark",
    ):
        assert cls in CSS
    assert "#F1F5F4" in CSS and "#0F766E" in CSS and "#172B2B" in CSS


def test_css_never_overrides_icon_font():
    """Regression: a font rule on every Streamlit class turned sidebar icons into words."""
    assert '[class*="st-"]' not in CSS
    assert "Material Symbols Rounded" in CSS and "!important" in CSS


def test_page_content_clears_the_top_bar():
    """Regression: with the sidebar collapsed, the top bar covered the page eyebrow label."""
    import re

    pad = float(re.search(r"\.block-container \{ padding-top: ([\d.]+)rem", CSS).group(1))
    assert pad >= 4.0
    assert '[data-testid="stHeader"]' in CSS


def _contrast(a: str, b: str) -> float:
    def lum(h: str) -> float:
        c = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_key_text_colours_meet_wcag_aa():
    from demandsense.config import PALETTE as P
    from ui import styles

    pairs = [
        (P.text, P.card),
        (P.text, P.background),
        (P.muted, P.card),
        ("#FFFFFF", P.primary),  # primary button
        ("#042F2C", P.accent),  # primary button hover
        (P.sidebar_text, P.sidebar),
        (P.sidebar_muted, P.sidebar),
        (P.slate, P.background),  # page subtitle
        (styles.TEXT_GOOD, P.card),
        (styles.TEXT_WARN, P.card),
        (styles.TEXT_RISK, P.card),
    ]
    for fg, bg in pairs:
        assert _contrast(fg, bg) >= 4.5, f"{fg} on {bg} is {_contrast(fg, bg):.2f}:1"
