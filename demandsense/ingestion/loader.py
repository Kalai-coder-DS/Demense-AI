"""Read uploaded CSV / Excel files into a raw DataFrame.

The raw DataFrame is never modified afterwards: cleaning always works on a
separate, standardised copy of only the mapped columns.
"""

from __future__ import annotations

import csv
import importlib.util
import io
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from demandsense.config import DATA
from demandsense.exceptions import DataLoadError

_ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
LARGE_EXCEL_MB = 10  # above this, the UI warns that reading may take a while


def excel_engine() -> str:
    """Fastest available Excel reader.

    calamine (Rust-based) reads large workbooks several times faster than openpyxl
    (3.7x on a 200k-row test). openpyxl remains the fallback so the app still works
    if calamine is not installed.
    """
    return "calamine" if importlib.util.find_spec("python_calamine") else "openpyxl"


_DELIMITERS = ",;\t|"


@dataclass
class LoadedData:
    df: pd.DataFrame
    name: str
    file_type: str  # "csv" | "xlsx"
    notes: list[str] = field(default_factory=list)  # how the file was read


def _check_name_and_size(name: str, size_bytes: int) -> str:
    ext = Path(name).suffix.lower()
    if ext not in DATA.allowed_extensions:
        raise DataLoadError(
            f"'{name}' is not supported. Upload one of: {', '.join(DATA.allowed_extensions)}."
        )
    if size_bytes == 0:
        raise DataLoadError(f"'{name}' is empty.")
    if size_bytes > DATA.max_upload_mb * 1024 * 1024:
        raise DataLoadError(f"'{name}' is larger than the {DATA.max_upload_mb} MB limit.")
    return ext


def _decode(content: bytes) -> tuple[str, str]:
    for enc in _ENCODINGS:
        try:
            return content.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise DataLoadError("Could not decode the file text (tried UTF-8, Windows-1252, Latin-1).")


def _sniff_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters=_DELIMITERS).delimiter
    except csv.Error:
        return ","


def _check_header(text: str, delimiter: str, name: str) -> None:
    """pandas silently renames repeated headers (a, a.1), so check the raw header row."""
    header = next(csv.reader(io.StringIO(text[:65536]), delimiter=delimiter), [])
    names = [h.strip() for h in header]
    dupes = sorted({h for h in names if h and names.count(h) > 1})
    if dupes:
        raise DataLoadError(f"Duplicate column names in '{name}': {', '.join(dupes)}.")


def read_csv_bytes(content: bytes, name: str = "upload.csv") -> LoadedData:
    """Read CSV bytes; pandas decodes while parsing, so no full text copy is held in memory.

    Encodings are tried in order (UTF-8 with or without BOM, Windows-1252, Latin-1); a wrong
    guess fails fast with UnicodeDecodeError and the next one is tried.
    """
    _check_name_and_size(name, len(content))
    head, _ = _decode(content[:65536].rsplit(b"\n", 1)[0] if b"\n" in content[:65536] else content[:65536])
    delimiter = _sniff_delimiter(head)
    _check_header(head, delimiter, name)
    last_error: Exception | None = None
    for encoding in _ENCODINGS:
        try:
            df = pd.read_csv(io.BytesIO(content), sep=delimiter, encoding=encoding, low_memory=False)
            break
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
            raise DataLoadError(f"Could not parse '{name}' as CSV: {exc}") from exc
    else:
        raise DataLoadError(
            "Could not decode the file text (tried UTF-8, Windows-1252, Latin-1)."
        ) from last_error
    _check_frame(df, name)
    notes = [f"Encoding: {encoding}", f"Delimiter: {delimiter!r}"]
    return LoadedData(df=df, name=name, file_type="csv", notes=notes)


def excel_sheet_names(content: bytes) -> list[str]:
    try:
        return pd.ExcelFile(io.BytesIO(content), engine=excel_engine()).sheet_names
    except Exception as exc:  # openpyxl raises many types for corrupt files
        raise DataLoadError(f"Could not open the Excel file: {exc}") from exc


def read_excel_bytes(content: bytes, name: str = "upload.xlsx", sheet: str | int = 0) -> LoadedData:
    _check_name_and_size(name, len(content))
    engine = excel_engine()
    try:
        df = pd.read_excel(io.BytesIO(content), sheet_name=sheet, engine=engine)
    except Exception as exc:
        raise DataLoadError(f"Could not read sheet {sheet!r} of '{name}': {exc}") from exc
    _check_frame(df, name)
    return LoadedData(
        df=df, name=name, file_type="xlsx", notes=[f"Sheet: {sheet}", f"Excel reader: {engine}"]
    )


def read_file(content: bytes, name: str, sheet: str | int = 0) -> LoadedData:
    """Dispatch on file extension."""
    ext = _check_name_and_size(name, len(content))
    if ext == ".csv":
        return read_csv_bytes(content, name)
    return read_excel_bytes(content, name, sheet)


def read_path(path: str | Path, sheet: str | int = 0) -> LoadedData:
    path = Path(path)
    if not path.is_file():
        raise DataLoadError(f"File not found: {path}")
    if path.suffix.lower() == ".gz" and path.name.lower().endswith(".csv.gz"):
        df = pd.read_csv(path, low_memory=False)
        _check_frame(df, path.name)
        return LoadedData(df=df, name=path.name, file_type="csv", notes=["Compressed CSV (gzip)"])
    return read_file(path.read_bytes(), path.name, sheet)


def _check_frame(df: pd.DataFrame, name: str) -> None:
    if df.empty or df.shape[1] == 0:
        raise DataLoadError(f"'{name}' contains no data rows.")
    unnamed = [c for c in df.columns if str(c).startswith("Unnamed:")]
    if len(unnamed) == df.shape[1]:
        raise DataLoadError(f"'{name}' has no header row.")
    df.columns = [str(c).strip() for c in df.columns]
    if df.columns.duplicated().any():
        dupes = sorted(set(df.columns[df.columns.duplicated()]))
        raise DataLoadError(f"Duplicate column names in '{name}': {', '.join(dupes)}.")
