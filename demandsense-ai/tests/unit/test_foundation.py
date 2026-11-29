"""Phase 1 foundation tests: configuration, structure and architecture rules."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import demandsense
from demandsense import config
from demandsense.exceptions import (
    DataLoadError,
    DemandSenseError,
    InsufficientDataError,
    ModelNotFittedError,
    SchemaMappingError,
)
from ui.pages_registry import PAGES, get_page

ROOT = Path(__file__).resolve().parents[2]
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def test_version_is_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+", demandsense.__version__)


def test_palette_colours_are_valid_hex():
    for name, value in vars(config.PALETTE).items():
        assert HEX.match(value), f"{name}={value!r} is not a hex colour"


def test_palette_matches_brief():
    p = config.PALETTE
    assert (p.background, p.card, p.sidebar) == ("#F1F5F4", "#FFFFFF", "#172B2B")
    assert (p.primary, p.accent, p.highlight) == ("#0F766E", "#14B8A6", "#99F6E4")
    assert (p.text, p.muted, p.slate, p.border) == ("#1F2937", "#64748B", "#475569", "#E2E8E5")
    assert (p.warning, p.danger) == ("#F59E0B", "#F97373")
    assert len(set(p.series)) == len(p.series)


def test_chart_colour_roles_follow_brief():
    p = config.PALETTE
    assert (p.history, p.forecast, p.interval, p.trend) == (p.muted, p.primary, p.highlight, p.accent)
    assert (p.spike, p.anomaly, p.comparison) == (p.warning, p.danger, p.slate)
    # warning colours are reserved for real alerts, never used for neutral categories
    assert p.warning not in p.series and p.danger not in p.series


def test_palette_avoids_purple_wine_and_navy():
    def hue_sat(hex_colour):
        import colorsys

        r, g, b = (int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5))
        h, _, s = colorsys.rgb_to_hls(r, g, b)
        return h * 360, s

    for name, value in vars(config.PALETTE).items():
        hue, sat = hue_sat(value)
        if sat > 0.35:  # greys / slates are fine
            assert not 225 <= hue <= 345, f"{name}={value} is in the purple / wine / navy range"


def test_streamlit_theme_matches_palette():
    toml = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert f'primaryColor = "{config.PALETTE.primary}"' in toml
    assert "[theme.sidebar]" in toml and f'backgroundColor = "{config.PALETTE.sidebar}"' in toml
    assert f'backgroundColor = "{config.PALETTE.background}"' in toml
    assert f"maxUploadSize = {config.DATA.max_upload_mb}" in toml


def test_forecast_defaults_cover_every_frequency():
    assert set(config.FORECAST.default_horizon) == set(config.FORECAST.frequencies)
    assert config.FORECAST.default_frequency in config.FORECAST.frequencies


def test_inventory_defaults_are_sane():
    assert 0.5 < config.INVENTORY.default_service_level < 1
    assert config.INVENTORY.default_lead_time_days > 0


@pytest.mark.parametrize(
    "exc", [DataLoadError, SchemaMappingError, InsufficientDataError, ModelNotFittedError]
)
def test_exceptions_share_base_class(exc):
    assert issubclass(exc, DemandSenseError)


def test_every_registered_page_file_exists():
    for page in PAGES:
        assert (ROOT / page.file).is_file(), page.file


def test_page_registry_is_unique_and_lookup_works():
    files = [p.file for p in PAGES]
    assert len(files) == len(set(files))
    assert get_page("views/forecast.py").title == "Forecast"
    with pytest.raises(KeyError):
        get_page("views/missing.py")


def test_core_package_never_imports_streamlit():
    """Architecture rule: business logic stays UI-independent and testable."""
    for path in (ROOT / "demandsense").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                assert not name.startswith("streamlit"), f"{path} imports {name}"


def test_data_dirs_exist():
    for d in (config.SAMPLE_DIR, config.RAW_DIR, config.PROCESSED_DIR):
        assert d.is_dir()


def test_text_files_are_always_read_as_utf8():
    """Regression: on Windows, read_text()/open() without encoding uses cp1252 and failed on 'σ'.

    Every text read in the project must state encoding="utf-8" explicitly.
    """
    offenders = []
    for path in ROOT.rglob("*.py"):
        if ".venv" in path.parts or "site-packages" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
                if name in ("read_text", "write_text") and not any(
                    k.arg == "encoding" for k in node.keywords
                ):
                    offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
                if name == "open" and isinstance(node.func, ast.Name):
                    mode = (
                        node.args[1].value
                        if len(node.args) > 1 and isinstance(node.args[1], ast.Constant)
                        else "r"
                    )
                    if "b" not in mode and not any(k.arg == "encoding" for k in node.keywords):
                        offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not offenders, f"Specify encoding='utf-8': {offenders}"
