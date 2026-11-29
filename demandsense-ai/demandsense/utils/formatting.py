"""Number formatting for KPI cards and tables.

Pure functions (no UI imports) so they are easy to test.
"""

from __future__ import annotations

import math

_SUFFIXES = ((1e9, "B"), (1e6, "M"), (1e3, "K"))


def compact_number(value: float | int | None, decimals: int = 1) -> str:
    """24_830 -> '24.8K', 1_250_000 -> '1.3M', 950 -> '950'. None/NaN -> '—'."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    sign = "-" if value < 0 else ""
    v = abs(float(value))
    for threshold, suffix in _SUFFIXES:
        if v >= threshold:
            text = f"{v / threshold:.{decimals}f}".rstrip("0").rstrip(".")
            return f"{sign}{text}{suffix}"
    if v.is_integer() or v >= 100:
        return f"{sign}{round(v):,}"
    return f"{sign}{v:,.{decimals}f}"


def percent(value: float | None, decimals: int = 1, signed: bool = False) -> str:
    """0.125 -> '12.5%'. With signed=True: '+12.5%' / '-3.0%'. None/NaN -> '—'."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    text = f"{value * 100:.{decimals}f}%"
    return f"+{text}" if signed and value > 0 else text


def pct_change(current: float, previous: float) -> float | None:
    """Relative change; None when the previous value is zero (undefined)."""
    if previous == 0 or previous is None:
        return None
    return (current - previous) / abs(previous)
