"""Chart-style tests. Skipped when Plotly is not installed."""

from __future__ import annotations

import pytest

pytest.importorskip("plotly")
from ui import charts  # noqa: E402


def test_smooth_line_uses_spline_and_fills_first_series_only():
    fig = charts.smooth_line(["a", "b", "c"], {"Actual": [1, 2, 3], "Forecast": [2, 3, 4]})
    assert [t.line.shape for t in fig.data] == ["spline", "spline"]
    assert fig.data[0].fill == "tozeroy" and fig.data[1].fill is None


def test_bars_are_rounded_and_donut_is_thin():
    assert charts.rounded_bars(["a"], [1]).layout.template.layout.barcornerradius == 8
    assert charts.donut(["x", "y"], [1, 2]).data[0].hole == pytest.approx(0.64)


def test_charts_plot_exactly_the_values_given():
    fig = charts.rounded_bars(["a", "b"], [5, 7])
    assert list(fig.data[0].y) == [5, 7]
