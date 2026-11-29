"""Type parsing shared by validation and cleaning.

Validation and cleaning must agree exactly on which values are invalid, so
both use these functions instead of parsing separately.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass

import pandas as pd

DATE_MODES = ("auto", "dayfirst", "monthfirst")
_THOUSANDS = re.compile(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$")
_TRUE = {"1", "true", "yes", "y", "t"}
_FALSE = {"0", "false", "no", "n", "f"}


@dataclass
class DateParse:
    values: pd.Series  # datetime64, NaT where invalid
    invalid: pd.Series  # bool: value present but not parseable
    missing: pd.Series  # bool: value empty
    ambiguous: bool  # day-first and month-first both work but disagree
    mode_used: str


def _convert(s: pd.Series, dayfirst: bool, **kwargs) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # "could not infer format" is handled below
        try:
            out = pd.to_datetime(s, errors="coerce", dayfirst=dayfirst, **kwargs)
        except (ValueError, TypeError):  # e.g. mixed time-zone offsets
            out = pd.to_datetime(s, errors="coerce", dayfirst=dayfirst, utc=True, **kwargs)
    if getattr(out.dt, "tz", None) is not None:
        out = out.dt.tz_convert(None)
    return out


def _to_datetime(s: pd.Series, dayfirst: bool, fallback: bool = True) -> pd.Series:
    """Fast pass with one inferred format, then a per-value pass only for values that
    failed (e.g. a file mixing '2024-02-29' and '2024-02-29 08:26')."""
    out = _convert(s, dayfirst)
    retry = out.isna() & s.notna()
    if fallback and retry.any():
        out = out.astype("datetime64[ns]")
        out.loc[retry] = _convert(s[retry], dayfirst, format="mixed").astype("datetime64[ns]")
    return out


def parse_dates(series: pd.Series, mode: str = "auto") -> DateParse:
    if mode not in DATE_MODES:
        raise ValueError(f"mode must be one of {DATE_MODES}")
    if pd.api.types.is_datetime64_any_dtype(series):
        values = series.dt.tz_convert(None) if getattr(series.dt, "tz", None) is not None else series
        missing = values.isna()
        return DateParse(values, pd.Series(False, index=series.index), missing, False, "native")

    text = series.astype("string").str.strip()
    missing = text.isna() | (text == "")
    text = text.mask(missing)

    if mode == "dayfirst":
        values, used, ambiguous = _to_datetime(text, True), "dayfirst", False
    elif mode == "monthfirst":
        values, used, ambiguous = _to_datetime(text, False), "monthfirst", False
    else:
        # Decide the format with strict parsing only: the lenient per-value fallback
        # silently swaps day and month when needed, which would hide the evidence.
        mf, df_ = _to_datetime(text, False, fallback=False), _to_datetime(text, True, fallback=False)
        n_mf, n_df = int(mf.notna().sum()), int(df_.notna().sum())
        both = mf.notna() & df_.notna()
        ambiguous = n_mf == n_df and bool((mf[both] != df_[both]).any())
        used = "dayfirst" if n_df > n_mf else "monthfirst"
        values = _to_datetime(text, used == "dayfirst")

    invalid = values.isna() & ~missing
    return DateParse(values, invalid, missing, ambiguous, used)


def parse_numeric(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Return (float values, invalid mask). Accepts '1,200' style thousands."""
    if pd.api.types.is_bool_dtype(series):
        series = series.astype(float)
    if pd.api.types.is_numeric_dtype(series):
        values = series.astype(float)
        return values, pd.Series(False, index=series.index)
    text = series.astype("string").str.strip()
    empty = text.isna() | (text == "")
    has_thousands = text.str.match(_THOUSANDS).fillna(False).astype(bool)
    text = text.where(~has_thousands, text.str.replace(",", "", regex=False))
    values = pd.to_numeric(text.mask(empty), errors="coerce").astype(float)
    invalid = values.isna() & ~empty
    return values, invalid


def via_uniques(series: pd.Series, fn) -> pd.Series:
    """Apply a string transform to each DISTINCT value once, then map back to all rows.

    IDs, names and countries repeat heavily (e.g. 1M rows but 4,000 products), so this
    is much faster than transforming every row, and gives exactly the same result.
    """
    codes, uniques = pd.factorize(series, use_na_sentinel=True)
    if len(uniques) == 0:
        return fn(series)
    mapped = fn(pd.Series(uniques)).astype("string").to_numpy(dtype=object)
    out = pd.Series(mapped[codes], index=series.index, dtype="string")
    return out.mask(codes == -1)


def _normalize_id_values(series: pd.Series) -> pd.Series:
    text = series.astype("string").str.strip().str.upper()
    text = text.str.replace(r"^(\d+)\.0+$", r"\1", regex=True)
    return text.mask(text == "")


def normalize_ids(series: pd.Series) -> pd.Series:
    """Trim, upper-case, drop Excel's trailing '.0' on whole numbers; blanks -> NA."""
    if pd.api.types.is_float_dtype(series):
        whole = series.dropna().mod(1).eq(0).all()
        if whole:
            series = series.astype("Int64")
    return via_uniques(series, _normalize_id_values)


def parse_flag(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """1/0, true/false, yes/no -> float 1.0/0.0. Returns (values, invalid mask)."""
    text = series.astype("string").str.strip().str.lower()
    text = text.str.replace(r"^(\d+)\.0+$", r"\1", regex=True)
    empty = text.isna() | (text == "")
    values = pd.Series(float("nan"), index=series.index)
    values[text.isin(_TRUE).fillna(False).astype(bool)] = 1.0
    values[text.isin(_FALSE).fillna(False).astype(bool)] = 0.0
    invalid = values.isna() & ~empty
    return values, invalid
