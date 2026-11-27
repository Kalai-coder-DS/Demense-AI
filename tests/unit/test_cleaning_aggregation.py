"""Cleaning-log, reconciliation, aggregation and filtering tests."""

from __future__ import annotations

import pandas as pd
import pytest

from demandsense.exceptions import DataValidationError
from demandsense.processing.aggregation import aggregate_demand, filter_data, period_start
from demandsense.processing.cleaning import CleaningOptions, clean
from demandsense.processing.standardize import standardize
from tests.conftest import RETAIL_MAPPING


@pytest.fixture
def std(messy_retail):
    return standardize(messy_retail, RETAIL_MAPPING)


def test_default_cleaning_removes_only_flagged_rows_and_logs_each_step(std):
    res = clean(std)
    removed = {e.step: e.rows_removed for e in res.log}
    assert removed["Remove rows without a valid date"] == 1
    assert removed["Remove rows without a product ID"] == 1
    assert removed["Remove rows without a numeric quantity"] == 1
    assert removed["Drop exact duplicate rows"] == 1
    assert removed["Exclude negative quantities"] == 1
    assert res.final_rows == 5 and res.raw_rows == 10
    assert res.reconciles()


def test_reconciliation_arithmetic(std):
    res = clean(std)
    # raw numeric units: 6+4+6+6-2+4+1+1200+0 = 1225
    # removed: 4 (bad date) + 1 (no product) + 6 (duplicate) - 2 (negative)
    assert res.raw_units == 1225
    assert res.final_units == 1225 - (4 + 1 + 0 + 6 - 2)


def test_keeping_negatives_and_duplicates(std):
    res = clean(std, CleaningOptions(drop_exact_duplicates=False, negative_quantities="keep"))
    assert res.final_rows == 7
    assert (res.data["quantity"] < 0).sum() == 1
    assert res.reconciles()


def test_sales_amount_is_derived_and_logged(std):
    res = clean(std)
    assert (res.data["sales_amount"] == res.data["quantity"] * res.data["unit_price"]).all()
    assert any("Derive sales amount" in e.step for e in res.log)
    assert "sales_amount" not in clean(std, CleaningOptions(derive_sales_amount=False)).data.columns


def test_inconsistent_ids_merge_into_one_product(std):
    res = clean(std)
    assert set(res.data["product_id"].astype(str)) == {"85123A", "71053", "22752"}


def test_missing_store_is_labelled_not_dropped():
    raw = pd.DataFrame({"d": ["2024-01-01", "2024-01-02"], "p": ["A", "A"], "q": [1, 2], "s": ["S1", None]})
    res = clean(standardize(raw, {"date": "d", "product_id": "p", "quantity": "q", "store": "s"}))
    assert res.final_rows == 2 and set(res.data["store"]) == {"S1", "UNKNOWN"}


def test_all_rows_invalid_raises():
    raw = pd.DataFrame({"d": ["x"], "p": ["A"], "q": [1]})
    with pytest.raises(DataValidationError):
        clean(standardize(raw, {"date": "d", "product_id": "p", "quantity": "q"}))


def test_invalid_option_rejected():
    with pytest.raises(ValueError):
        CleaningOptions(negative_quantities="maybe")


# ---------------- aggregation ----------------
def test_period_start_weeks_begin_monday_and_months_on_first():
    d = pd.Series(
        pd.to_datetime(["2024-01-07 23:00", "2024-01-08 01:00", "2024-02-29 00:00"])
    )  # Sun, Mon, Thu
    assert period_start(d, "W").tolist() == [pd.Timestamp("2024-01-01"), pd.Timestamp("2024-01-08"),
                                             pd.Timestamp("2024-02-26")]  # fmt: skip
    assert period_start(d, "M").tolist()[2] == pd.Timestamp("2024-02-01")
    assert period_start(d, "D").tolist()[0] == pd.Timestamp("2024-01-07")
    with pytest.raises(ValueError):
        period_start(d, "Q")


@pytest.mark.parametrize("freq", ["D", "W", "M"])
def test_aggregation_preserves_total_units(std, freq):
    data = clean(std).data
    agg = aggregate_demand(data, freq)
    assert agg["quantity"].sum() == data["quantity"].sum()
    assert agg["records"].sum() == len(data)
    assert not agg.duplicated(["period", "product_id"]).any()


def test_weekly_values(std):
    agg = aggregate_demand(clean(std).data, "W").set_index(["period", "product_id"])["quantity"]
    assert agg[(pd.Timestamp("2010-11-29"), "85123A")] == 12  # rows 0 and 2 (row 3 was a duplicate)
    assert agg[(pd.Timestamp("2010-12-13"), "22752")] == 1200


def test_aggregate_by_missing_column_raises(std):
    with pytest.raises(DataValidationError):
        aggregate_demand(clean(std).data, "W", by=["store"])


def test_filter_data_inclusive_end_and_products(std):
    data = clean(std).data
    out = filter_data(data, pd.Timestamp("2010-12-01"), pd.Timestamp("2010-12-01"))
    assert len(out) == 3  # end date is inclusive even though rows have times
    assert set(filter_data(data, products=["22752"])["product_id"].astype(str)) == {"22752"}
    assert len(filter_data(data)) == len(data)
