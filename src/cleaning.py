"""Read and clean raw SPGlobal ore-grade ``.xls`` exports into tidy tables.

Reads the exports from ``data/raw/SPGlobal`` and writes one tidy CSV per
commodity to ``data/processed``.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .utils import (
    COL_GRADE,
    COL_PRODUCTION_T,
    COL_YEAR,
    GRAMS_PER_TONNE_PER_PCT,
    KILOTONNES_TO_TONNES,
    LI2O_TO_LI,
    METADATA_END,
    METADATA_START,
    PROCESSED_DIR,
    SERIES_PRODUCTION,
    SERIES_PRODUCTION_RECOVERED,
    THOUSAND_TROY_OZ_TO_TONNES,
    clean_value,
    commodity_from_filename,
    ensure_dirs,
    parse_year,
    to_numeric,
)

# Row positions (0-indexed) within the raw sheet.
_HEADER_ROW = 4  # row 5: column headers / series names
_YEAR_ROW = 5  # row 6: year labels below each series column
_FIRST_DATA_ROW = 7  # rows 1-4 skipped, row 5 header, row 6 years, row 7 dead links


def _production_factor(header_upper: str) -> float:
    """Return the multiplier to convert a production column to tonnes.

    ORE_PROCESSED and RECOVERED_METAL in (kilo)tonnes/ounces are all normalised
    to tonnes so every commodity is comparable and matches the USGS data.

    Args:
        header_upper: Upper-cased production column header.

    Returns:
        Factor that converts the column values to tonnes.
    """
    if "KILOTONNES" in header_upper:
        return KILOTONNES_TO_TONNES
    if "000_OZ" in header_upper or "000OZ" in header_upper:
        return THOUSAND_TROY_OZ_TO_TONNES
    # ORE_PROCESSED_MASS_BY_PERIOD and any *_TONNES header are already tonnes.
    return 1.0


def load_raw_xls(path: str | Path) -> pd.DataFrame:
    """Load a raw legacy ``.xls`` export with no header parsing.

    Args:
        path: Path of the export file.

    Returns:
        The raw sheet as a header-less frame.
    """
    return pd.read_excel(path, header=None, engine="xlrd")


def _find_header_index(header: list[object], name: str) -> int | None:
    """Return the index of the header cell equal to ``name``, or ``None``."""
    for i, value in enumerate(header):
        if isinstance(value, str) and value.strip().upper() == name:
            return i
    return None


def clean_dataframe(raw: pd.DataFrame, commodity: str) -> pd.DataFrame:
    """Turn a raw sheet into a tidy long table.

    Output columns: ``commodity``, all metadata columns (PROP_NAME..PRODUCTION_FORMS),
    ``year``, ``ore_processed_mass_by_period`` and ``head_grd_pct``.

    Args:
        raw: Raw sheet from ``load_raw_xls``.
        commodity: Commodity name.

    Returns:
        The tidy long table.

    Raises:
        ValueError: If the metadata column range is missing from the header.
    """
    header = [clean_value(v) for v in raw.iloc[_HEADER_ROW].tolist()]
    year_labels = raw.iloc[_YEAR_ROW].tolist()

    # Drop rows 1-4, header row, year row and the dead-link row (row 7).
    data = raw.iloc[_FIRST_DATA_ROW:].reset_index(drop=True)

    # --- Metadata columns ---------------------------------------------------
    meta_start = _find_header_index(header, METADATA_START)
    meta_end = _find_header_index(header, METADATA_END)
    if meta_start is None or meta_end is None:
        raise ValueError(
            f"[{commodity}] could not locate metadata range "
            f"{METADATA_START!r}..{METADATA_END!r} in header row."
        )
    meta_indices = list(range(meta_start, meta_end + 1))
    meta_names = [header[i] for i in meta_indices]
    meta_df = data.iloc[:, meta_indices].apply(lambda col: col.map(clean_value))
    meta_df.columns = meta_names
    if "PROP_ID" in meta_df.columns:
        meta_df["PROP_ID"] = to_numeric(meta_df["PROP_ID"])

    # --- Series columns (production + grade), keyed by year -----------------
    # The layout is always: metadata, then the production block, then the
    # ore-grade block. The production block carries a reliable label
    # (ORE_PROCESSED_MASS_BY_PERIOD, or RECOVERED_METAL_KILOTONNES in kilotonnes);
    # the grade series is then every year-column that comes after it. This is
    # positional on purpose because the grade header varies by commodity
    # (HEAD_GRD_PCT, HEAD_GRD, MANGANESE_HEAD_GRD, HEAD_GRD_G_PER_TONNE) and can
    # even be a dead external link (e.g. lithium).
    prod_cols: dict[int, int] = {}
    prod_indices: list[int] = []
    prod_factor = 1.0
    for i in range(meta_end + 1, len(header)):
        if parse_year(year_labels[i]) is None:
            continue
        label = header[i]
        if not isinstance(label, str):
            continue
        upper = label.upper()
        if SERIES_PRODUCTION in upper or SERIES_PRODUCTION_RECOVERED in upper:
            prod_cols[parse_year(year_labels[i])] = i
            prod_indices.append(i)
            prod_factor = _production_factor(upper)

    last_prod = max(prod_indices) if prod_indices else meta_end
    grade_cols: dict[int, int] = {}
    grade_is_gpt = False
    for i in range(last_prod + 1, len(header)):
        year = parse_year(year_labels[i])
        if year is None:
            continue
        grade_cols[year] = i
        label = header[i]
        if isinstance(label, str) and "G_PER_TONNE" in label.upper():
            grade_is_gpt = True

    def build_wide(
        colmap: dict[int, int], divide_by: float | None = None
    ) -> pd.DataFrame | None:
        if not colmap:
            return None
        cols = {}
        for year, idx in colmap.items():
            series = to_numeric(data.iloc[:, idx].map(clean_value))
            if divide_by is not None:
                series = series / divide_by
            cols[year] = series
        return pd.DataFrame(cols)

    prod_wide = build_wide(prod_cols)
    if prod_wide is not None and prod_factor != 1.0:
        # Normalise recovered metal (kilotonnes or thousand troy oz) to tonnes.
        prod_wide = prod_wide * prod_factor
    # e.g. gold / PGMs report grade in grams/tonne -> convert to percent.
    grade_wide = build_wide(
        grade_cols, divide_by=GRAMS_PER_TONNE_PER_PCT if grade_is_gpt else None
    )

    # --- Reshape to tidy long ----------------------------------------------
    meta_df = meta_df.reset_index(drop=True)
    meta_df.insert(0, "row_id", range(len(meta_df)))

    def melt_wide(wide: pd.DataFrame | None, value_name: str) -> pd.DataFrame:
        if wide is None:
            return pd.DataFrame(columns=["row_id", COL_YEAR, value_name])
        wide = wide.copy()
        wide.insert(0, "row_id", range(len(wide)))
        return wide.melt(id_vars="row_id", var_name=COL_YEAR, value_name=value_name)

    prod_long = melt_wide(prod_wide, COL_PRODUCTION_T)
    grade_long = melt_wide(grade_wide, COL_GRADE)

    merged = pd.merge(prod_long, grade_long, on=["row_id", COL_YEAR], how="outer")
    merged = merged.dropna(subset=[COL_PRODUCTION_T, COL_GRADE], how="all")

    result = pd.merge(merged, meta_df, on="row_id", how="left")
    result = result.drop(columns="row_id")
    result[COL_YEAR] = result[COL_YEAR].astype(int)
    result.insert(0, "commodity", commodity)

    if commodity == "lithium":
        # Lithium reports total ore mass and grade as % Li2O, not recovered metal.
        # Convert to lithium metal content (tonnes): ore mass x grade fraction x
        # the Li mass fraction of Li2O, so it matches the USGS Li production.
        result[COL_PRODUCTION_T] = (
            result[COL_PRODUCTION_T] * result[COL_GRADE] / 100.0 * LI2O_TO_LI
        )

    # Order columns: commodity, metadata, year, series values.
    ordered = ["commodity", *meta_names, COL_YEAR, COL_PRODUCTION_T, COL_GRADE]
    result = result[ordered]

    sort_key = "PROP_NAME" if "PROP_NAME" in result.columns else COL_YEAR
    result = result.sort_values([sort_key, COL_YEAR]).reset_index(drop=True)
    return result


def save_processed(df: pd.DataFrame, commodity: str) -> Path:
    """Write a cleaned tidy table to ``data/processed/<commodity>.csv``.

    Args:
        df: Tidy table.
        commodity: Commodity name used for the file name.

    Returns:
        Path of the written CSV.
    """
    ensure_dirs()
    out_path = PROCESSED_DIR / f"{commodity}.csv"
    df.to_csv(out_path, index=False)
    return out_path


def clean_file(path: str | Path) -> tuple[str, pd.DataFrame]:
    """Load, clean and save a single raw export.

    Args:
        path: Path of the raw export file.

    Returns:
        The commodity name and its tidy table.
    """
    commodity = commodity_from_filename(path)
    raw = load_raw_xls(path)
    tidy = clean_dataframe(raw, commodity)
    save_processed(tidy, commodity)
    return commodity, tidy
