"""Shared test fixtures. Small hand-written frames with known, countable problems."""

from __future__ import annotations

import pandas as pd
import pytest

RETAIL_MAPPING = {
    "date": "InvoiceDate",
    "product_id": "StockCode",
    "quantity": "Quantity",
    "product_name": "Description",
    "unit_price": "Price",
    "region": "Country",
}


@pytest.fixture
def messy_retail() -> pd.DataFrame:
    """10 rows. Known issues:
    row 2  : '85123a ' -> same product as 85123A (inconsistent ID)
    row 3  : exact duplicate of row 0
    row 4  : negative quantity (-2) — a return
    row 5  : unparseable date
    row 6  : missing product ID
    row 7  : non-numeric quantity 'abc'
    row 8  : quantity written with thousands separator '1,200' (valid)
    row 9  : zero quantity (valid)
    """
    return pd.DataFrame(
        {
            "InvoiceDate": ["2010-12-01 08:26", "2010-12-01 09:00", "2010-12-01 08:30", "2010-12-01 08:26",
                            "2010-12-02 09:00", "not a date", "2010-12-13 10:00", "2010-12-14 10:00",
                            "2010-12-15 10:00", "2010-12-20 10:00"],
            "StockCode": ["85123A", "71053", "85123a ", "85123A", "71053", "71053", None, "22752",
                          "22752", "22752"],
            "Description": ["HEART", "LANTERN", "HEART", "HEART", "LANTERN", "LANTERN", "X", "SET", "SET",
                            "SET"],
            "Quantity": ["6", "4", "6", "6", "-2", "4", "1", "abc", "1,200", "0"],
            "Price": [2.55, 3.39, 2.55, 2.55, 3.39, 3.39, 1.0, 7.65, 7.65, 7.65],
            "Country": ["UK", "UK", "UK", "UK", "France", "UK", "UK", "UK", "UK", "UK"],
        }
    )  # fmt: skip
