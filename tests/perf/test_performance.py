"""Performance tests on large synthetic data. Opt-in: `pytest -m perf`.

Thresholds are generous (several times what a 2-core cloud machine needs) so they
catch real regressions, such as accidental row-by-row Python loops, without being flaky.
"""

from __future__ import annotations

import io
import time

import numpy as np
import pandas as pd
import pytest

from demandsense.analysis import eda
from demandsense.analysis.demand_class import product_patterns
from demandsense.ingestion.loader import read_csv_bytes, read_file
from demandsense.ingestion.schema_mapping import suggest_mapping
from demandsense.processing.aggregation import aggregate_demand
from demandsense.processing.cleaning import clean
from demandsense.processing.standardize import standardize
from demandsense.validation.checks import validate

pytestmark = pytest.mark.perf


def _transactions(n: int, products: int = 4000) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    return pd.DataFrame(
        {
            "InvoiceDate": (
                pd.Timestamp("2009-12-01") + pd.to_timedelta(rng.integers(0, 740 * 24 * 60, n), unit="min")
            ).strftime("%Y-%m-%d %H:%M"),
            "StockCode": rng.choice([str(c) for c in range(20000, 20000 + products)], n),
            "Quantity": rng.integers(-5, 50, n),
            "Price": rng.random(n) * 10,
            "Country": rng.choice(["United Kingdom", "France", "Germany"], n),
        }
    )


@pytest.fixture(scope="module")
def million():
    return _transactions(1_000_000)


def _timed(fn):
    t = time.perf_counter()
    out = fn()
    return out, time.perf_counter() - t


def test_pipeline_one_million_rows(million):
    std, t_std = _timed(lambda: standardize(million, suggest_mapping(million.columns)))
    report, t_val = _timed(lambda: validate(million, std))
    res, t_clean = _timed(lambda: clean(std))
    _, t_agg = _timed(lambda: aggregate_demand(res.data, "W"))
    assert res.reconciles() and report.usable_rows == len(million)
    assert t_std + t_val + t_clean + t_agg < 60, (t_std, t_val, t_clean, t_agg)


def test_analysis_one_million_rows(million):
    df = clean(standardize(million, suggest_mapping(million.columns))).data
    _, t_kpi = _timed(lambda: eda.compute_kpis(df))
    _, t_pat = _timed(lambda: product_patterns(df, "W"))
    assert t_kpi < 10 and t_pat < 45, (t_kpi, t_pat)


def test_csv_load_of_about_40mb_is_quick():
    content = _transactions(700_000).to_csv(index=False).encode()
    assert len(content) > 30 * 1024**2
    loaded, t = _timed(lambda: read_csv_bytes(content, "big.csv"))
    assert loaded.df.shape[0] == 700_000 and t < 30, t


def test_excel_load_of_100k_rows():
    buf = io.BytesIO()
    _transactions(100_000).to_excel(buf, index=False, engine="openpyxl")
    loaded, t = _timed(lambda: read_file(buf.getvalue(), "big.xlsx"))
    assert loaded.df.shape[0] == 100_000 and t < 60, t
