"""Production-weighted ore-grade aggregation.

Reads the cleaned tidy tables produced by ``src/cleaning.py`` and builds the
yearly weighted-average summary, saved to ``reports/tables`` as CSV and XLSX.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .utils import (
    COL_GRADE,
    COL_PRODUCTION_T,
    COL_YEAR,
    TABLES_DIR,
    YEAR_MAX,
    YEAR_MIN,
    ensure_dirs,
)

COL_WAVG = "weighted_avg_ore_grade_pct"
COL_COUNT = "n_datapoints"
COL_USED_PROD = "ore_processed_used_in_avg"
COL_TOTAL_PROD = "ore_processed_total"
COL_COVERAGE = "pct_production_covered"


def _weighted_stats(cdf: pd.DataFrame) -> pd.DataFrame:
    """Compute per-year weighted-average grade and production coverage.

    Args:
        cdf: Tidy table of a single commodity.

    Returns:
        Table indexed by year with the ``COL_*`` statistics columns.
    """
    production = cdf[COL_PRODUCTION_T].where(cdf[COL_PRODUCTION_T] > 0)
    used = production.where(cdf[COL_GRADE].notna())
    work = pd.DataFrame(
        {
            COL_YEAR: cdf[COL_YEAR],
            "total": production,
            "used": used,
            "weighted": cdf[COL_GRADE] * used,
            "count": used.notna(),
        }
    )
    sums = work.groupby(COL_YEAR).sum()
    used_prod = sums["used"]
    stats = pd.DataFrame(
        {
            COL_WAVG: (sums["weighted"] / used_prod).where(used_prod > 0),
            COL_COUNT: sums["count"],
            COL_USED_PROD: used_prod,
            COL_TOTAL_PROD: sums["total"],
            COL_COVERAGE: (used_prod / sums["total"] * 100.0).where(sums["total"] > 0),
        }
    )
    return stats


def weighted_average_table(combined: pd.DataFrame) -> pd.DataFrame:
    """Build a years x (commodity, statistic) summary table.

    Args:
        combined: Concatenation of all cleaned tidy tables, carrying a
            ``commodity`` column.

    Returns:
        Table indexed by year with a (commodity, statistic) column MultiIndex.
    """
    years = pd.RangeIndex(YEAR_MIN, YEAR_MAX + 1, name=COL_YEAR)
    frames: list[pd.DataFrame] = []

    for commodity, cdf in combined.groupby("commodity"):
        stats = _weighted_stats(cdf).reindex(years)
        stats[COL_COUNT] = stats[COL_COUNT].fillna(0).astype(int)
        stats.columns = pd.MultiIndex.from_product([[commodity], stats.columns])
        frames.append(stats)

    # Sort commodities alphabetically for a stable layout.
    return pd.concat(frames, axis=1).sort_index(axis=1, level=0)


def weighted_average_wide(table: pd.DataFrame) -> pd.DataFrame:
    """Extract a years x commodity matrix of weighted-average grades.

    Args:
        table: Summary table from ``weighted_average_table``.

    Returns:
        Weighted-average grades per year and commodity.
    """
    return table.xs(COL_WAVG, axis=1, level=1)


def counts_wide(table: pd.DataFrame) -> pd.DataFrame:
    """Extract a years x commodity matrix of datapoint counts.

    Args:
        table: Summary table from ``weighted_average_table``.

    Returns:
        Datapoint counts per year and commodity.
    """
    return table.xs(COL_COUNT, axis=1, level=1)


def used_prod_wide(table: pd.DataFrame) -> pd.DataFrame:
    """Extract a years x commodity matrix of production used in the average.

    Args:
        table: Summary table from ``weighted_average_table``.

    Returns:
        Production used in the weighted average per year and commodity.
    """
    return table.xs(COL_USED_PROD, axis=1, level=1)


def save_summary_table(table: pd.DataFrame) -> tuple[Path, Path]:
    """Save the summary table as both CSV and Excel.

    Args:
        table: Summary table from ``weighted_average_table``.

    Returns:
        Paths of the CSV and XLSX files.
    """
    ensure_dirs()
    csv_path = TABLES_DIR / "weighted_ore_grade_summary.csv"
    xlsx_path = TABLES_DIR / "weighted_ore_grade_summary.xlsx"
    table.to_csv(csv_path)
    table.to_excel(xlsx_path)
    return csv_path, xlsx_path
