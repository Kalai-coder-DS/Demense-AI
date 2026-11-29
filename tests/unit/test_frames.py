import pandas as pd
import pytest

from ui.frames import arrow_safe

RAW = pd.DataFrame({"StockCode": [85123, "79323P", None, 21212], "Quantity": [1, 2, 3, 4]})


def test_mixed_type_column_becomes_text():
    safe = arrow_safe(RAW)
    assert list(safe["StockCode"].dropna()) == ["85123", "79323P", "21212"]
    assert safe["StockCode"].isna().sum() == 1
    assert safe["Quantity"].dtype == RAW["Quantity"].dtype  # other columns untouched
    assert RAW["StockCode"].iloc[0] == 85123  # original not modified


def test_arrow_can_serialise_the_result():
    pa = pytest.importorskip("pyarrow")
    with pytest.raises((pa.ArrowInvalid, pa.ArrowTypeError)):
        pa.Table.from_pandas(RAW)  # the error seen on the laptop with the Excel file
    pa.Table.from_pandas(arrow_safe(RAW))
