"""End-to-end ore-grade pipeline: clean, aggregate, regress, project and plot.

Reads the raw SPGlobal, USGS and scenario exports from ``data/raw`` and writes
cleaned tables to ``data/processed`` and tables, regressions and figures to
``reports/``. Run with:  python scripts/run_pipeline.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

# Make the project root importable when run as a plain script. src.utils defines
# the same root, but cannot be imported before this path is set.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analysis import (  # noqa: E402
    counts_wide,
    save_summary_table,
    used_prod_wide,
    weighted_average_table,
    weighted_average_wide,
)
from src.cleaning import clean_file  # noqa: E402
from src.plotting import (  # noqa: E402
    plot_commodity_combined,
    plot_weighted_average_lines_broken,
)
from src.plotting_scenarios import (  # noqa: E402
    plot_commodity_scenarios,
    plot_ore_grade_scenario_summary,
)
from src.prices import load_spglobal_prices, price_for  # noqa: E402
from src.regression import (  # noqa: E402
    build_cumulative_table,
    fit_all,
    save_cumulative_table,
    save_regression,
)
from src.scenarios import (  # noqa: E402
    build_scenario_table,
    build_scenarios,
    save_scenario_average_table,
    save_scenario_table,
)
from src.usgs import load_usgs_production, usgs_production_for  # noqa: E402
from src.utils import (  # noqa: E402
    FIGURES_HISTORICAL_COMPACT_DIR,
    FIGURES_HISTORICAL_EXTENDED_DIR,
    RAW_DIR,
    SPGLOBAL_DIR,
    ensure_dirs,
)


def _clean_all() -> dict[str, pd.DataFrame]:
    """Clean every raw SPGlobal export.

    Returns:
        Tidy table per commodity.

    Raises:
        SystemExit: If no raw ``.xls`` files are found.
    """
    pattern = "SPGlobal_Export_ore_grade_*.xls"
    sp_dir = SPGLOBAL_DIR if any(SPGLOBAL_DIR.glob(pattern)) else RAW_DIR
    raw_files = sorted(sp_dir.glob(pattern))
    if not raw_files:
        raise SystemExit(f"No raw .xls files found in {sp_dir}")

    print(f"Found {len(raw_files)} raw files.")

    tidy_by_commodity: dict[str, pd.DataFrame] = {}
    for path in raw_files:
        commodity, tidy = clean_file(path)
        tidy_by_commodity[commodity] = tidy
        print(f"  cleaned {commodity:<12} -> {len(tidy):>5} rows")
    return tidy_by_commodity


def main() -> None:
    """Run the full pipeline.

    Raises:
        SystemExit: If no raw ``.xls`` files are found.
    """
    ensure_dirs()
    tidy_by_commodity = _clean_all()
    combined = pd.concat(tidy_by_commodity.values(), ignore_index=True)

    # --- Summary table ------------------------------------------------------
    table = weighted_average_table(combined)
    csv_path, xlsx_path = save_summary_table(table)
    print(f"Saved summary table:\n  {csv_path}\n  {xlsx_path}")

    wavg_wide = weighted_average_wide(table)
    ndata_wide = counts_wide(table)
    uprod_wide = used_prod_wide(table)
    usgs_df = load_usgs_production()
    prices_df = load_spglobal_prices()

    # --- Cumulative production table + power-law regressions ---------------
    commodities = list(tidy_by_commodity)
    cumulative_table = build_cumulative_table(commodities, usgs_df)
    cum_csv, cum_xlsx = save_cumulative_table(cumulative_table)
    print(f"Saved cumulative production table:\n  {cum_csv}\n  {cum_xlsx}")

    fits = fit_all(wavg_wide, cumulative_table, usgs_df, prices_df)
    reg_txt, reg_csv = save_regression(fits)
    print(f"Saved regressions:\n  {reg_txt}\n  {reg_csv}")

    # --- Per-commodity combined figures ------------------------------------
    empty = pd.Series(dtype=float)
    for commodity, tidy in tidy_by_commodity.items():
        for extended, out_dir in (
            (False, FIGURES_HISTORICAL_COMPACT_DIR),
            (True, FIGURES_HISTORICAL_EXTENDED_DIR),
        ):
            out = plot_commodity_combined(
                commodity,
                tidy,
                wavg_wide.get(commodity, empty),
                ndata_wide.get(commodity, empty),
                usgs_production_for(commodity, usgs_df),
                uprod_wide.get(commodity, empty),
                cumulative_table.get(commodity),
                fits=fits.get(commodity),
                prices=price_for(commodity, prices_df),
                extended=extended,
                out_dir=out_dir,
            )
            print(
                f"  {'extended' if extended else 'compact':<8} {commodity:<12} -> {out.name}"
            )

    # --- All-commodities weighted-average line (broken y-axis) -------------
    out = plot_weighted_average_lines_broken(wavg_wide)
    print(f"Saved combined weighted-average figure: {out.name}")

    # --- Future demand/extraction scenarios and implied ore grades ---------
    scenarios, bounds = build_scenarios(usgs_df, cumulative_table, fits)
    if scenarios.empty:
        print("No scenario data found; skipping scenario outputs.")
    else:
        sc_csv, sc_xlsx = save_scenario_table(build_scenario_table(scenarios, bounds))
        print(f"Saved scenario table:\n  {sc_csv}\n  {sc_xlsx}")
        avg_csv, avg_xlsx = save_scenario_average_table(bounds)
        print(f"Saved scenario average table:\n  {avg_csv}\n  {avg_xlsx}")

    for commodity in tidy_by_commodity:
        out = plot_commodity_scenarios(
            commodity,
            usgs_production_for(commodity, usgs_df),
            wavg_wide.get(commodity, empty),
            scenarios,
            bounds,
            fits=fits,
        )
        print(f"  scenarios {commodity:<12} -> {out.name}")

    # --- Single-column ES&T summary of historic and future ore grades ------
    out = plot_ore_grade_scenario_summary(wavg_wide, bounds)
    print(f"Saved ore-grade scenario summary figure: {out.name}")

    print("Pipeline complete.")


if __name__ == "__main__":
    main()
