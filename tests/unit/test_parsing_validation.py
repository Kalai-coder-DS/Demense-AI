"""Parsing, standardisation and validation-report tests."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from demandsense.processing.parsing import normalize_ids, parse_dates, parse_flag, parse_numeric
from demandsense.processing.standardize import standardize
from demandsense.validation.checks import validate
from demandsense.validation.profile import profile_columns, summarize
from tests.conftest import RETAIL_MAPPING


# ---------------- parsing ----------------
def test_dayfirst_detected_when_only_dayfirst_parses_all():
    p = parse_dates(pd.Series(["01/12/2010", "13/12/2010", "25/12/2010"]))
    assert p.mode_used == "dayfirst" and not p.invalid.any()
    assert p.values.iloc[0] == pd.Timestamp("2010-12-01")


def test_ambiguous_dates_are_flagged():
    p = parse_dates(pd.Series(["01/02/2024", "03/04/2024", "05/06/2024"]))
    assert p.ambiguous


def test_explicit_date_mode_overrides_detection():
    p = parse_dates(pd.Series(["01/02/2024"]), mode="dayfirst")
    assert p.values.iloc[0] == pd.Timestamp("2024-02-01")


def test_missing_vs_invalid_dates_are_distinguished():
    p = parse_dates(pd.Series(["2024-01-01", "", None, "nonsense"]))
    assert p.missing.tolist() == [False, True, True, False]
    assert p.invalid.tolist() == [False, False, False, True]


def test_mixed_date_and_datetime_strings_all_parse():
    p = parse_dates(pd.Series(["2024-02-29 08:26", "2024-02-29", "2024-03-01 17:00"]))
    assert not p.invalid.any()
    assert p.values.iloc[1] == pd.Timestamp("2024-02-29")


def test_native_and_timezone_aware_datetimes():
    s = pd.Series(pd.to_datetime(["2024-01-01 10:00"]).tz_localize("UTC"))
    p = parse_dates(s)
    assert p.mode_used == "native" and p.values.dt.tz is None


def test_parse_numeric_thousands_and_invalid():
    vals, bad = parse_numeric(pd.Series(["1,200", "3.5", "abc", "", None, "-2"]))
    assert vals.iloc[0] == 1200 and vals.iloc[1] == 3.5 and vals.iloc[5] == -2
    assert bad.tolist() == [False, False, True, False, False, False]


def test_normalize_ids():
    out = normalize_ids(pd.Series([" 85123a", "85123A", "123.0", "", None]))
    assert out.iloc[0] == out.iloc[1] == "85123A"
    assert out.iloc[2] == "123"
    assert out.iloc[3:].isna().all()
    assert normalize_ids(pd.Series([1.0, 2.0])).tolist() == ["1", "2"]


def test_parse_flag():
    vals, bad = parse_flag(pd.Series(["Yes", "no", "1", "0.0", "maybe", None]))
    assert vals.tolist()[:4] == [1.0, 0.0, 1.0, 0.0]
    assert bad.tolist() == [False, False, False, False, True, False]


# ---------------- standardisation + report ----------------
@pytest.fixture
def std(messy_retail):
    return standardize(messy_retail, RETAIL_MAPPING)


def test_standardize_flags_known_problems(std):
    f = std.flags
    assert f["date_invalid"].tolist() == [i == 5 for i in range(10)]
    assert f["product_missing"].tolist() == [i == 6 for i in range(10)]
    assert f["quantity_invalid"].tolist() == [i == 7 for i in range(10)]
    assert f["quantity_negative"].tolist() == [i == 4 for i in range(10)]
    assert f["exact_duplicate"].tolist() == [i == 3 for i in range(10)]
    assert f["quantity_zero"].sum() == 1
    assert std.data.loc[8, "quantity"] == 1200
    assert std.id_variants == {"85123A": ["85123A", "85123a"]}


def test_standardize_does_not_modify_raw(messy_retail):
    before = messy_retail.copy()
    standardize(messy_retail, RETAIL_MAPPING)
    pd.testing.assert_frame_equal(messy_retail, before)


def test_validation_report_counts(messy_retail, std):
    report = validate(messy_retail, std, today=date(2025, 1, 1))
    counts = {i.code: i.count for i in report.issues}
    assert counts["date_invalid"] == 1
    assert counts["product_missing"] == 1
    assert counts["quantity_invalid"] == 1
    assert counts["quantity_negative"] == 1
    assert counts["exact_duplicate"] == 1
    assert counts["product_inconsistent"] == 1
    assert counts["quantity_zero"] == 1
    assert "date_future" not in counts
    assert report.usable_rows == 7 and report.n_products == 3 and report.can_process
    assert [i.severity for i in report.issues] == sorted(
        (i.severity for i in report.issues), key=["error", "warning", "info"].index
    )


def test_future_dates_are_warned(messy_retail, std):
    report = validate(messy_retail, std, today=date(2010, 12, 10))
    assert {i.code: i.count for i in report.issues}["date_future"] == 4


def test_no_usable_rows_is_an_error():
    raw = pd.DataFrame({"d": ["x", "y"], "p": ["A", "B"], "q": [1, 2]})
    std = standardize(raw, {"date": "d", "product_id": "p", "quantity": "q"})
    report = validate(raw, std)
    assert not report.can_process and report.issues[0].code == "no_usable_rows"


def test_profile_and_summary(messy_retail):
    s = summarize(messy_retail)
    assert (s.rows, s.columns, s.duplicate_rows, s.missing_cells) == (10, 6, 1, 1)
    prof = profile_columns(messy_retail)
    assert prof.set_index("Column").loc["Price", "Type"] == "decimal"
    assert prof.set_index("Column").loc["StockCode", "Non-null"] == 9
