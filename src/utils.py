"""Shared paths, constants and small helpers for the ore-grade pipeline.

Inputs are located under ``data/raw`` (SPGlobal, USGS, IEA, Naegler, Menacho) and
outputs go to ``data/processed`` and ``reports/`` (figures, tables, regression).
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Project paths
# ---------------------------------------------------------------------------
# src/ lives directly under the project root, so the root is two levels up.
PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
SPGLOBAL_DIR = RAW_DIR / "SPGlobal"
SPGLOBAL_PRICES_FILENAME = "SPGlobal_Export_prices.xls"
USGS_DIR = RAW_DIR / "USGS"
USGS_FILENAME = "USGS_mine_production_data_1996-2025.csv"
PROCESSED_DIR = DATA_DIR / "processed"

# Future demand / extraction scenario sources. The folder names contain literal
# parentheses and a trailing period, so they must be spelled out exactly.
IEA_DIR = RAW_DIR / "IEA"
IEA_FILENAME = "CM_Data_Explorer_1_Minerals_Demand.xlsx"
IEA_SHEET = "1 Total demand for key minerals"
NAEGLER_DIR = RAW_DIR / "Naegler_et_al._(2025)"
NAEGLER_FILENAME = "figure_2_plot_quantities.xlsx"
NAEGLER_SHEET = "Fig2"
MENACHO_DIR = RAW_DIR / "Menacho_et_al._(2026)"
MENACHO_FILES = {
    "base": "figure_4_plot_quantities.xlsx",
    "high_recycling": "figure_4_plot_quantities_high_recycling.xlsx",
}

REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
FIGURES_HISTORICAL_COMPACT_DIR = FIGURES_DIR / "historical_compact"
FIGURES_HISTORICAL_EXTENDED_DIR = FIGURES_DIR / "historical_extended"
FIGURES_SCENARIOS_DIR = FIGURES_DIR / "scenarios"
TABLES_DIR = REPORTS_DIR / "tables"
REGRESSION_DIR = REPORTS_DIR / "regression"

# ---------------------------------------------------------------------------
# Column / value constants
# ---------------------------------------------------------------------------
# Metadata columns run from PROP_NAME up to and including PRODUCTION_FORMS.
METADATA_START = "PROP_NAME"
METADATA_END = "PRODUCTION_FORMS"

SERIES_PRODUCTION = "ORE_PROCESSED_MASS_BY_PERIOD"
# Newer exports report production as recovered metal with the unit in the header,
# e.g. RECOVERED_METAL_KILOTONNES or RECOVERED_METAL_000_OZ.
SERIES_PRODUCTION_RECOVERED = "RECOVERED_METAL"

# Output (tidy) column names.
COL_YEAR = "year"
COL_PRODUCTION_T = "ore_processed_mass_by_period"
COL_GRADE = "head_grd_pct"

# 1% metal content == 10,000 grams per tonne.
GRAMS_PER_TONNE_PER_PCT = 10_000.0

# 1 kilotonne == 1,000 tonnes.
KILOTONNES_TO_TONNES = 1_000.0

# Troy-ounce conversions. Production reported in "000 oz" is thousands of troy
# ounces; 1 troy ounce = 31.1034768 g, so 1,000 troy oz = 0.0311034768 tonnes.
TROY_OUNCE_GRAMS = 31.1034768
THOUSAND_TROY_OZ_TO_TONNES = 1_000.0 * TROY_OUNCE_GRAMS / 1_000_000.0

# Lithium grade is reported as % Li2O; USGS reports lithium metal (Li) content.
# Li mass fraction in Li2O = (2 x 6.941) / (2 x 6.941 + 15.999) = 0.464576.
LI2O_TO_LI = (2 * 6.941) / (2 * 6.941 + 15.999)

# Maps SPGlobal commodity keys to the row label(s) in the USGS production table.
USGS_COMMODITY_MAP = {
    "cobalt": ["Cobalt"],
    "copper": ["Copper"],
    "gold": ["Gold"],
    "iron": ["Iron Ore"],
    "lead": ["Lead"],
    "lithium": ["Lithium"],
    "manganese": ["Manganese"],
    "nickel": ["Nickel"],
    "zinc": ["Zinc"],
    "platinum": ["Platinum"],
}

# ---------------------------------------------------------------------------
# Scenario sources: label -> project commodity key
# ---------------------------------------------------------------------------
# Each source uses its own naming convention. Labels absent from a map are
# simply not carried into the scenario tables (e.g. the IEA aggregates
# "Magnet rare earth elements" and "Graphite" have no project equivalent, and
# Naegler's Coal/Gas/Oil rows are energy carriers rather than minerals).
IEA_COMMODITY_MAP = {
    "Copper": "copper",
    "Cobalt": "cobalt",
    "Lithium": "lithium",
    "Nickel": "nickel",
}

NAEGLER_COMMODITY_MAP = {
    "Cobalt": "cobalt",
    "Copper": "copper",
    "Iron": "iron",
    "Lead": "lead",
    "Lithium": "lithium",
    "Manganese": "manganese",
    "Nickel": "nickel",
    "Platinum": "platinum",
    "Zinc": "zinc",
}

MENACHO_COMMODITY_MAP = {
    "Cobalt": "cobalt",
    "Copper": "copper",
    "Iron": "iron",
    "Lithium": "lithium",
    "Manganese": "manganese",
    "Nickel": "nickel",
    "Platinum": "platinum",
    "Zinc": "zinc",
}

# Display names used in figure legends.
SCENARIO_SOURCE_LABELS = {
    "IEA": "IEA - demand",
    "Naegler": "Naegler et al. (2025) - demand",
    "Menacho": "Menacho et al. (2026) - extraction",
}

# Menacho and Naegler cover only energy-transition / energy-technology material
# use, so their series sit far below total global production. Each scenario is
# lifted by the constant gap to the USGS total in its anchor year.
SCENARIO_OFFSET_ANCHORS = {
    "Menacho": 2020,
    "Naegler": 2015,
}

# Commodities whose regressions or scenario coverage are too weak to support a
# meaningful projection; their scenario figures carry a visible warning.
INSUFFICIENT_DATA_COMMODITIES = {
    "gold",
    "cobalt",
    "iron",
    "lithium",
    "manganese",
    "platinum",
}

# R^2 below this (or non-finite) marks a projection as low confidence.
LOW_CONFIDENCE_R2 = 0.3

SCENARIO_YEAR_MIN = 2020
SCENARIO_YEAR_MAX = 2050
PLOT_YEAR_MIN = 1990

# The ore-grade-vs-year regression is treated as a forward projection only: it
# is drawn, and pooled into the min/mid/max envelope, from this year onward,
# not overlaid on the historical record it was fitted to.
TIME_REGRESSION_START_YEAR = 2025

# 1 tonne == 1,000 kg; 1 megatonne == 1,000,000 tonnes.
KILOGRAMS_TO_TONNES = 1_000.0
TONNES_TO_MEGATONNES = 1_000_000.0

# Tokens that represent missing data or dead external links -> NaN.
_MISSING_TOKENS = {
    "",
    "NA",
    "N/A",
    "#N/A",
    "#REF!",
    "#VALUE!",
    "#NAME?",
    "#DIV/0!",
    "#NULL!",
    "#NUM!",
    "NAN",
    "NONE",
}

YEAR_MIN = 1991
YEAR_MAX = 2025


def ensure_dirs() -> None:
    """Create all output directories used by the pipeline if missing."""
    for directory in (
        PROCESSED_DIR,
        FIGURES_HISTORICAL_COMPACT_DIR,
        FIGURES_HISTORICAL_EXTENDED_DIR,
        FIGURES_SCENARIOS_DIR,
        TABLES_DIR,
        REGRESSION_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def commodity_from_filename(path: str | Path) -> str:
    """Extract the commodity name from a raw export file name.

    The raw files are named ``SPGlobal_Export_ore_grade_<commodity>.xls``.

    Args:
        path: Path of the raw export file.

    Returns:
        The lower-case commodity name.
    """
    stem = Path(path).stem
    prefix = "SPGlobal_Export_ore_grade_"
    if stem.startswith(prefix):
        stem = stem[len(prefix) :]
    return stem.lower()


def clean_value(value: object) -> object:
    """Normalise a single raw cell value.

    Missing-data tokens and dead external-link error values are converted to
    ``NaN``; everything else is returned unchanged.

    Args:
        value: Raw cell value.

    Returns:
        ``NaN`` for missing tokens, the stripped string for text, else the input.
    """
    if value is None:
        return np.nan
    if isinstance(value, float) and np.isnan(value):
        return np.nan
    if isinstance(value, str):
        token = value.strip()
        if token.upper() in _MISSING_TOKENS:
            return np.nan
        return token
    return value


def parse_year(value: object) -> int | None:
    """Parse a ``20XXY`` style year label into an integer year.

    Args:
        value: Raw year label.

    Returns:
        The four-digit year, or ``None`` when none can be found.
    """
    if value is None:
        return None
    text = str(value)
    match = re.search(r"(19|20)\d{2}", text)
    if match:
        return int(match.group(0))
    return None


def to_numeric(series: pd.Series) -> pd.Series:
    """Coerce an already token-cleaned series to numeric, invalid -> NaN.

    Args:
        series: Series to convert.

    Returns:
        Numeric series.
    """
    return pd.to_numeric(series, errors="coerce")
