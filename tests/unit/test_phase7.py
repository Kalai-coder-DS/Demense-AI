"""Phase 7: product insights, report assembly and PDF rendering."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from demandsense.analysis.product_insights import (
    compare_products,
    insights,
    product_profile,
    variability_label,
)
from demandsense.reporting import report_data as R
from demandsense.reporting.pdf_report import pdf_text, render_pdf


def _tx(weeks=110, growth=0.0, season=0.0, noise=2.0, product="P", seed=0):
    rng = np.random.default_rng(seed)
    start = pd.Timestamp("2022-01-03")
    rows = []
    for i in range(weeks):
        day = start + pd.Timedelta(days=7 * i + 2)
        level = 100 + growth * i + season * np.sin(2 * np.pi * (day.month - 3) / 12)
        rows.append((day, product, max(0.0, level + rng.normal(0, noise)), "Item " + product))
    rows.append((start + pd.Timedelta(days=7 * weeks - 1), product, 1.0, "Item " + product))  # ends Sunday
    df = pd.DataFrame(rows, columns=["date", "product_id", "quantity", "product_name"])
    df["product_id"] = df["product_id"].astype("category")
    return df


# ---------------------------------------------------------------- product insights
def test_profile_basic_numbers():
    df = _tx()
    p = product_profile(df, "P")
    assert p.name == "Item P" and p.share == pytest.approx(1.0)
    assert len(p.weekly) == 110 and p.pattern == "Smooth"
    assert p.cv is not None and p.cv < 0.1 and variability_label(p.cv) == "Stable"
    with pytest.raises(ValueError):
        product_profile(df, "MISSING")


def test_insights_detect_growth_and_seasonal_peak():
    p = product_profile(_tx(growth=1.5, season=30), "P")
    assert p.trend == "Increasing" and p.best_month in {"May", "Jun", "Jul"}
    text = " ".join(s for _, s in insights(p, forecast_change=0.1))
    assert "Demand is increasing" in text and "Seasonal peak" in text and "forecast" in text


def test_insights_flag_decline_and_label_kinds():
    p = product_profile(_tx(growth=-0.8), "P")
    items = insights(p)
    assert items[0][0] == "risk" and "decreasing" in items[0][1]
    assert all(kind in {"good", "warn", "risk", "info", "neutral"} for kind, _ in items)


def test_seasonal_index_is_not_fooled_by_trend():
    """Regression: plain monthly averages put the 'peak' late in the year when demand grows."""
    from demandsense.analysis.product_insights import seasonal_index

    idx = pd.date_range("2020-01-01", periods=48, freq="MS")
    seasonal = 1 + 0.3 * np.sin(2 * np.pi * (idx.month - 3) / 12)  # true peak in June
    monthly = pd.Series((100 + 4 * np.arange(48)) * seasonal, index=idx)  # strong growth
    si = seasonal_index(monthly)
    assert max(si, key=si.get) == "Jun" and min(si, key=si.get) == "Dec"
    assert np.mean(list(si.values())) == pytest.approx(1.0)
    assert seasonal_index(monthly.iloc[:20]) == {}


def test_variability_thresholds():
    assert variability_label(0.3) == "Stable"
    assert variability_label(0.8) == "Moderately variable"
    assert variability_label(1.5) == "Highly variable"
    assert variability_label(None) == "Unknown"


def test_compare_products():
    df = pd.concat([_tx(product="A"), _tx(product="B", seed=1, growth=1)], ignore_index=True)
    df["product_id"] = df["product_id"].astype("category")
    table, weekly = compare_products(df, ["A", "B"])
    assert table["product_id"].tolist() == ["A", "B"] and table["share"].sum() == pytest.approx(1)
    assert list(weekly.columns) == ["A", "B"]


# ---------------------------------------------------------------- report sections
def test_optional_sections_are_skipped_without_inputs():
    assert R.quality_section(None, None) is None
    assert R.forecast_section(None) is None and R.evaluation_section({}) is None
    assert R.inventory_section([], 0.95) is None
    content = R.build_report("x.csv", "", [None, R.Section("Kept")])
    assert [s.title for s in content.sections] == ["Kept"]


def test_dataset_and_inventory_sections_use_given_values():
    df = _tx(weeks=20)
    s = R.dataset_section(df, "x.csv", {"date": "Date", "product_id": "SKU"})
    assert "21 cleaned rows" in s.paragraphs[0] and s.tables[0].rows[0] == ["date", "Date"]
    inv = R.inventory_section(
        [
            {
                "product_id": "A",
                "current_stock": 10,
                "reorder_point": 20.0,
                "safety_stock": 5,
                "days_of_cover": 3.0,
                "stockout_risk": None,
                "suggested_order": 30,
                "status": "Reorder now",
            }
        ],
        0.95,
    )
    assert inv.tables[0].rows[0][5] == "n/a" and inv.tables[0].rows[0][-1] == "Reorder now"


# ---------------------------------------------------------------- PDF
def test_pdf_text_is_safe_for_helvetica_and_markup():
    assert pdf_text("σ × √L ≥ 2 – a <b> & c") == "sigma x sqrtL &gt;= 2 - a &lt;b&gt; &amp; c"
    assert pdf_text("日本") == "??"  # unsupported characters never break the build


def test_render_pdf_with_chart_and_tables():
    df = _tx(weeks=60)
    weekly = df.groupby(pd.Grouper(key="date", freq="W-MON"))["quantity"].sum()
    section = R.Section(
        "Demand",
        ["Weekly demand σ test – ok"],
        [R.ReportTable("T", ["A", "B"], [["1", "2"]])],
        R.ReportChart("Weekly", {"Units": weekly}),
    )
    pdf = render_pdf(R.build_report("sample.csv", "UK", [section]))
    assert pdf.startswith(b"%PDF-") and len(pdf) > 2000
    pypdf = pytest.importorskip("pypdf")
    import io

    text = "".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(pdf)).pages)
    assert "DemandSense AI report" in text and "sigma test - ok" in text and "filters: UK" in text
