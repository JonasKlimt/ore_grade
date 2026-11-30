"""Load commodity closing prices from the SPGlobal prices export.

Reads ``data/raw/SPGlobal/SPGlobal_Export_prices.xls`` and returns annual means
that ``src/regression.py`` and the figures use as the price variable.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .utils import SPGLOBAL_DIR, SPGLOBAL_PRICES_FILENAME

# Maps SPGlobal commodity keys to (column name in the file, unit label).
# Commodities not listed (iron, lithium, manganese) have no price column.
SPGLOBAL_PRICE_MAP: dict[str, tuple[str, str]] = {
    "cobalt": ("LME-Cobalt Cash", "USD/tonne"),
    "copper": ("LME-Copper Grade A Cash", "USD/tonne"),
    "gold": ("LBMA-Gold Bullion", "USD/troy oz"),
    "lead": ("LME-Lead Cash", "USD/tonne"),
    "nickel": ("LME-Nickel Cash", "USD/tonne"),
    "platinum": ("LBMA-Platinum", "USD/troy oz"),
    "zinc": ("LME-SHG Zinc 99.995% Cash", "USD/tonne"),
}


def load_spglobal_prices(path: str | Path | None = None) -> pd.DataFrame | None:
    """Load the SPGlobal prices XLS and return an annual mean DataFrame.

    Rows 0-1: blank; row 2: instrument names; row 3: 'PRICECLOSE'; row 4+: data.
    Monthly values are aggregated to annual means. The returned DataFrame is
    indexed by integer year with one column per instrument name.

    Args:
        path: Optional path of the prices file; defaults to the SPGlobal folder.

    Returns:
        Annual mean prices, or ``None`` if the file does not exist.
    """
    file_path = Path(path) if path else SPGLOBAL_DIR / SPGLOBAL_PRICES_FILENAME
    if not file_path.exists():
        return None
    raw = pd.read_excel(file_path, header=None, engine="xlrd")

    col_names: list[str] = raw.iloc[2, 1:].tolist()
    data = raw.iloc[4:].copy()
    data.columns = ["date"] + col_names
    data["date"] = pd.to_datetime(data["date"], errors="coerce")
    data = data.dropna(subset=["date"])
    data["year"] = data["date"].dt.year.astype(int)

    for col in col_names:
        data[col] = pd.to_numeric(data[col], errors="coerce")

    annual = data.groupby("year")[col_names].mean()
    annual.index.name = "year"
    return annual


def price_for(commodity: str, prices_df: pd.DataFrame | None) -> pd.Series | None:
    """Return a year-indexed closing price Series for *commodity*, or None.

    The Series ``.name`` attribute carries the unit label (e.g. 'USD/tonne')
    for use as a y-axis label in figures.

    Args:
        commodity: SPGlobal commodity key.
        prices_df: Table from ``load_spglobal_prices``.

    Returns:
        Annual price series, or ``None`` if no price is available.
    """
    entry = SPGLOBAL_PRICE_MAP.get(commodity)
    if prices_df is None or entry is None:
        return None
    col, unit = entry
    if col not in prices_df.columns:
        return None
    series = pd.to_numeric(prices_df[col], errors="coerce").dropna()
    series.index = series.index.astype(int)
    series = series.sort_index()
    series.name = unit
    return series
