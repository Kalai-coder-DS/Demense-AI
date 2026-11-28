"""Central configuration: paths, design palette and analytical defaults.

Keeping these values in one place means a threshold or colour is changed
once, not hunted down across many files.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = PROJECT_ROOT / "data"
SAMPLE_DIR: Path = DATA_DIR / "sample"  # small, licence-compatible, committed
RAW_DIR: Path = DATA_DIR / "raw"  # user / downloaded data, git-ignored
PROCESSED_DIR: Path = DATA_DIR / "processed"  # cached outputs, git-ignored
SAMPLE_FILE: Path = SAMPLE_DIR / "online_retail_ii_sample.csv.gz"  # built by scripts/make_sample.py

APP_NAME = "DemandSense AI"
APP_TAGLINE = "Intelligent Demand Forecasting & Inventory Analytics"


# --------------------------------------------------------------------------
# Design palette (warm ivory theme). Semantic names, not just colours, so
# every chart uses the same colour for the same meaning.
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Palette:
    background: str = "#F8F5EF"
    card: str = "#FFFFFF"
    sidebar: str = "#F0EBE2"
    border: str = "#E6E0D4"
    sage: str = "#66866F"  # primary · actual / history · healthy
    terracotta: str = "#D98266"  # forecast · attention / risk
    lavender: str = "#A997C8"  # comparison model
    amber: str = "#E7B866"  # warning
    teal: str = "#5D9C95"  # secondary series
    text: str = "#34332F"
    muted: str = "#79766E"

    @property
    def series(self) -> list[str]:
        """Ordered categorical colours for multi-series charts."""
        return [self.sage, self.terracotta, self.lavender, self.teal, self.amber]


PALETTE = Palette()


# --------------------------------------------------------------------------
# Data-handling limits
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class DataSettings:
    max_upload_mb: int = 50
    allowed_extensions: tuple[str, ...] = (".csv", ".xlsx")
    preview_rows: int = 100


# --------------------------------------------------------------------------
# Forecasting defaults (used from Phase 4 onwards)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class ForecastSettings:
    frequencies: tuple[str, ...] = ("D", "W", "M")
    default_frequency: str = "W"
    default_horizon: dict[str, int] | None = None  # filled in __post_init__
    backtest_folds: int = 3
    random_seed: int = 42
    interval_level: float = 0.80  # prediction-interval coverage shown for models that support it
    # When two models' WAPE differ by less than this fraction, prefer the simpler one.
    simplicity_tolerance: float = 0.02

    def __post_init__(self) -> None:
        if self.default_horizon is None:
            object.__setattr__(self, "default_horizon", {"D": 28, "W": 12, "M": 6})


# --------------------------------------------------------------------------
# Inventory defaults (used from Phase 6 onwards)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class InventorySettings:
    default_service_level: float = 0.95
    default_lead_time_days: int = 7
    overstock_days_threshold: int = 90


DATA = DataSettings()
FORECAST = ForecastSettings()
INVENTORY = InventorySettings()
