"""Load USGS total annual mine production (tonnes) per commodity.

Reads ``data/raw/USGS`` (commodities on rows, years on columns) and maps the rows
to the SPGlobal commodity keys; PGMs are Platinum plus Palladium, and gold and
iron have no USGS line.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .utils import RAW_DIR, USGS_COMMODITY_MAP, USGS_DIR, USGS_FILENAME


def _find_usgs_file() -> Path | None:
    """Locate the USGS CSV in the USGS or raw data folder.

    Returns:
        Path of the file, or ``None`` if it does not exist.
    """
    for base in (USGS_DIR, RAW_DIR):
        candidate = base / USGS_FILENAME
        if candidate.exists():
            return candidate
    return None


def load_usgs_production(path: str | Path | None = None) -> pd.DataFrame | None:
    """Load the USGS table indexed by commodity name, columns = integer years.

    Args:
        path: Optional CSV path; defaults to the file in the data folders.

    Returns:
        The production table, or ``None`` if the file is missing.
    """
    file_path = Path(path) if path else _find_usgs_file()
    if file_path is None or not file_path.exists():
        return None
    df = pd.read_csv(file_path)
    df = df.set_index(df.columns[0])
    df.index = df.index.astype(str).str.strip()
    df.columns = [int(str(c).strip()) for c in df.columns]
    return df


def usgs_production_for(
    commodity: str, usgs_df: pd.DataFrame | None
) -> pd.Series | None:
    """Return a year-indexed production Series (tonnes) for a commodity, or None.

    For PGMs the mapped rows (Platinum, Palladium) are summed.

    Args:
        commodity: SPGlobal commodity key.
        usgs_df: Table from ``load_usgs_production``.

    Returns:
        Annual production in tonnes, or ``None`` if unavailable.
    """
    if usgs_df is None:
        return None
    names = USGS_COMMODITY_MAP.get(commodity)
    if not names:
        return None
    rows = [n for n in names if n in usgs_df.index]
    if not rows:
        return None
    series = usgs_df.loc[rows].sum(axis=0, min_count=1)
    series.index = [int(y) for y in series.index]
    return series.sort_index()
