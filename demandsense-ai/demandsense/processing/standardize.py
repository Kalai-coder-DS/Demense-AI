"""Turn a raw upload + column mapping into typed standard columns and row flags.

This is computed once and then used by both the validation report (which
counts flags) and cleaning (which acts on flags according to user options).
The raw DataFrame is not modified.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from demandsense.ingestion.schema_mapping import Mapping, validate_mapping
from demandsense.processing.parsing import normalize_ids, parse_dates, parse_flag, parse_numeric, via_uniques
from demandsense.schema import ROLE_BY_KEY

FLAG_COLUMNS = (
    "date_missing",
    "date_invalid",
    "product_missing",
    "quantity_missing",
    "quantity_invalid",
    "quantity_negative",
    "quantity_zero",
    "exact_duplicate",
)


@dataclass
class StandardFrame:
    data: pd.DataFrame  # standard column names, typed
    flags: pd.DataFrame  # one boolean column per issue, same index as data
    mapping: Mapping
    date_mode_used: str
    date_ambiguous: bool
    id_variants: dict[str, list[str]] = field(default_factory=dict)  # normalised -> raw spellings
    numeric_invalid: dict[str, int] = field(default_factory=dict)  # optional numeric role -> count

    @property
    def n_rows(self) -> int:
        return len(self.data)


def standardize(raw: pd.DataFrame, mapping: Mapping, date_mode: str = "auto") -> StandardFrame:
    mapping = validate_mapping(mapping, raw.columns)
    data = pd.DataFrame(index=raw.index)
    flags = pd.DataFrame(index=raw.index)

    dates = parse_dates(raw[mapping["date"]], date_mode)
    data["date"] = dates.values
    flags["date_missing"] = dates.missing
    flags["date_invalid"] = dates.invalid

    raw_ids = raw[mapping["product_id"]]
    ids = normalize_ids(raw_ids)
    data["product_id"] = ids
    flags["product_missing"] = ids.isna()
    id_variants = _id_variants(raw_ids, ids)

    qty, qty_invalid = parse_numeric(raw[mapping["quantity"]])
    data["quantity"] = qty
    flags["quantity_missing"] = qty.isna() & ~qty_invalid
    flags["quantity_invalid"] = qty_invalid
    flags["quantity_negative"] = qty < 0
    flags["quantity_zero"] = qty == 0

    numeric_invalid: dict[str, int] = {}
    for key, col in mapping.items():
        if key in data.columns:
            continue
        kind = ROLE_BY_KEY[key].kind
        if kind == "numeric":
            vals, bad = parse_numeric(raw[col])
            data[key] = vals
            numeric_invalid[key] = int(bad.sum())
        elif kind == "flag":
            vals, bad = parse_flag(raw[col])
            data[key] = vals
            numeric_invalid[key] = int(bad.sum())
        elif kind == "id":
            data[key] = normalize_ids(raw[col])
        else:  # text: strip each distinct value once
            data[key] = via_uniques(raw[col], lambda u: u.astype("string").str.strip().replace("", pd.NA))

    flags["exact_duplicate"] = raw.duplicated(keep="first")
    flags = flags.fillna(False).astype(bool)
    return StandardFrame(
        data=data,
        flags=flags,
        mapping=mapping,
        date_mode_used=dates.mode_used,
        date_ambiguous=dates.ambiguous,
        id_variants=id_variants,
        numeric_invalid=numeric_invalid,
    )


def _id_variants(raw_ids: pd.Series, normed: pd.Series) -> dict[str, list[str]]:
    """Normalised IDs that appear under more than one raw spelling (computed on distinct values only)."""
    distinct = pd.Series(pd.unique(raw_ids.dropna()))
    if distinct.empty:
        return {}
    pairs = pd.DataFrame(
        {"raw": distinct.astype("string").str.strip(), "norm": normalize_ids(distinct).to_numpy()}
    )
    pairs = pairs.dropna().drop_duplicates()
    counts = pairs.groupby("norm")["raw"].nunique()
    multi = counts[counts > 1].index
    if len(multi) == 0:
        return {}
    grouped = pairs[pairs["norm"].isin(multi)].groupby("norm")["raw"].apply(lambda s: sorted(s.astype(str)))
    return {str(k): v for k, v in grouped.items()}
