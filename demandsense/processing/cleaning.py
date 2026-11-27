"""Apply user-approved cleaning rules and record every step.

Nothing is removed silently: each step logs how many rows and units it
affected, and the final totals are reconciled against the raw totals.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from demandsense.exceptions import DataValidationError
from demandsense.processing.standardize import StandardFrame

NEGATIVE_OPTIONS = ("exclude", "keep")


@dataclass(frozen=True)
class CleaningOptions:
    drop_exact_duplicates: bool = True
    negative_quantities: str = "exclude"  # "exclude" = gross demand, "keep" = net of returns
    derive_sales_amount: bool = True  # quantity x unit price when no sales column is mapped

    def __post_init__(self) -> None:
        if self.negative_quantities not in NEGATIVE_OPTIONS:
            raise ValueError(f"negative_quantities must be one of {NEGATIVE_OPTIONS}")


@dataclass
class LogEntry:
    step: str
    rows_removed: int
    units_removed: float
    reason: str


@dataclass
class CleaningResult:
    data: pd.DataFrame
    log: list[LogEntry] = field(default_factory=list)
    raw_rows: int = 0
    raw_units: float = 0.0  # sum of all numeric quantities in the raw file

    @property
    def final_rows(self) -> int:
        return len(self.data)

    @property
    def final_units(self) -> float:
        return float(self.data["quantity"].sum())

    def reconciles(self, tol: float = 1e-6) -> bool:
        """raw units - units removed in every step == final units."""
        removed = sum(e.units_removed for e in self.log)
        return abs(self.raw_units - removed - self.final_units) <= tol * max(1.0, abs(self.raw_units))

    def log_frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "Step": e.step,
                    "Rows removed": e.rows_removed,
                    "Units removed": e.units_removed,
                    "Reason": e.reason,
                }
                for e in self.log
            ],
            columns=["Step", "Rows removed", "Units removed", "Reason"],
        )


def clean(std: StandardFrame, options: CleaningOptions | None = None) -> CleaningResult:
    options = options or CleaningOptions()
    data, f = std.data, std.flags
    result = CleaningResult(data=data, raw_rows=len(data), raw_units=float(data["quantity"].sum()))
    keep = pd.Series(True, index=data.index)

    def drop(mask: pd.Series, step: str, reason: str) -> None:
        nonlocal keep
        newly = mask & keep
        n = int(newly.sum())
        units = float(data.loc[newly, "quantity"].sum())  # NaN quantities count as 0 units
        result.log.append(LogEntry(step, n, units, reason))
        keep = keep & ~newly

    drop(
        f["date_missing"] | f["date_invalid"],
        "Remove rows without a valid date",
        "Cannot be placed on the timeline.",
    )
    drop(f["product_missing"], "Remove rows without a product ID", "Cannot be assigned to a product.")
    drop(
        f["quantity_missing"] | f["quantity_invalid"],
        "Remove rows without a numeric quantity",
        "Demand unknown; not assumed to be zero.",
    )
    if options.drop_exact_duplicates:
        drop(f["exact_duplicate"], "Drop exact duplicate rows", "Identical copies of another row.")
    if options.negative_quantities == "exclude":
        drop(
            f["quantity_negative"],
            "Exclude negative quantities",
            "Returns / cancellations; forecasting gross demand.",
        )

    out = data.loc[keep].copy()
    if out.empty:
        raise DataValidationError("No rows remain after cleaning. Review the validation report.")

    notes: list[LogEntry] = []
    if "store" in out.columns:
        missing = out["store"].isna()
        out["store"] = out["store"].fillna("UNKNOWN")
        if missing.any():
            notes.append(
                LogEntry(
                    "Label missing stores as 'UNKNOWN'",
                    0,
                    0.0,
                    f"{int(missing.sum())} rows relabelled; none removed.",
                )
            )
    if "category" in out.columns:
        missing = out["category"].isna()
        out["category"] = out["category"].fillna("Unknown")
        if missing.any():
            notes.append(
                LogEntry(
                    "Label missing categories as 'Unknown'",
                    0,
                    0.0,
                    f"{int(missing.sum())} rows relabelled; none removed.",
                )
            )
    if options.derive_sales_amount and "sales_amount" not in out.columns and "unit_price" in out.columns:
        out["sales_amount"] = out["quantity"] * out["unit_price"]
        notes.append(
            LogEntry("Derive sales amount = quantity × unit price", 0, 0.0, "No sales column was mapped.")
        )

    out["date"] = out["date"].dt.tz_localize(None) if out["date"].dt.tz is not None else out["date"]
    out["product_id"] = out["product_id"].astype("category")
    out = out.sort_values(["date", "product_id"], kind="stable").reset_index(drop=True)

    result.data = out
    result.log.extend(notes)
    if not result.reconciles():
        raise DataValidationError("Unit totals do not reconcile after cleaning (internal error).")
    return result
