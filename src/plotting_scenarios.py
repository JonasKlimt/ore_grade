"""Per-commodity scenario figures: historical record plus future demand /
extraction scenarios and the ore grades they imply.

Each figure is a 2x2 grid sharing the x-axis within a column:

    row 1   every individual scenario         | ore grade per scenario
    row 2   pooled min / mid / max envelope   | pooled ore-grade envelope

The left column is production or demand in Mt, the right column is ore grade in
percent. Only the top row carries a title, so the titles read as column headers.
Takes the scenario tables and regression fits from ``src/scenarios.py`` and saves
PNG files to ``reports/figures/scenarios``.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import (
    AutoMinorLocator,
    FixedLocator,
    MultipleLocator,
    ScalarFormatter,
)

from .figstyle import palette as fpal
from .plotting import _PUB_HEIGHT_MM, _PUB_WIDTH_MM, _STYLE_PATH
from .regression import FitsByCommodity
from .scenarios import time_regression_series
from .utils import (
    FIGURES_SCENARIOS_DIR,
    INSUFFICIENT_DATA_COMMODITIES,
    PLOT_YEAR_MIN,
    SCENARIO_SOURCE_LABELS,
    SCENARIO_YEAR_MAX,
    TIME_REGRESSION_START_YEAR,
    TONNES_TO_MEGATONNES,
    YEAR_MAX,
    ensure_dirs,
)

_XLIM = (PLOT_YEAR_MIN, SCENARIO_YEAR_MAX)

# One colour per scenario source (CVD-safe, on-brand), so a source reads as a
# single series in the legend even where it contributes dozens of individual
# trajectories.
_SOURCE_ORDER = ["IEA", "Naegler", "Menacho"]
_SOURCE_COLORS = dict(zip(_SOURCE_ORDER, fpal.get_categorical(3)))

_HISTORICAL_COLOR = "black"
_ENVELOPE_COLOR = fpal.LEIDEN_MAIN["medicine_blue"]
_TIME_REG_COLOR = "black"

_COLUMN_TITLES = (
    "Historic and future scenario production/demand",
    "Historic and future scenario ore grade",
)

_SCENARIO_LINE = dict(linewidth=0.9, alpha=0.55)

# ---- single-column summary figure (ES&T) ------------------------------------
_SUMMARY_COMMODITIES = ("copper", "nickel", "lead", "zinc", "gold")
_SUMMARY_JOURNAL = "environmental_science_technology"
_SUMMARY_GRID = (2, 3)  # rows, columns
_SUMMARY_HEIGHT_MM = 70.0  # well below the 233 mm ES&T limit (caption included)
_SUMMARY_BASENAME = "ore_grade_scenarios_summary"
# History and the low / mid / high lines share one width so no scenario is
# visually preferred; emphasis comes from colour and the band, not weight.
_SUMMARY_LINE_WIDTH = 1.2
_SUMMARY_BAND_ALPHA = 0.20
_SUMMARY_HISTORY_COLOR = fpal.LEIDEN_MAIN["warm_grey"]
# Same muted teal as the production contributions in the historical figures.
_SUMMARY_SCENARIO_COLOR = fpal.desaturate(fpal.LEIDEN_MAIN["gga_teal"])
_SUMMARY_XTICK_STEP = 30
_SUMMARY_XTICK_MINOR_STEP = 10
_SUMMARY_YTICK_MINOR_SUBDIVISIONS = 2  # one minor line between y majors
# ES&T minimum line width (journal-specs.yaml); the style sheet's 0.3 pt grid is
# thinner, so grid lines are widened and lightened to stay subtle.
_SUMMARY_MIN_LINE_PT = 0.5
_SUMMARY_MAJOR_GRID_COLOR = "#c4c4c4"
_SUMMARY_MINOR_GRID = dict(color="#e8e8e8", linewidth=_SUMMARY_MIN_LINE_PT)
# Manual grid (fractions of the canvas): constrained layout would reserve the
# year-label height of the bottom-row panels between the rows.
_SUMMARY_MARGINS = dict(left=0.19, right=0.955, top=0.93, bottom=0.15)
_SUMMARY_SPACING = dict(hspace=0.70, wspace=0.60)
# Legend text in the narrow sixth slot (style default for annotations is 7 pt).
_SUMMARY_LEGEND_FONTSIZE = 7


def _clip_years(series: pd.Series | None, hi: int) -> pd.Series | None:
    """Restrict a year-indexed series to the plotted range.

    Args:
        series: Year-indexed series, or ``None``.
        hi: Last year kept.

    Returns:
        The clipped series, or ``None`` if nothing is left.
    """
    if series is None or len(series) == 0:
        return None
    series = series.dropna()
    if series.empty:
        return None
    return series[(series.index >= PLOT_YEAR_MIN) & (series.index <= hi)]


def _plot_history(ax: Axes, series: pd.Series | None, scale: float, label: str) -> bool:
    """Draw the historical series; return True if anything was drawn."""
    data = _clip_years(series, YEAR_MAX)
    if data is None or data.empty:
        return False
    ax.plot(
        data.index,
        data.to_numpy() / scale,
        color=_HISTORICAL_COLOR,
        linewidth=1.8,
        label=label,
        zorder=4,
    )
    return True


def _plot_envelope(
    ax: Axes,
    bounds: pd.DataFrame,
    lo_col: str,
    mid_col: str,
    hi_col: str,
    scale: float,
    label: str,
) -> bool:
    """Draw a min / mid / max envelope; return True if anything was drawn."""
    if bounds.empty:
        return False
    data = bounds.dropna(subset=[lo_col, hi_col]).sort_values("year")
    if data.empty:
        return False

    years = data["year"].to_numpy()
    lo = data[lo_col].to_numpy() / scale
    hi = data[hi_col].to_numpy() / scale
    mid = data[mid_col].to_numpy() / scale

    ax.fill_between(
        years, lo, hi, color=_ENVELOPE_COLOR, alpha=0.20, linewidth=0, zorder=1
    )
    ax.plot(years, lo, color=_ENVELOPE_COLOR, linewidth=1.2, alpha=0.9, zorder=2)
    ax.plot(years, hi, color=_ENVELOPE_COLOR, linewidth=1.2, alpha=0.9, zorder=2)
    ax.plot(years, mid, color=_ENVELOPE_COLOR, linewidth=2.0, label=label, zorder=3)
    return True


def plot_commodity_scenarios(
    commodity: str,
    usgs: pd.Series | None,
    wavg: pd.Series | None,
    scenarios: pd.DataFrame,
    bounds: pd.DataFrame,
    fits: FitsByCommodity | None = None,
    out_dir: Path | None = None,
) -> Path:
    """Render the 2x2 scenario figure for one commodity.

    Args:
        commodity: Commodity key.
        usgs: USGS annual production in tonnes.
        wavg: Historical weighted-average grades.
        scenarios: Scenario frame from ``build_scenarios``.
        bounds: Pooled bounds from ``build_scenarios``.
        fits: Regression fits from ``fit_all``.
        out_dir: Output folder; defaults to the scenarios figures folder.

    Returns:
        Path of the saved PNG.
    """
    ensure_dirs()
    out_dir = out_dir or FIGURES_SCENARIOS_DIR

    scenarios = (
        scenarios[scenarios["commodity"] == commodity]
        if not scenarios.empty
        else scenarios
    )
    bounds = bounds[bounds["commodity"] == commodity] if not bounds.empty else bounds

    with plt.style.context(str(_STYLE_PATH)):
        fig, axes = plt.subplots(
            2,
            2,
            sharex="col",
            figsize=(fpal.mm_to_inch(_PUB_WIDTH_MM), fpal.mm_to_inch(_PUB_HEIGHT_MM)),
        )
        (ax_prod, ax_grade), (ax_prod_env, ax_grade_env) = axes

        sources_present: list[str] = []
        if not scenarios.empty:
            sources_present = [
                s for s in _SOURCE_ORDER if s in set(scenarios["source"].unique())
            ]

        # ---- row 1, left: every scenario trajectory ------------------------
        has_usgs = _plot_history(
            ax_prod, usgs, TONNES_TO_MEGATONNES, "USGS (historical)"
        )
        has_wavg = _plot_history(ax_grade, wavg, 1.0, "historical weighted average")
        if not scenarios.empty:
            for _, group in scenarios.groupby(
                ["source", "scenario", "variant"], dropna=False
            ):
                group = group.sort_values("year")
                color = _SOURCE_COLORS[group["source"].iloc[0]]
                ax_prod.plot(
                    group["year"],
                    group["annual_t"] / TONNES_TO_MEGATONNES,
                    color=color,
                    **_SCENARIO_LINE,
                )
                ax_grade.plot(
                    group["year"],
                    group["ore_grade_from_annual_pct"],
                    color=color,
                    linestyle=":",
                    **_SCENARIO_LINE,
                )
                ax_grade.plot(
                    group["year"],
                    group["ore_grade_from_cumulative_pct"],
                    color=color,
                    linestyle="-",
                    **_SCENARIO_LINE,
                )

        handles = []
        if has_usgs:
            handles.append(
                Line2D(
                    [],
                    [],
                    color=_HISTORICAL_COLOR,
                    linewidth=1.8,
                    label="USGS (historical)",
                )
            )
        handles += [
            Line2D(
                [],
                [],
                color=_SOURCE_COLORS[s],
                linewidth=1.6,
                label=SCENARIO_SOURCE_LABELS[s],
            )
            for s in sources_present
        ]
        if handles:
            ax_prod.legend(handles=handles, loc="upper left")

        # ---- row 1, right: ore grade per scenario ---------------------------
        time_series = time_regression_series(
            commodity, fits, range(TIME_REGRESSION_START_YEAR, SCENARIO_YEAR_MAX + 1)
        )
        has_time = time_series is not None and np.isfinite(time_series.to_numpy()).any()
        if has_time:
            ax_grade.plot(
                time_series.index,
                time_series.to_numpy(),
                color=_TIME_REG_COLOR,
                linestyle="--",
                linewidth=1.4,
                zorder=4,
            )

        grade_handles = []
        if has_wavg:
            grade_handles.append(
                Line2D(
                    [],
                    [],
                    color=_HISTORICAL_COLOR,
                    linewidth=1.8,
                    label="historical weighted average",
                )
            )
        grade_handles += [
            Line2D(
                [],
                [],
                color=_SOURCE_COLORS[s],
                linewidth=1.6,
                label=SCENARIO_SOURCE_LABELS[s],
            )
            for s in sources_present
        ]
        if sources_present:
            grade_handles += [
                Line2D(
                    [],
                    [],
                    color="grey",
                    linestyle="-",
                    linewidth=1.4,
                    label="from cumulative production regression",
                ),
                Line2D(
                    [],
                    [],
                    color="grey",
                    linestyle=":",
                    linewidth=1.4,
                    label="from annual production regression",
                ),
            ]
        if has_time:
            grade_handles.append(
                Line2D(
                    [],
                    [],
                    color=_TIME_REG_COLOR,
                    linestyle="--",
                    linewidth=1.4,
                    label="time regression",
                )
            )
        if grade_handles:
            ax_grade.legend(handles=grade_handles, loc="upper right")

        # ---- row 2: pooled envelopes ----------------------------------------
        drew_prod_hist = _plot_history(
            ax_prod_env, usgs, TONNES_TO_MEGATONNES, "USGS (historical)"
        )
        drew_prod_env = _plot_envelope(
            ax_prod_env,
            bounds,
            "annual_t_min",
            "annual_t_mid",
            "annual_t_max",
            TONNES_TO_MEGATONNES,
            "scenario mid (all sources)",
        )
        if drew_prod_hist or drew_prod_env:
            ax_prod_env.legend(loc="upper left")

        drew_grade_hist = _plot_history(
            ax_grade_env, wavg, 1.0, "historical weighted average"
        )
        # Commodities without scenario coverage (gold) get a time-regression
        # fallback envelope instead of a pooled-scenario one.
        is_fallback_envelope = scenarios.empty and not bounds.empty
        envelope_label = (
            "time regression" if is_fallback_envelope else "scenario mid (all sources)"
        )
        drew_grade_env = _plot_envelope(
            ax_grade_env,
            bounds,
            "ore_grade_pct_min",
            "ore_grade_pct_mid",
            "ore_grade_pct_max",
            1.0,
            envelope_label,
        )
        if drew_grade_hist or drew_grade_env:
            ax_grade_env.legend(loc="upper right")
        if is_fallback_envelope and drew_grade_env:
            ax_grade_env.text(
                0.02,
                0.03,
                "Note: band around the time regression grows linearly\n"
                "from \u00b120% (2025) to \u00b180% (2050); arbitrary,\n"
                "not data-driven",
                transform=ax_grade_env.transAxes,
                ha="left",
                va="bottom",
                fontsize=6,
                fontstyle="italic",
                color="dimgrey",
            )

        # ---- shared cosmetics ------------------------------------------------
        for ax in axes.ravel():
            ax.set_xlim(*_XLIM)
            ax.xaxis.set_major_locator(MultipleLocator(10))
            ax.xaxis.set_minor_locator(MultipleLocator(2))
        for ax in (ax_prod, ax_prod_env):
            ax.set_ylabel("Mine production/demand (Mt)")
        for ax in (ax_grade, ax_grade_env):
            ax.set_ylabel("Ore grade (%)")
        for ax in (ax_prod_env, ax_grade_env):
            ax.set_xlabel("Year")
        for ax in (ax_prod, ax_grade):
            ax.set_title("")
            plt.setp(ax.get_xticklabels(), visible=False)

        ax_prod.set_title(_COLUMN_TITLES[0])
        ax_grade.set_title(_COLUMN_TITLES[1])

        fig.suptitle(commodity.capitalize(), fontweight="bold")
        if commodity in INSUFFICIENT_DATA_COMMODITIES:
            # Top-left corner: the suptitle is centred and the column titles sit
            # lower, so this stays clear of both.
            fig.text(
                0.01,
                0.99,
                "insufficient data",
                ha="left",
                va="top",
                color="crimson",
                fontsize=8,
                fontweight="bold",
                bbox=dict(
                    boxstyle="round,pad=0.35",
                    facecolor="#fdeaea",
                    edgecolor="crimson",
                    linewidth=0.6,
                ),
            )

        out_path = out_dir / f"{commodity}_scenarios.png"
        fig.savefig(out_path)
        plt.close(fig)
    return out_path


def _draw_summary_panel(
    ax: Axes, history: pd.Series | None, bounds: pd.DataFrame
) -> None:
    """Draw one commodity: history, low-to-high band and the low/mid/high lines.

    Args:
        ax: Target axes.
        history: Year-indexed historical weighted-average grade (%), or ``None``.
        bounds: Pooled bounds of this commodity (``ore_grade_pct_*`` columns).
    """
    data = _clip_years(history, YEAR_MAX)
    if data is not None and not data.empty:
        ax.plot(
            data.index,
            data.to_numpy(),
            color=_SUMMARY_HISTORY_COLOR,
            linewidth=_SUMMARY_LINE_WIDTH,
            zorder=2,
        )

    scenario = bounds.dropna(
        subset=["ore_grade_pct_min", "ore_grade_pct_max"]
    ).sort_values("year")
    if scenario.empty:
        return

    years = scenario["year"].to_numpy()
    low = scenario["ore_grade_pct_min"].to_numpy()
    high = scenario["ore_grade_pct_max"].to_numpy()
    mid = scenario["ore_grade_pct_mid"].to_numpy()

    ax.fill_between(
        years,
        low,
        high,
        color=_SUMMARY_SCENARIO_COLOR,
        alpha=_SUMMARY_BAND_ALPHA,
        linewidth=0,
        zorder=1,
    )
    # Identical style for all three so none reads as the preferred case.
    for values in (low, mid, high):
        ax.plot(
            years,
            values,
            color=_SUMMARY_SCENARIO_COLOR,
            linewidth=_SUMMARY_LINE_WIDTH,
            zorder=3,
        )


def _add_summary_legend(ax: Axes) -> None:
    """Turn an empty axes into the legend panel of the summary figure.

    Args:
        ax: Axes to draw the legend into; its frame and grid are hidden.
    """
    ax.axis("off")
    history = Line2D(
        [],
        [],
        color=_SUMMARY_HISTORY_COLOR,
        linewidth=_SUMMARY_LINE_WIDTH,
    )
    # Band patch under a line: a single legend key for the three scenario lines.
    scenario = (
        Patch(
            facecolor=_SUMMARY_SCENARIO_COLOR, alpha=_SUMMARY_BAND_ALPHA, linewidth=0
        ),
        Line2D(
            [],
            [],
            color=_SUMMARY_SCENARIO_COLOR,
            linewidth=_SUMMARY_LINE_WIDTH,
        ),
    )
    ax.legend(
        handles=[history, scenario],
        labels=["Historical\nweighted average", "Future scenarios:\nhigh, mid, low"],
        loc="center",
        bbox_to_anchor=(0.35, 0.5),  # nudge left so the text stays inside the canvas
        frameon=False,
        fontsize=_SUMMARY_LEGEND_FONTSIZE,
        handlelength=1.6,
        handletextpad=0.5,
    )


def _move_offsets_to_titles(fig: Figure, axes: Iterable[Axes]) -> None:
    """Replace each y-axis offset text by a suffix of the panel title.

    The offset sits between title and axes and pushes the title up; folding it
    into the title keeps all titles on one line.

    Args:
        fig: Figure whose layout is final (it is drawn once to fix tick labels).
        axes: Axes to process.
    """
    fig.canvas.draw()
    for ax in axes:
        offset = ax.yaxis.get_offset_text()
        if offset.get_text():
            ax.set_title(f"{ax.get_title()} ({offset.get_text()})")
            offset.set_visible(False)


def plot_ore_grade_scenario_summary(
    wavg_wide: pd.DataFrame,
    bounds: pd.DataFrame,
    commodities: tuple[str, ...] = _SUMMARY_COMMODITIES,
    out_dir: Path | None = None,
) -> Path:
    """Render the single-column ES&T figure of historic and future ore grades.

    One panel per commodity (3 columns x 2 rows, row-major) shows the historical
    weighted-average grade and the pooled low / mid / high scenario grades. The
    first free grid slot holds the legend.

    Args:
        wavg_wide: Years x commodity historical weighted-average grades (%).
        bounds: Pooled bounds from ``build_scenarios``.
        commodities: Commodity keys in panel order; at most five.
        out_dir: Output folder; defaults to the scenarios figures folder.

    Returns:
        Path of the saved PNG.

    Raises:
        ValueError: If more than five commodities are requested.
    """
    n_rows, n_cols = _SUMMARY_GRID
    if len(commodities) > n_rows * n_cols - 1:
        raise ValueError("The 2 x 3 grid holds at most five commodities and a legend.")
    ensure_dirs()
    out_dir = out_dir or FIGURES_SCENARIOS_DIR
    width_mm = fpal.FIGWIDTH_MM[_SUMMARY_JOURNAL]["single"]

    grid_rc = {
        "grid.linewidth": _SUMMARY_MIN_LINE_PT,
        "grid.color": _SUMMARY_MAJOR_GRID_COLOR,
    }
    with plt.style.context(str(_STYLE_PATH)), plt.rc_context(grid_rc):
        fig, axes = plt.subplots(
            n_rows,
            n_cols,
            sharex=True,
            figsize=(fpal.mm_to_inch(width_mm), fpal.mm_to_inch(_SUMMARY_HEIGHT_MM)),
            layout="none",
        )
        fig.subplots_adjust(**_SUMMARY_MARGINS, **_SUMMARY_SPACING)
        flat_axes = axes.ravel()

        for i, commodity in enumerate(commodities):
            ax = flat_axes[i]
            _draw_summary_panel(
                ax,
                wavg_wide.get(commodity),
                bounds[bounds["commodity"] == commodity],
            )
            ax.set_title(commodity.capitalize())

        _add_summary_legend(flat_axes[len(commodities)])

        ax_ref = flat_axes[0]
        ax_ref.set_xlim(PLOT_YEAR_MIN, SCENARIO_YEAR_MAX)
        # Fixed ticks anchored at the first year (1990, 2020, 2050); a plain
        # MultipleLocator(30) would land on 2010 and 2040.
        ax_ref.xaxis.set_major_locator(
            FixedLocator(
                np.arange(PLOT_YEAR_MIN, SCENARIO_YEAR_MAX + 1, _SUMMARY_XTICK_STEP)
            )
        )
        ax_ref.xaxis.set_minor_locator(MultipleLocator(_SUMMARY_XTICK_MINOR_STEP))

        # Every panel shows its years; only panels with no data panel below
        # them (row-major order) carry the "Year" label.
        for i in range(len(commodities)):
            flat_axes[i].tick_params(labelbottom=True)
            if i + n_cols >= len(commodities):
                flat_axes[i].set_xlabel("Year")

        # Light minor grid without minor tick marks keeps the axes uncluttered.
        for ax in flat_axes[: len(commodities)]:
            ax.yaxis.set_minor_locator(
                AutoMinorLocator(_SUMMARY_YTICK_MINOR_SUBDIVISIONS)
            )
            ax.tick_params(which="minor", length=0)
            # Tiny grades (gold) get a power-of-ten offset to keep labels short.
            formatter = ScalarFormatter(useMathText=True)
            formatter.set_powerlimits((-2, 2))
            ax.yaxis.set_major_formatter(formatter)
            ax.grid(which="minor", **_SUMMARY_MINOR_GRID)

        fig.supylabel("Ore grade (%)")
        _move_offsets_to_titles(fig, flat_axes[: len(commodities)])

        out_path = out_dir / f"{_SUMMARY_BASENAME}.png"
        fig.savefig(out_path)
        plt.close(fig)
    return out_path
