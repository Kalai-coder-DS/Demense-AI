"""Loader and column-mapping tests."""

from __future__ import annotations

import io

import pandas as pd
import pytest

from demandsense import config
from demandsense.exceptions import DataLoadError, SchemaMappingError
from demandsense.ingestion.loader import excel_sheet_names, read_csv_bytes, read_file, read_path
from demandsense.ingestion.schema_mapping import suggest_mapping, validate_mapping


# ---------------- loader ----------------
@pytest.mark.parametrize("sep", [",", ";", "\t", "|"])
def test_csv_delimiter_is_detected(sep):
    content = sep.join(["date", "sku", "qty"]).encode() + b"\n" + sep.join(["2024-01-01", "A", "3"]).encode()
    loaded = read_csv_bytes(content, "x.csv")
    assert list(loaded.df.columns) == ["date", "sku", "qty"]
    assert f"Delimiter: {sep!r}" in loaded.notes


def test_csv_windows_encoding_is_decoded():
    content = "date,product,qty\n2024-01-01,Crème brûlée,2\n".encode("cp1252")
    loaded = read_csv_bytes(content, "x.csv")
    assert loaded.df.loc[0, "product"] == "Crème brûlée"


def test_utf8_bom_is_stripped_from_header():
    loaded = read_csv_bytes("﻿date,qty\n2024-01-01,1\n".encode(), "x.csv")
    assert loaded.df.columns[0] == "date"


@pytest.mark.parametrize(
    "content, name, message",
    [
        (b"a,b\n1,2", "data.txt", "not supported"),
        (b"", "data.csv", "empty"),
        (b"date,qty\n", "data.csv", "no data rows"),
        (b"a,a\n1,2\n", "data.csv", "Duplicate column"),
    ],
)
def test_bad_files_raise_clear_errors(content, name, message):
    with pytest.raises(DataLoadError, match=message):
        read_file(content, name)


def test_size_limit(monkeypatch):
    monkeypatch.setattr(config, "DATA", config.DataSettings(max_upload_mb=0))
    import demandsense.ingestion.loader as loader

    monkeypatch.setattr(loader, "DATA", config.DataSettings(max_upload_mb=0))
    with pytest.raises(DataLoadError, match="larger than"):
        read_file(b"a,b\n1,2\n", "x.csv")


def test_excel_round_trip_and_sheet_selection():
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame({"date": ["2024-01-01"], "sku": ["A"], "qty": [1]}).to_excel(
            writer, sheet_name="First", index=False
        )
        pd.DataFrame({"date": ["2024-02-01"], "sku": ["B"], "qty": [2]}).to_excel(
            writer, sheet_name="Second", index=False
        )
    content = buf.getvalue()
    assert excel_sheet_names(content) == ["First", "Second"]
    loaded = read_file(content, "book.xlsx", sheet="Second")
    assert loaded.df.loc[0, "sku"] == "B" and loaded.file_type == "xlsx"


def test_read_gzip_csv(tmp_path):
    path = tmp_path / "s.csv.gz"
    pd.DataFrame({"date": ["2024-01-01"], "sku": ["A"], "qty": [1]}).to_csv(
        path, index=False, compression="gzip"
    )
    assert read_path(path).df.shape == (1, 3)


# ---------------- mapping ----------------
def test_suggest_mapping_online_retail_columns():
    cols = [
        "Invoice",
        "StockCode",
        "Description",
        "Quantity",
        "InvoiceDate",
        "Price",
        "Customer ID",
        "Country",
    ]
    m = suggest_mapping(cols)
    assert m["date"] == "InvoiceDate" and m["product_id"] == "StockCode" and m["quantity"] == "Quantity"
    assert m["unit_price"] == "Price" and m["product_name"] == "Description" and m["region"] == "Country"


def test_suggest_mapping_kaggle_store_item_columns():
    m = suggest_mapping(["date", "store", "item", "sales"])
    assert m == {"date": "date", "product_id": "item", "quantity": "sales", "store": "store"}


def test_suggest_mapping_brief_columns_use_each_column_once():
    cols = ["Date", "Product_ID", "Product_Name", "Category", "Store_ID", "Region", "Units_Sold",
            "Sales_Amount", "Unit_Price", "Inventory_Level", "Promotion", "Lead_Time"]  # fmt: skip
    m = suggest_mapping(cols)
    assert m["quantity"] == "Units_Sold" and m["sales_amount"] == "Sales_Amount"
    assert m["product_id"] == "Product_ID" and m["product_name"] == "Product_Name"
    assert m["inventory_level"] == "Inventory_Level" and m["lead_time"] == "Lead_Time"
    assert len(set(m.values())) == len(m)


def test_validate_mapping_errors():
    cols = ["d", "p", "q"]
    with pytest.raises(SchemaMappingError, match="required"):
        validate_mapping({"date": "d", "product_id": "p"}, cols)
    with pytest.raises(SchemaMappingError, match="not in the file"):
        validate_mapping({"date": "d", "product_id": "p", "quantity": "zzz"}, cols)
    with pytest.raises(SchemaMappingError, match="mapped to both"):
        validate_mapping({"date": "d", "product_id": "p", "quantity": "p"}, cols)
    assert validate_mapping({"date": "d", "product_id": "p", "quantity": "q", "store": ""}, cols) == {
        "date": "d",
        "product_id": "p",
        "quantity": "q",
    }


# ---------------- Excel engines (Phase 9) ----------------
def _workbook(rows: int = 50) -> bytes:
    buf = io.BytesIO()
    pd.DataFrame(
        {"date": pd.date_range("2024-01-01", periods=rows), "sku": ["A"] * rows, "qty": list(range(rows))}
    ).to_excel(buf, sheet_name="Sales", index=False, engine="openpyxl")
    return buf.getvalue()


@pytest.mark.parametrize("engine", ["openpyxl", "calamine"])
def test_both_excel_engines_give_the_same_frame(engine, monkeypatch):
    if engine == "calamine":
        pytest.importorskip("python_calamine")
    import demandsense.ingestion.loader as loader

    monkeypatch.setattr(loader, "excel_engine", lambda: engine)
    content = _workbook()
    assert excel_sheet_names(content) == ["Sales"]
    loaded = read_file(content, "book.xlsx", sheet="Sales")
    assert loaded.df.shape == (50, 3) and loaded.df["qty"].sum() == sum(range(50))
    assert pd.api.types.is_datetime64_any_dtype(loaded.df["date"])
    assert f"Excel reader: {engine}" in loaded.notes


def test_excel_engine_falls_back_to_openpyxl(monkeypatch):
    import demandsense.ingestion.loader as loader

    monkeypatch.setattr(loader.importlib.util, "find_spec", lambda name: None)
    assert loader.excel_engine() == "openpyxl"


def test_windows_encoded_character_far_into_the_file_is_read_correctly():
    """The encoding guess uses the first 64 KB; a cp1252-only byte later must still be decoded correctly."""
    rows = ["2024-01-01,PLAIN ASCII PRODUCT,1"] * 5000  # ~170 KB of pure ASCII
    rows.append("2024-01-02,Crème brûlée,2")
    content = ("date,product,qty\n" + "\n".join(rows) + "\n").encode("cp1252")
    loaded = read_csv_bytes(content, "late.csv")
    assert loaded.df["product"].iloc[-1] == "Crème brûlée" and "Encoding: cp1252" in loaded.notes
