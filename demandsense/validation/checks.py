"""Data-quality checks -> a ValidationReport shown BEFORE any processing.

Severity levels:
  error   - processing cannot run (e.g. no usable rows)
  warning - rows will be excluded or a decision is needed
  info    - worth knowing; nothing is removed
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from demandsense.processing.standardize import StandardFrame
from demandsense.schema import ROLE_BY_KEY

SEVERITIES = ("error", "warning", "info")


@dataclass
class Issue:
    code: str
    severity: str
    title: str
    detail: str
    count: int
    examples: list[str] = field(default_factory=list)


@dataclass
class ValidationReport:
    issues: list[Issue]
    total_rows: int
    usable_rows: int  # rows with valid date, product and quantity (before user options)
    date_range: tuple[pd.Timestamp, pd.Timestamp] | None
    n_products: int

    @property
    def can_process(self) -> bool:
        return not any(i.severity == "error" for i in self.issues)

    def count(self, severity: str) -> int:
        return sum(1 for i in self.issues if i.severity == severity)


def _examples(values: pd.Series, n: int = 5) -> list[str]:
    return [str(v) for v in values.dropna().astype(str).unique()[:n]]


def validate(raw: pd.DataFrame, std: StandardFrame, today: date | None = None) -> ValidationReport:
    f, d, m = std.flags, std.data, std.mapping
    today = pd.Timestamp(today or date.today())
    issues: list[Issue] = []

    def add(code, severity, title, detail, mask_or_count, examples=None):
        count = int(mask_or_count.sum()) if isinstance(mask_or_count, pd.Series) else int(mask_or_count)
        if count:
            issues.append(Issue(code, severity, title, detail, count, examples or []))

    # ---- required fields -------------------------------------------------
    add(
        "date_missing",
        "warning",
        "Missing dates",
        "Rows without a date cannot be placed in time and will be excluded.",
        f["date_missing"],
    )
    add(
        "date_invalid",
        "warning",
        "Unparseable dates",
        "These values could not be read as dates and will be excluded.",
        f["date_invalid"],
        _examples(raw.loc[f["date_invalid"], m["date"]]),
    )
    if std.date_ambiguous:
        issues.append(
            Issue(
                "date_ambiguous",
                "warning",
                "Ambiguous date format",
                "Dates read both as day-first and month-first give different results "
                f"(currently using {std.date_mode_used}). Choose the correct format in the mapping step.",
                1,
                _examples(raw[m["date"]], 3),
            )
        )
    future = d["date"] > today
    add(
        "date_future",
        "warning",
        "Dates in the future",
        f"Dates after {today.date()} are kept but may indicate a data error.",
        future,
        _examples(raw.loc[future, m["date"]]),
    )
    add(
        "product_missing",
        "warning",
        "Missing product IDs",
        "Rows without a product cannot be forecast and will be excluded.",
        f["product_missing"],
    )
    if std.id_variants:
        ex = [" / ".join(v) for v in list(std.id_variants.values())[:5]]
        issues.append(
            Issue(
                "product_inconsistent",
                "info",
                "Inconsistent product IDs",
                "These IDs differ only in case, spaces or '.0' and are treated as the same product.",
                len(std.id_variants),
                ex,
            )
        )
    add(
        "quantity_missing",
        "warning",
        "Missing quantities",
        "Rows without a quantity will be excluded (not assumed to be zero).",
        f["quantity_missing"],
    )
    add(
        "quantity_invalid",
        "warning",
        "Non-numeric quantities",
        "These quantity values are not numbers and will be excluded.",
        f["quantity_invalid"],
        _examples(raw.loc[f["quantity_invalid"], m["quantity"]]),
    )
    add(
        "quantity_negative",
        "warning",
        "Negative quantities",
        "Usually returns or cancellations. Choose to exclude them (forecast gross demand) "
        "or keep them (net off returns).",
        f["quantity_negative"],
        _examples(raw.loc[f["quantity_negative"], m["quantity"]]),
    )
    add(
        "quantity_zero",
        "info",
        "Zero quantities",
        "Kept: a recorded zero is real information about demand.",
        f["quantity_zero"],
    )

    # ---- duplicates ------------------------------------------------------
    add(
        "exact_duplicate",
        "warning",
        "Exact duplicate rows",
        "Rows identical in every column. Choose whether to drop the extra copies.",
        f["exact_duplicate"],
    )
    key = ["date", "product_id"] + (["store"] if "store" in d.columns else [])
    usable = ~(
        f["date_missing"]
        | f["date_invalid"]
        | f["product_missing"]
        | f["quantity_missing"]
        | f["quantity_invalid"]
    )
    key_dupes = d.loc[usable & ~f["exact_duplicate"]].duplicated(subset=key, keep=False)
    add(
        "key_repeats",
        "info",
        "Several rows per product and date",
        "Typical for transaction data; quantities will be summed when aggregating.",
        key_dupes,
    )

    # ---- optional fields -------------------------------------------------
    for role, n_bad in std.numeric_invalid.items():
        label = ROLE_BY_KEY[role].label
        add(
            f"{role}_invalid",
            "warning",
            f"Invalid {label.lower()} values",
            f"Non-numeric {label.lower()} values are treated as missing for that column only.",
            n_bad,
        )
    for role in ("unit_price", "sales_amount"):
        if role in d.columns:
            add(
                f"{role}_negative",
                "warning",
                f"Negative {ROLE_BY_KEY[role].label.lower()}",
                "Often accounting adjustments; revenue figures may be affected.",
                d[role] < 0,
            )
    if "category" in d.columns:
        add(
            "category_missing",
            "info",
            "Missing categories",
            "Shown as 'Unknown' in category views; nothing is guessed.",
            d["category"].isna(),
        )
    if "store" in d.columns:
        add(
            "store_missing",
            "info",
            "Missing store / location",
            "Shown as 'Unknown' in location views.",
            d["store"].isna(),
        )

    if not usable.any():
        issues.insert(
            0,
            Issue(
                "no_usable_rows",
                "error",
                "No usable rows",
                "No row has a valid date, product ID and quantity. Check the column mapping and date format.",
                len(d),
            ),
        )

    valid_dates = d.loc[usable, "date"]
    date_range = (valid_dates.min(), valid_dates.max()) if usable.any() else None
    order = {s: i for i, s in enumerate(SEVERITIES)}
    issues.sort(key=lambda i: order[i.severity])
    return ValidationReport(
        issues=issues,
        total_rows=len(d),
        usable_rows=int(usable.sum()),
        date_range=date_range,
        n_products=int(d.loc[usable, "product_id"].nunique()),
    )
