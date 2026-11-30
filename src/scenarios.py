"""Future demand / extraction scenarios and the ore grades implied by them.

Reads the IEA, Naegler et al. and Menacho et al. scenario files from ``data/raw`` and
harmonises them to tonnes per year up to 2050. Each scenario is turned into an ore-grade
trajectory with the regressions from ``src/regression.py`` and saved to ``reports/tables``.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd

from .regression import (
    REG_ANNUAL,
    REG_CUMULATIVE,
    REG_TIME,
    FitDict,
    FitsByCommodity,
    predict,
)
from .usgs import usgs_production_for
from .utils import (
    IEA_COMMODITY_MAP,
    IEA_DIR,
    IEA_FILENAME,
    IEA_SHEET,
    KILOGRAMS_TO_TONNES,
    LOW_CONFIDENCE_R2,
    MENACHO_COMMODITY_MAP,
    MENACHO_DIR,
    MENACHO_FILES,
    NAEGLER_COMMODITY_MAP,
    NAEGLER_DIR,
    NAEGLER_FILENAME,
    NAEGLER_SHEET,
    SCENARIO_OFFSET_ANCHORS,
    SCENARIO_YEAR_MAX,
    SCENARIO_YEAR_MIN,
    TABLES_DIR,
    TIME_REGRESSION_START_YEAR,
    TONNES_TO_MEGATONNES,
    KILOTONNES_TO_TONNES,
    ensure_dirs,
)

# Columns of the tidy scenario frame passed between the functions below.
SCENARIO_COLUMNS = ["commodity", "source", "scenario", "variant", "year", "annual_t"]

# Identify one scenario trajectory.
_TRAJECTORY_KEYS = ["commodity", "source", "scenario", "variant"]

# IEA scenario -> {year: column index} on the header=None sheet. 2024 is a
# single historical base-year column shared by all three scenarios.
_IEA_SCENARIO_COLUMNS = {
    "Stated Policies": {2024: 1, 2030: 3, 2035: 4, 2040: 5, 2045: 6, 2050: 7},
    "Announced Pledges": {2024: 1, 2030: 9, 2035: 10, 2040: 11, 2045: 12, 2050: 13},
    "Net Zero by 2050": {2024: 1, 2030: 15, 2035: 16, 2040: 17, 2045: 18, 2050: 19},
}


def _empty() -> pd.DataFrame:
    """Return an empty frame with the tidy scenario columns."""
    return pd.DataFrame({c: pd.Series(dtype=object) for c in SCENARIO_COLUMNS})


# ---------------------------------------------------------------------------
# Loaders -- each returns a tidy frame with SCENARIO_COLUMNS, values in tonnes
# ---------------------------------------------------------------------------
def load_iea(path: Path | None = None) -> pd.DataFrame:
    """Load the IEA Global Critical Minerals Outlook "Total demand" rows (kt -> t).

    Args:
        path: Optional workbook path; defaults to the IEA data folder.

    Returns:
        Tidy scenario frame, empty if the file is missing.
    """
    path = path or (IEA_DIR / IEA_FILENAME)
    if not path.exists():
        return _empty()

    raw = pd.read_excel(path, sheet_name=IEA_SHEET, header=None)

    # Commodity blocks are announced by a row holding only a label in column 0;
    # every data row below it belongs to that commodity until the next such row.
    value_cols = [c for c in raw.columns if c != 0]
    is_block_header = raw[0].notna() & raw[value_cols].isna().all(axis=1)
    block_commodity = raw[0].where(is_block_header).ffill()

    is_total = raw[0].astype(str).str.strip() == "Total demand"

    rows = []
    for idx in raw.index[is_total]:
        label = str(block_commodity.loc[idx]).strip()
        commodity = IEA_COMMODITY_MAP.get(label)
        if commodity is None:
            continue  # aggregates such as magnet REE / graphite have no project key
        for scenario, year_cols in _IEA_SCENARIO_COLUMNS.items():
            for year, col in year_cols.items():
                value = pd.to_numeric(raw.iat[idx, col], errors="coerce")
                if pd.isna(value):
                    continue
                rows.append(
                    {
                        "commodity": commodity,
                        "source": "IEA",
                        "scenario": scenario,
                        "variant": "",
                        "year": int(year),
                        "annual_t": float(value) * KILOTONNES_TO_TONNES,
                    }
                )
    return pd.DataFrame(rows, columns=SCENARIO_COLUMNS)


def load_naegler(path: Path | None = None) -> pd.DataFrame:
    """Load Naegler et al. (2025) Fig2 quantities, roadmap RM1 only (t/a -> t).

    Args:
        path: Optional workbook path; defaults to the Naegler data folder.

    Returns:
        Tidy scenario frame, empty if the file is missing.
    """
    path = path or (NAEGLER_DIR / NAEGLER_FILENAME)
    if not path.exists():
        return _empty()

    raw = pd.read_excel(path, sheet_name=NAEGLER_SHEET)
    # The file already contains RM1 only, but filter defensively so a future
    # re-export that adds RM2 does not silently double every trajectory.
    raw = raw[(raw["roadmap"] == "RM1") & (raw["region"] == "World")]

    year_cols = [c for c in raw.columns if isinstance(c, (int, np.integer))]
    long = raw.melt(
        id_vars=["scenario", "commodity"],
        value_vars=year_cols,
        var_name="year",
        value_name="annual_t",
    )
    long["commodity"] = long["commodity"].map(NAEGLER_COMMODITY_MAP)
    long = long.dropna(subset=["commodity", "annual_t"])

    long["source"] = "Naegler"
    long["variant"] = ""
    long["year"] = long["year"].astype(int)
    long["annual_t"] = long["annual_t"].astype(float)  # already t/a
    return long[SCENARIO_COLUMNS].reset_index(drop=True)


def load_menacho(directory: Path | None = None) -> pd.DataFrame:
    """Menacho et al. (2026) Fig4 quantities, both recycling variants (kg -> t).

    Scenario names are reused across the three IAMs with different meanings, so
    the scenario key is ``"<model>|<scenario>"``.

    Args:
        directory: Optional folder; defaults to the Menacho data folder.

    Returns:
        Tidy scenario frame, empty if no file is found.
    """
    directory = directory or MENACHO_DIR
    frames = []
    for variant, filename in MENACHO_FILES.items():
        path = directory / filename
        if not path.exists():
            continue
        book = pd.read_excel(path, sheet_name=None)
        for sheet, raw in book.items():
            commodity = MENACHO_COMMODITY_MAP.get(str(sheet).strip())
            if commodity is None:
                continue
            df = raw.dropna(subset=["value", "year"]).copy()
            df = df[df["year"] <= SCENARIO_YEAR_MAX]
            if df.empty:
                continue
            frames.append(
                pd.DataFrame(
                    {
                        "commodity": commodity,
                        "source": "Menacho",
                        "scenario": df["model"].astype(str)
                        + "|"
                        + df["scenario"].astype(str),
                        "variant": variant,
                        "year": df["year"].astype(int),
                        "annual_t": df["value"].astype(float) / KILOGRAMS_TO_TONNES,
                    }
                )
            )
    if not frames:
        return _empty()
    return pd.concat(frames, ignore_index=True)[SCENARIO_COLUMNS]


def load_all_scenarios() -> pd.DataFrame:
    """Concatenate every available scenario source.

    Returns:
        Tidy scenario frame, empty if no source is available.
    """
    frames = [f for f in (load_iea(), load_naegler(), load_menacho()) if not f.empty]
    if not frames:
        return _empty()
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------------------
# Harmonisation
# ---------------------------------------------------------------------------
def apply_usgs_offset(
    df: pd.DataFrame,
    usgs_df: pd.DataFrame | None,
    anchors: dict[str, int] | None = None,
) -> pd.DataFrame:
    """Lift transition-only scenarios to a total-production basis.

    Naegler and Menacho cover only energy-transition material use, so every
    trajectory of a source listed in ``anchors`` gets the constant
    ``USGS(anchor) - scenario(anchor)`` added to all years. This is a crude way
    to account for other sectors: it keeps their demand flat at the anchor year
    level up to 2050.

    Args:
        df: Tidy scenario frame.
        usgs_df: USGS production table.
        anchors: Anchor year per source; defaults to ``SCENARIO_OFFSET_ANCHORS``.

    Returns:
        Copy of ``df`` with an ``offset_t`` column (0 for sources that need no
        correction, such as the IEA totals).
    """
    anchors = SCENARIO_OFFSET_ANCHORS if anchors is None else anchors
    out = df.copy()
    out["offset_t"] = 0.0

    usgs_cache: dict[str, pd.Series | None] = {}
    for (commodity, source, _, _), group in out.groupby(_TRAJECTORY_KEYS, dropna=False):
        anchor = anchors.get(source)
        if anchor is None:
            continue

        if commodity not in usgs_cache:
            usgs_cache[commodity] = usgs_production_for(commodity, usgs_df)
        usgs = usgs_cache[commodity]
        if usgs is None or anchor not in usgs.index or pd.isna(usgs.loc[anchor]):
            continue  # no anchor available -> leave the series uncorrected

        at_anchor = group.loc[group["year"] == anchor, "annual_t"]
        if at_anchor.empty or pd.isna(at_anchor.iloc[0]):
            continue

        offset = float(usgs.loc[anchor]) - float(at_anchor.iloc[0])
        out.loc[group.index, "annual_t"] += offset
        out.loc[group.index, "offset_t"] = offset

    return out


def interpolate_annual(
    df: pd.DataFrame,
    year_min: int = SCENARIO_YEAR_MIN,
    year_max: int = SCENARIO_YEAR_MAX,
) -> pd.DataFrame:
    """Put every trajectory on a 1-year grid by linear interpolation.

    Interpolation happens strictly *between* a series' own first and last
    reported year -- nothing is extrapolated -- and the result is then clipped
    to ``[year_min, year_max]``. IEA therefore still starts at 2024.

    Args:
        df: Tidy scenario frame with an ``offset_t`` column.
        year_min: First year kept.
        year_max: Last year kept.

    Returns:
        Annual trajectories.
    """
    frames = []
    for keys, group in df.groupby(_TRAJECTORY_KEYS, dropna=False):
        series = group.set_index("year")["annual_t"].sort_index().dropna()
        series = series[series.index <= year_max]
        if series.empty:
            continue

        grid = pd.RangeIndex(int(series.index.min()), int(series.index.max()) + 1)
        dense = series.reindex(grid).interpolate(method="index")
        dense = dense.loc[(dense.index >= year_min) & (dense.index <= year_max)]
        if dense.empty:
            continue

        frame = pd.DataFrame(
            {"year": dense.index.astype(int), "annual_t": dense.to_numpy()}
        )
        for key, value in zip(_TRAJECTORY_KEYS, keys):
            frame[key] = value
        frame["offset_t"] = group["offset_t"].iloc[0]
        frames.append(frame)

    if not frames:
        return df.iloc[0:0].copy()
    return pd.concat(frames, ignore_index=True)


def build_scenario_cumulative(
    df: pd.DataFrame, cumulative_table: pd.DataFrame
) -> pd.DataFrame:
    """Add a ``cumulative_t`` column.

    Years covered by the USGS record take the historical cumulative value, so
    every scenario shares an identical baseline; from the first year beyond it,
    the scenario's own annual production is accumulated on top.

    Args:
        df: Annual scenario frame.
        cumulative_table: Years x commodity historical cumulative production.

    Returns:
        Copy of ``df`` (sorted per trajectory) with ``cumulative_t``.
    """
    last_hist_year = int(cumulative_table.index.max())
    frames = []
    for keys, group in df.groupby(_TRAJECTORY_KEYS, dropna=False):
        commodity = keys[0]
        group = group.sort_values("year").copy()

        if commodity not in cumulative_table.columns:
            group["cumulative_t"] = np.nan
            frames.append(group)
            continue

        hist = cumulative_table[commodity]
        historical = group["year"] <= last_hist_year
        # Series that begin after the USGS record seed from its last value.
        seed = float(hist.dropna().iloc[-1])
        future_cumsum = group["annual_t"].where(~historical, 0.0).cumsum()
        last_hist_value = hist.reindex(group["year"]).where(historical).ffill()
        base = last_hist_value.fillna(seed).to_numpy()
        group["cumulative_t"] = np.where(
            historical, hist.reindex(group["year"]).to_numpy(), base + future_cumsum
        )
        frames.append(group)

    if not frames:
        out = df.copy()
        out["cumulative_t"] = pd.Series(dtype=float)
        return out
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------------------
# Ore-grade projection
# ---------------------------------------------------------------------------
def _fit_for(fits: FitsByCommodity | None, commodity: str, key: str) -> FitDict | None:
    """Return the fit of a regression type for a commodity, or ``None``."""
    return ((fits or {}).get(commodity) or {}).get(key)


def _r2(fit: FitDict | None) -> float:
    """Return the R^2 of a fit, or NaN if there is no fit."""
    return float(fit.get("r2", np.nan)) if fit else np.nan


def project_ore_grades(df: pd.DataFrame, fits: FitsByCommodity | None) -> pd.DataFrame:
    """Add ore-grade columns implied by the annual and cumulative regressions.

    Args:
        df: Scenario frame with ``annual_t`` and ``cumulative_t``.
        fits: Fits from ``regression.fit_all``.

    Returns:
        Copy of ``df`` with projected grades and the R^2 of each regression.
    """
    out = df.copy()
    out["ore_grade_from_annual_pct"] = np.nan
    out["ore_grade_from_cumulative_pct"] = np.nan
    out["r2_annual"] = np.nan
    out["r2_cumulative"] = np.nan

    for commodity, group in out.groupby("commodity"):
        fit_annual = _fit_for(fits, commodity, REG_ANNUAL)
        fit_cum = _fit_for(fits, commodity, REG_CUMULATIVE)

        if fit_annual:
            out.loc[group.index, "ore_grade_from_annual_pct"] = predict(
                fit_annual, group["annual_t"].to_numpy()
            )
            out.loc[group.index, "r2_annual"] = _r2(fit_annual)
        if fit_cum:
            out.loc[group.index, "ore_grade_from_cumulative_pct"] = predict(
                fit_cum, group["cumulative_t"].to_numpy()
            )
            out.loc[group.index, "r2_cumulative"] = _r2(fit_cum)

    return out


def time_regression_series(
    commodity: str, fits: FitsByCommodity | None, years: Iterable[int]
) -> pd.Series | None:
    """Ore grade predicted from the year-only regression.

    Args:
        commodity: Commodity key.
        fits: Fits from ``regression.fit_all``.
        years: Years to predict.

    Returns:
        Year-indexed grades, or ``None`` if there is no time fit.
    """
    fit = _fit_for(fits, commodity, REG_TIME)
    if not fit:
        return None
    years = np.asarray(list(years), dtype=float)
    return pd.Series(predict(fit, years), index=years.astype(int))


def aggregate_bounds(
    df: pd.DataFrame, fits: FitsByCommodity | None = None
) -> pd.DataFrame:
    """Pooled min / mid / max per commodity and year.

    Production bounds pool every scenario from every source. Ore-grade bounds
    additionally pool both regression bases plus, from
    ``TIME_REGRESSION_START_YEAR`` onward, the ore-grade-vs-year regression
    treated as one more scenario -- so the band spans the full spread of
    projections rather than one regression's spread.

    Args:
        df: Scenario frame from ``project_ore_grades``.
        fits: Fits from ``regression.fit_all``; omit to skip the time regression.

    Returns:
        Min / mid / max production and ore grade per commodity and year.
    """
    if df.empty:
        return pd.DataFrame(
            columns=[
                "commodity",
                "year",
                "annual_t_min",
                "annual_t_mid",
                "annual_t_max",
                "ore_grade_pct_min",
                "ore_grade_pct_mid",
                "ore_grade_pct_max",
            ]
        )

    grades = df.melt(
        id_vars=["commodity", "year"],
        value_vars=["ore_grade_from_annual_pct", "ore_grade_from_cumulative_pct"],
        value_name="ore_grade_pct",
    ).dropna(subset=["ore_grade_pct"])[["commodity", "year", "ore_grade_pct"]]

    if fits is not None:
        time_frames = []
        for commodity in df["commodity"].unique():
            years = sorted(
                y
                for y in df.loc[df["commodity"] == commodity, "year"].unique()
                if y >= TIME_REGRESSION_START_YEAR
            )
            series = time_regression_series(commodity, fits, years) if years else None
            if series is None:
                continue
            series = series[np.isfinite(series)]
            time_frames.append(
                pd.DataFrame(
                    {
                        "commodity": commodity,
                        "year": series.index.astype(int),
                        "ore_grade_pct": series.to_numpy(),
                    }
                )
            )
        if time_frames:
            grades = pd.concat([grades, *time_frames], ignore_index=True)

    prod = df.groupby(["commodity", "year"])["annual_t"].agg(["min", "max"])
    prod.columns = ["annual_t_min", "annual_t_max"]
    prod["annual_t_mid"] = (prod["annual_t_min"] + prod["annual_t_max"]) / 2.0

    if grades.empty:
        grade = pd.DataFrame(
            index=prod.index,
            columns=["ore_grade_pct_min", "ore_grade_pct_max", "ore_grade_pct_mid"],
            dtype=float,
        )
    else:
        grade = grades.groupby(["commodity", "year"])["ore_grade_pct"].agg(
            ["min", "max"]
        )
        grade.columns = ["ore_grade_pct_min", "ore_grade_pct_max"]
        grade["ore_grade_pct_mid"] = (
            grade["ore_grade_pct_min"] + grade["ore_grade_pct_max"]
        ) / 2.0

    out = prod.join(grade, how="outer").reset_index()
    return (
        out[
            [
                "commodity",
                "year",
                "annual_t_min",
                "annual_t_mid",
                "annual_t_max",
                "ore_grade_pct_min",
                "ore_grade_pct_mid",
                "ore_grade_pct_max",
            ]
        ]
        .sort_values(["commodity", "year"])
        .reset_index(drop=True)
    )


# Relative half-width of the fallback ore-grade band used for commodities that
# no scenario source covers (currently gold only), at the first and last
# projection year; the band grows linearly between them. Deliberately
# arbitrary and NOT data-driven -- it is a placeholder uncertainty in place of
# a scenario spread.
TIME_REGRESSION_FALLBACK_REL_ERROR_START = 0.20
TIME_REGRESSION_FALLBACK_REL_ERROR_END = 0.80


def add_time_regression_fallback_bounds(
    bounds: pd.DataFrame,
    fits: FitsByCommodity | None,
    rel_error_start: float = TIME_REGRESSION_FALLBACK_REL_ERROR_START,
    rel_error_end: float = TIME_REGRESSION_FALLBACK_REL_ERROR_END,
) -> pd.DataFrame:
    """Append time-regression rows for commodities without scenario coverage.

    For every commodity that has an ore-grade-vs-year fit but no rows in
    ``bounds`` (no IEA/Naegler/Menacho scenario covers it -- currently gold
    only), the pooled ore-grade trajectory is the time regression itself,
    evaluated from ``TIME_REGRESSION_START_YEAR`` to ``SCENARIO_YEAR_MAX``.

    The min/max columns are a symmetric band around the regression value whose
    half-width grows linearly from ``rel_error_start`` at
    ``TIME_REGRESSION_START_YEAR`` to ``rel_error_end`` at
    ``SCENARIO_YEAR_MAX``. This band is ARBITRARY and not data-driven.
    Production columns are left empty because there is no scenario basis for
    future production of these commodities.

    Args:
        bounds: Pooled bounds from ``aggregate_bounds``.
        fits: Fits from ``regression.fit_all``.
        rel_error_start: Relative half-width of the band in the first year.
        rel_error_end: Relative half-width of the band in the last year.

    Returns:
        ``bounds`` with the fallback rows appended.
    """
    if fits is None:
        return bounds

    covered = set(bounds["commodity"].unique()) if not bounds.empty else set()
    rows = []
    for commodity in sorted(fits):
        if commodity in covered:
            continue
        fit = _fit_for(fits, commodity, REG_TIME)
        if not fit:
            continue
        years = np.arange(
            TIME_REGRESSION_START_YEAR, SCENARIO_YEAR_MAX + 1, dtype=float
        )
        mid = predict(fit, years)
        rel_errors = np.linspace(rel_error_start, rel_error_end, len(years))
        for year, value, rel_error in zip(years.astype(int), mid, rel_errors):
            if not np.isfinite(value):
                continue
            rows.append(
                {
                    "commodity": commodity,
                    "year": int(year),
                    "annual_t_min": np.nan,
                    "annual_t_mid": np.nan,
                    "annual_t_max": np.nan,
                    "ore_grade_pct_min": float(value) * (1.0 - rel_error),
                    "ore_grade_pct_mid": float(value),
                    "ore_grade_pct_max": float(value) * (1.0 + rel_error),
                }
            )
    if not rows:
        return bounds
    combined = pd.concat([bounds, pd.DataFrame(rows)], ignore_index=True)
    return combined.sort_values(["commodity", "year"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Output table
# ---------------------------------------------------------------------------
_IRON_CAVEAT = (
    "USGS iron is tonnes of ore while the scenarios report tonnes of iron metal; "
    "the offset absorbs the level difference but not the growth-rate difference"
)
_OFFSET_CAVEAT = {
    "Menacho": "energy-technology extraction only; lifted to the USGS 2020 total",
    "Naegler": "energy-transition demand only; lifted to the USGS 2015 total",
}


def _caveat(commodity: str, source: str) -> str:
    """Return the caveat text for a commodity and scenario source."""
    parts = []
    if source in _OFFSET_CAVEAT:
        parts.append(_OFFSET_CAVEAT[source])
    if commodity == "iron":
        parts.append(_IRON_CAVEAT)
    return "; ".join(parts)


def _is_low_confidence(row: pd.Series) -> bool:
    """Return True if either regression R^2 is missing or below the threshold."""
    for key in ("r2_annual", "r2_cumulative"):
        value = row.get(key, np.nan)
        if not np.isfinite(value) or value < LOW_CONFIDENCE_R2:
            return True
    return False


def build_scenario_table(scenarios: pd.DataFrame, bounds: pd.DataFrame) -> pd.DataFrame:
    """Build the tidy per-scenario output table.

    Args:
        scenarios: Scenario frame from ``build_scenarios``.
        bounds: Pooled bounds (kept for a stable call signature).

    Returns:
        Table with Mt conversions, offsets, confidence flags and caveats.
    """
    columns = [
        "row_type",
        "commodity",
        "source",
        "scenario",
        "variant",
        "year",
        "annual_t",
        "annual_Mt",
        "cumulative_t",
        "cumulative_Mt",
        "ore_grade_from_annual_pct",
        "ore_grade_from_cumulative_pct",
        "ore_grade_pct",
        "offset_applied_t",
        "offset_applied_Mt",
        "r2_annual",
        "r2_cumulative",
        "low_confidence",
        "caveat",
    ]

    frames = []

    if not scenarios.empty:
        rows = scenarios.copy()
        rows["row_type"] = "scenario"
        rows["annual_Mt"] = rows["annual_t"] / TONNES_TO_MEGATONNES
        rows["cumulative_Mt"] = rows["cumulative_t"] / TONNES_TO_MEGATONNES
        rows["offset_applied_t"] = rows.get("offset_t", 0.0)
        rows["offset_applied_Mt"] = rows["offset_applied_t"] / TONNES_TO_MEGATONNES
        rows["ore_grade_pct"] = np.nan
        rows["low_confidence"] = rows.apply(_is_low_confidence, axis=1)
        rows["caveat"] = [
            _caveat(c, s) for c, s in zip(rows["commodity"], rows["source"])
        ]
        frames.append(rows.reindex(columns=columns))

    if not frames:
        return pd.DataFrame(columns=columns)

    table = pd.concat(frames, ignore_index=True)[columns]
    return table.sort_values(
        ["commodity", "row_type", "source", "scenario", "variant", "year"]
    ).reset_index(drop=True)


def save_scenario_table(table: pd.DataFrame) -> tuple[Path, Path]:
    """Write the scenario table to reports/tables/ as CSV and XLSX.

    Args:
        table: Table from ``build_scenario_table``.

    Returns:
        Paths of the CSV and XLSX files.
    """
    ensure_dirs()
    csv_path = TABLES_DIR / "scenario_production_ore_grade.csv"
    xlsx_path = TABLES_DIR / "scenario_production_ore_grade.xlsx"
    table.to_csv(csv_path, index=False)
    table.to_excel(xlsx_path, index=False)
    return csv_path, xlsx_path


def save_scenario_average_table(bounds: pd.DataFrame) -> tuple[Path, Path]:
    """Write the pooled min/mid/max ore-grade bounds to reports/tables/ as CSV and XLSX.

    The table contains one row per commodity/year with columns for the minimum,
    central (mid) and maximum values of both annual production and ore grade,
    as derived by pooling all scenario trajectories and regression bases.

    Args:
        bounds: Pooled bounds from ``build_scenarios``.

    Returns:
        Paths of the CSV and XLSX files.
    """
    ensure_dirs()
    csv_path = TABLES_DIR / "scenario_production_ore_grade_average.csv"
    xlsx_path = TABLES_DIR / "scenario_production_ore_grade_average.xlsx"
    bounds.to_csv(csv_path, index=False)
    bounds.to_excel(xlsx_path, index=False)
    return csv_path, xlsx_path


def build_scenarios(
    usgs_df: pd.DataFrame | None,
    cumulative_table: pd.DataFrame,
    fits: FitsByCommodity | None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run the whole scenario chain; returns ``(scenarios, bounds)``.

    ``bounds`` additionally carries time-regression fallback rows (with an
    arbitrary band growing linearly from +/-20% to +/-80%) for commodities
    no scenario source covers.

    Args:
        usgs_df: USGS production table.
        cumulative_table: Years x commodity historical cumulative production.
        fits: Fits from ``regression.fit_all``.

    Returns:
        Per-scenario projections and the pooled bounds.
    """
    raw = load_all_scenarios()
    offset = apply_usgs_offset(raw, usgs_df)
    dense = interpolate_annual(offset)
    with_cumulative = build_scenario_cumulative(dense, cumulative_table)
    projected = project_ore_grades(with_cumulative, fits)
    bounds = aggregate_bounds(projected, fits)
    return projected, add_time_regression_fallback_bounds(bounds, fits)
