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
# Design tokens: Teal + Mist Gray + Charcoal + Soft Aqua.
# Semantic names (what a colour MEANS), so every page, chart and the PDF
# use the same colour for the same meaning.
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Palette:
    # surfaces
    background: str = "#F1F5F4"  # Mist Gray: main canvas
    card: str = "#FFFFFF"  # cards, chart backgrounds
    surface: str = "#F7FAF9"  # table headers, subtle fills
    sidebar: str = "#172B2B"  # Deep Charcoal
    sidebar_text: str = "#E6EFED"  # off-white navigation text
    sidebar_muted: str = "#93ADA9"  # section labels, captions in the sidebar
    border: str = "#E2E8E5"  # Soft Gray
    grid: str = "#EDF2F0"  # chart gridlines
    # brand
    primary: str = "#0F766E"  # Deep Teal: primary actions, forecasts
    accent: str = "#14B8A6"  # Vibrant Teal: hover, active, trend lines
    highlight: str = "#99F6E4"  # Soft Aqua: intervals, soft highlights
    # text
    text: str = "#1F2937"  # Charcoal
    muted: str = "#64748B"  # Slate Gray: secondary text, historical demand
    slate: str = "#475569"  # Muted Slate: secondary comparisons
    # status (only for genuine warnings / risks)
    warning: str = "#F59E0B"  # Warm Amber: demand spikes, attention
    danger: str = "#F97373"  # Soft Coral: critical risk, anomalies

    # chart roles
    @property
    def history(self) -> str:
        return self.muted

    @property
    def forecast(self) -> str:
        return self.primary

    @property
    def interval(self) -> str:
        return self.highlight

    @property
    def trend(self) -> str:
        return self.accent

    @property
    def spike(self) -> str:
        return self.warning

    @property
    def anomaly(self) -> str:
        return self.danger

    @property
    def comparison(self) -> str:
        return self.slate

    @property
    def series(self) -> list[str]:
        """Categorical colours for multi-series charts: teal family + slates (no warning colours)."""
        return [self.primary, self.accent, self.slate, "#5EEAD4", self.muted, "#134E4A", "#94A3B8"]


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
