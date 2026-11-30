"""Figures for the ore-grade pipeline: one combined figure per commodity and an
all-commodities weighted-average line chart with a broken y-axis.

Takes the cleaned tables, weighted averages and regression fits from the other
modules and saves PNG files to ``reports/figures``.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend for batch rendering

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.gridspec import GridSpecFromSubplotSpec
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter, MultipleLocator

from .figstyle import palette as fpal
from .regression import REG_ANNUAL, REG_CUMULATIVE, REG_PRICE, REG_TIME, predict
from .utils import (
    COL_GRADE,
    COL_PRODUCTION_T,
    COL_YEAR,
    FIGURES_HISTORICAL_COMPACT_DIR,
    FIGURES_HISTORICAL_EXTENDED_DIR,
    ensure_dirs,
)

# Fixed year range shown on every x-axis.
_XLIM = (1990, 2025)

# --- Publication style (JCLP / Elsevier double column) --------------------
# Applied only to the compact "*_combined.png" figures via plt.style.context,
# so it never leaks into the extended figures or other plots in this module.
_STYLE_PATH = Path(__file__).resolve().parent / "figstyle" / "style.mplstyle"
_PUB_WIDTH_MM = fpal.FIGWIDTH_MM["j_cleaner_production"]["double"]  # 190 mm
_PUB_HEIGHT_MM = 170.0  # comfortably under the ~240 mm JCLP height cap

# The weighted-average ore grade is the primary emphasized element (full
# saturation science orange); the unweighted average is a secondary emphasis
# (full saturation navy) so the two averages both stand out against the
# desaturated supporting series (individual mines, regression fits, etc.).
_EMPHASIS_COLOR = fpal.LEIDEN_MAIN["science_orange"]
_EMPHASIS_COLOR_2 = fpal.LEIDEN_MAIN["navy"]
_MUTED_TEAL = fpal.desaturate(fpal.LEIDEN_MAIN["gga_teal"])
_MUTED_NAVY = fpal.desaturate(fpal.LEIDEN_MAIN["navy"])
_MUTED_PURPLE = fpal.desaturate(fpal.LEIDEN_MAIN["social_purple"])
_MUTED_GREY = fpal.LEIDEN_MAIN["warm_grey"]
_COUNT_COLOR = "#b0b0b0"

# (regression key, colour, linestyle, legend label) for the weighted-average panel.
_REG_STYLES_PUB = [
    (REG_TIME, _MUTED_TEAL, ":", "Ore grade vs. time"),
    (REG_ANNUAL, _MUTED_NAVY, "--", "Ore grade vs. annual production"),
    (REG_CUMULATIVE, _MUTED_PURPLE, "-.", "Ore grade vs. cumulative production"),
    (REG_PRICE, _MUTED_GREY, (0, (3, 1, 1, 1, 1, 1)), "Ore grade vs. price"),
]

# Second-row grouping columns (extended figure) and their subplot titles.
_EXTENDED_GROUPS = [
    ("COUNTRY_NAME", "Production by country"),
    ("ORE_MINERALS", "Production by ore mineral"),
    ("MINING_METHOD1", "Production by mining method"),
    ("PROCESSING_METHOD1", "Production by processing method"),
]

# Maximum number of named categories in the grouped panels (top N by 2025
# production); the rest are aggregated into "Others".
# Four named bands is the most the Leiden palette separates for colour-blind
# readers (see ``fpal.get_categorical``); the long tail goes into "Others".
_TOP_N_GROUPS = 4
_OTHERS_COLOR = "#b8b8b8"
_LEGEND_BELOW_ANCHOR = (0.5, -0.34)  # clears tick labels and the "Year" label
_LEGEND_LABEL_MAX = 34  # characters before a legend label is cut with "…"

# --- Extended figure (ES&T double column) ---------------------------------
_EXT_WIDTH_MM = fpal.FIGWIDTH_MM["environmental_science_technology"]["double"]
# ES&T's 233 mm height cap includes the caption; leave ~25 mm for it.
_EXT_HEIGHT_MM = 205.0

# Value-tier boundaries (% ore grade) for the broken-axis panels on the
# combined weighted-average chart. They split commodities into panels:
#   > 15      -> iron, manganese          (top)
#   0.1 .. 15 -> copper, lead, zinc, ...   (upper-middle)
#   0.01 .. 0.1 -> cobalt                  (lower-middle)
#   < 0.01    -> gold, PGMs                (bottom)
_TIER_BOUNDARIES = [0.01, 0.1, 15.0]


def _pivot(df: pd.DataFrame, value_col: str, aggfunc: str = "mean") -> pd.DataFrame:
    """Pivot a tidy table to year (index) x PROP_NAME (columns).

    Args:
        df: Tidy table of one commodity.
        value_col: Column to pivot.
        aggfunc: Aggregation applied to duplicate entries.

    Returns:
        Year x mine table sorted by year.
    """
    label = "PROP_NAME" if "PROP_NAME" in df.columns else "commodity"
    wide = df.pivot_table(
        index=COL_YEAR, columns=label, values=value_col, aggfunc=aggfunc
    )
    return wide.sort_index()


def _shorten_labels(names: list[str]) -> list[str]:
    """Shorten long legend labels, keeping them distinguishable.

    Comma-separated lists (ore mineral assemblages) become "first, second
    (+n)". If two shortened labels still coincide, the full-length labels are
    kept for those entries.

    Args:
        names: Legend labels in plotting order.

    Returns:
        Labels of the same length and order.
    """
    short = []
    for name in names:
        parts = name.split(", ")
        if len(name) <= _LEGEND_LABEL_MAX:
            short.append(name)
        elif len(parts) > 2:
            short.append(f"{parts[0]}, {parts[1]} (+{len(parts) - 2})")
        else:
            short.append(name[: _LEGEND_LABEL_MAX - 1] + "…")
    return [
        full if short.count(s) > 1 else s for s, full in zip(short, names)
    ]


def _stacked_area_grouped(ax: Axes, tidy: pd.DataFrame, group_col: str) -> None:
    """Stacked area of production per year, grouped by ``group_col``.

    The top ``_TOP_N_GROUPS`` contributors (ranked by their 2025 production, or
    the latest available year) are each given their own colour and legend entry;
    all remaining contributors are summed into an "Others" band.

    Args:
        ax: Axes to draw on.
        tidy: Tidy table of one commodity.
        group_col: Column to group production by.
    """
    if group_col not in tidy.columns:
        ax.text(
            0.5,
            0.5,
            "column not available",
            transform=ax.transAxes,
            ha="center",
            va="center",
            fontsize="small",
            color="grey",
        )
        return
    df = tidy.copy()
    df[group_col] = df[group_col].fillna("Unknown").astype(str).str.strip()
    df.loc[df[group_col] == "", group_col] = "Unknown"
    wide = df.pivot_table(
        index=COL_YEAR, columns=group_col, values=COL_PRODUCTION_T, aggfunc="sum"
    ).fillna(0.0)
    wide = wide.reindex(range(_XLIM[0], _XLIM[1] + 1)).fillna(0.0)

    # Rank by production in 2025 (or last year with any data).
    producing_years = wide.index[wide.sum(axis=1) > 0]
    if 2025 in producing_years:
        ref_year = 2025
    elif len(producing_years):
        ref_year = int(producing_years.max())
    else:
        ref_year = None
    if ref_year is not None and wide.shape[1] > _TOP_N_GROUPS:
        top = wide.loc[ref_year].nlargest(_TOP_N_GROUPS).index.tolist()
        others_cols = [c for c in wide.columns if c not in top]
        plot_wide = wide[top].copy()
        plot_wide["Others"] = wide[others_cols].sum(axis=1)
    else:
        plot_wide = wide

    if plot_wide.shape[1] > 0:
        names = list(plot_wide.columns)
        named = [c for c in names if c != "Others"]
        colors_by_name = dict(zip(named, fpal.get_categorical(len(named))))
        colors_by_name["Others"] = _OTHERS_COLOR
        polys = ax.stackplot(
            plot_wide.index,
            *[plot_wide[c].values / 1e6 for c in names],
            colors=[colors_by_name[c] for c in names],
            edgecolor="white",
            linewidth=0.3,
        )
        # Legend entries run top-to-bottom in stacking order (reverse of draw
        # order), below the axes so it never covers the data.
        short = _shorten_labels(names)
        ax.legend(
            polys[::-1],
            short[::-1],
            loc="upper center",
            bbox_to_anchor=_LEGEND_BELOW_ANCHOR,
            ncol=1,
            fontsize=6.5,
            borderpad=0.3,
            labelspacing=0.25,
            handlelength=1.2,
        )
    ax.set_xlim(*_XLIM)
    ax.set_ylim(bottom=0)
    ax.xaxis.set_major_locator(MultipleLocator(5))
    ax.xaxis.set_minor_locator(MultipleLocator(1))


def _regression_inputs(
    reg_key: str,
    wavg: pd.Series,
    usgs: pd.Series | None,
    cumulative: pd.Series | None,
    prices: pd.Series | None,
) -> tuple[np.ndarray, np.ndarray] | None:
    """Return the years and x-values at which a regression is drawn.

    Args:
        reg_key: Regression type (``REG_*`` constant).
        wavg: Weighted-average grades without gaps.
        usgs: USGS annual production.
        cumulative: Cumulative production.
        prices: Annual mean closing price.

    Returns:
        ``(years, x_values)``, or ``None`` if there is nothing to draw.
    """
    if reg_key == REG_TIME:
        years = np.array([y for y in wavg.index if y >= 1996], dtype=float)
        inputs = (years, years)
    else:
        source = {REG_ANNUAL: usgs, REG_CUMULATIVE: cumulative, REG_PRICE: prices}[
            reg_key
        ]
        if source is None:
            return None
        source = source.dropna()
        source = source[
            (source.index >= _XLIM[0]) & (source.index <= _XLIM[1]) & (source > 0)
        ]
        inputs = (source.index.to_numpy(), source.to_numpy())
    return inputs if len(inputs[0]) else None


def _draw_weighted_avg_panel(
    ax_avg: Axes,
    wavg: pd.Series,
    ndata: pd.Series,
    usgs: pd.Series | None,
    cumulative: pd.Series | None,
    fits: dict | None,
    prices: pd.Series | None,
) -> None:
    """Draw the emphasized weighted-average grade, its regressions and counts."""
    ax_count = ax_avg.twinx()
    ndata_r = ndata.reindex(range(_XLIM[0], _XLIM[1] + 1))
    (line_count,) = ax_count.plot(
        ndata_r.index, ndata_r.values, color=_COUNT_COLOR, linewidth=0.9, zorder=1
    )
    ax_count.set_ylabel("Number of datapoints", color="#808080")
    ax_count.tick_params(axis="y", colors="#808080")
    ax_count.set_ylim(bottom=0)
    ax_count.set_xlim(*_XLIM)
    ax_count.grid(False)

    wavg_c = wavg.dropna()
    (line_avg,) = ax_avg.plot(
        wavg_c.index,
        wavg_c.values,
        marker="o",
        markersize=3,
        color=_EMPHASIS_COLOR,
        linewidth=1.6,
        zorder=4,
    )
    ax_avg.set_title("Weighted-average ore grade")
    ax_avg.set_xlabel("Year")
    ax_avg.set_ylabel("Ore grade (%)")
    ax_avg.set_zorder(ax_count.get_zorder() + 1)
    ax_avg.patch.set_visible(False)

    handles = [line_avg]
    labels = ["Weighted-average ore grade"]
    for reg_key, color, linestyle, label in _REG_STYLES_PUB:
        fit = (fits or {}).get(reg_key)
        inputs = (
            None
            if fit is None
            else _regression_inputs(reg_key, wavg_c, usgs, cumulative, prices)
        )
        if inputs is None:
            continue
        years, x_values = inputs
        (line,) = ax_avg.plot(
            years,
            predict(fit, x_values),
            linestyle=linestyle,
            color=color,
            linewidth=1.0,
            zorder=3,
        )
        handles.append(line)
        labels.append(label)

    handles.append(line_count)
    labels.append("Number of datapoints")
    ax_avg.legend(handles, labels, loc="upper right")


def _draw_mine_grades_panel(ax_grade: Axes, grade_wide: pd.DataFrame) -> None:
    """Draw per-mine ore grades and their unweighted average."""
    for prop in grade_wide.columns:
        ax_grade.plot(
            grade_wide[prop].index,
            grade_wide[prop].values,
            marker="o",
            markersize=1.6,
            linewidth=0.6,
            alpha=0.35,
            color=_MUTED_TEAL,
        )
    unweighted_mean = grade_wide.mean(axis=1).dropna()
    (line_uw,) = ax_grade.plot(
        unweighted_mean.index,
        unweighted_mean.values,
        linestyle="--",
        color=_EMPHASIS_COLOR_2,
        linewidth=1.6,
        zorder=5,
    )
    ax_grade.set_title("Ore grade by mine")
    ax_grade.set_xlabel("Year")
    ax_grade.set_ylabel("Ore grade (%)")
    grade_proxy = Line2D(
        [0], [0], marker="o", markersize=3, linewidth=0.6, alpha=0.5, color=_MUTED_TEAL
    )
    ax_grade.legend(
        [grade_proxy, line_uw],
        ["Ore grade by mine (SPGlobal)", "Unweighted average"],
        loc="upper right",
    )


def _clip_to_xlim(series: pd.Series) -> pd.Series:
    """Drop missing values and restrict a year-indexed series to ``_XLIM``."""
    series = series.dropna()
    return series[(series.index >= _XLIM[0]) & (series.index <= _XLIM[1])]


def _draw_production_panel(
    ax_prod: Axes,
    prod_wide: pd.DataFrame,
    used_prod: pd.Series | None,
    usgs: pd.Series | None,
) -> None:
    """Draw per-mine stacked production plus the used and USGS totals."""
    prod_filled = prod_wide.fillna(0.0)
    if prod_filled.shape[1] > 0:
        ncols = prod_filled.shape[1]
        colors_list = (
            fpal.sequential(_MUTED_TEAL, n=ncols, light=0.88, dark=0.45)
            if ncols > 1
            else [_MUTED_TEAL]
        )
        ax_prod.stackplot(
            prod_filled.index,
            *[prod_filled[col].values for col in prod_filled.columns],
            colors=colors_list,
        )
    ax_prod.set_title("Annual mine production")
    ax_prod.set_xlabel("Year")
    ax_prod.set_ylabel("Mine production,\nmetal content (t/yr)")
    handles = [Patch(facecolor=_MUTED_TEAL, alpha=0.8)]
    labels = ["Production by mine (SPGlobal)"]
    if used_prod is not None:
        up = _clip_to_xlim(used_prod)
        up = up[up > 0]
        (line_used,) = ax_prod.plot(
            up.index,
            up.values,
            linestyle="--",
            color=_MUTED_GREY,
            linewidth=1.1,
            zorder=4,
        )
        handles.append(line_used)
        labels.append("Total mine production (used in weighted average)")
    if usgs is not None:
        u = _clip_to_xlim(usgs)
        (line_usgs,) = ax_prod.plot(
            u.index, u.values, linestyle=":", color=_MUTED_GREY, linewidth=1.3, zorder=5
        )
        handles.append(line_usgs)
        labels.append("Total mine production (USGS)")
    ax_prod.legend(handles, labels, loc="upper left")


def _draw_price_panel(ax_price: Axes, prices: pd.Series | None) -> None:
    """Draw the commodity closing price, or a note if there is none."""
    if prices is not None:
        pr = _clip_to_xlim(prices)
        unit_label = prices.name if isinstance(prices.name, str) else "USD"
        if not pr.empty:
            ax_price.plot(
                pr.index,
                pr.values,
                color=_MUTED_NAVY,
                linewidth=1.3,
                label="Closing price (SPGlobal)",
            )
            ax_price.set_ylim(bottom=0)
        ax_price.legend(loc="upper left")
    else:
        unit_label = "USD"
        ax_price.text(
            0.5,
            0.5,
            "No price data\navailable",
            transform=ax_price.transAxes,
            ha="center",
            va="center",
            fontsize=7,
            color="grey",
        )
    ax_price.set_title("Commodity closing price")
    ax_price.set_xlabel("Year")
    ax_price.set_ylabel(f"Closing price ({unit_label})")


def _draw_pub_panels(
    ax_avg: Axes,
    ax_grade: Axes,
    ax_prod: Axes,
    ax_price: Axes,
    grade_wide: pd.DataFrame,
    prod_wide: pd.DataFrame,
    wavg: pd.Series,
    ndata: pd.Series,
    usgs: pd.Series | None,
    used_prod: pd.Series | None,
    cumulative: pd.Series | None,
    fits: dict | None,
    prices: pd.Series | None = None,
) -> None:
    """Draw the four publication-style panels (2x2 grid, JCLP double column).

    The weighted-average ore grade (``ax_avg``) is the emphasized panel: its
    line is drawn in full-saturation Leiden orange while every supporting
    series across all four panels is desaturated. Regression equations are
    omitted here (they clutter a ~90 mm panel) in favour of a compact legend.

    Args:
        ax_avg: Axes for the weighted-average grade.
        ax_grade: Axes for per-mine grades.
        ax_prod: Axes for annual production.
        ax_price: Axes for the closing price.
        grade_wide: Year x mine grades.
        prod_wide: Year x mine production.
        wavg: Weighted-average grades.
        ndata: Datapoint counts.
        usgs: USGS annual production.
        used_prod: Production used in the weighted average.
        cumulative: Cumulative production.
        fits: Regression fits of the commodity, keyed by regression type.
        prices: Annual mean closing price.
    """
    _draw_weighted_avg_panel(ax_avg, wavg, ndata, usgs, cumulative, fits, prices)
    _draw_mine_grades_panel(ax_grade, grade_wide)
    _draw_production_panel(ax_prod, prod_wide, used_prod, usgs)
    _draw_price_panel(ax_price, prices)

    for ax in (ax_avg, ax_grade, ax_prod, ax_price):
        ax.set_xlim(*_XLIM)
        ax.xaxis.set_major_locator(MultipleLocator(5))
        ax.xaxis.set_minor_locator(MultipleLocator(1))


def _move_legend_below(ax: Axes, ncol: int = 1) -> None:
    """Re-draw an axes' legend under the axes so it never covers the data."""
    legend = ax.get_legend()
    handles = list(legend.legend_handles)
    labels = [text.get_text() for text in legend.get_texts()]
    legend.remove()
    ax.legend(
        handles,
        labels,
        loc="upper center",
        bbox_to_anchor=_LEGEND_BELOW_ANCHOR,
        ncol=ncol,
        fontsize=6.5,
        borderpad=0.3,
        labelspacing=0.25,
        handlelength=1.6,
        columnspacing=1.0,
    )


def plot_commodity_combined(
    commodity: str,
    tidy: pd.DataFrame,
    wavg: pd.Series,
    ndata: pd.Series,
    usgs: pd.Series | None = None,
    used_prod: pd.Series | None = None,
    cumulative: pd.Series | None = None,
    fits: dict | None = None,
    prices: pd.Series | None = None,
    extended: bool = False,
    out_dir: Path | None = None,
) -> Path:
    """One figure per commodity.

    ``extended=False`` (compact): publication-ready 2x2 grid sized to the JCLP
    double-column width (190 mm), with the weighted-average ore grade panel
    emphasized in full-saturation colour against desaturated supporting
    series. Saved as PNG.
    ``extended=True``: 4x2 grid at ES&T double-column width: the four compact
    panels plus a second
    row of four grouped stacked-area production panels (by country, ore
    mineral, mining method, processing method).

    Args:
        commodity: Commodity name.
        tidy: Tidy table of the commodity.
        wavg: Weighted-average grades.
        ndata: Datapoint counts.
        usgs: USGS annual production.
        used_prod: Production used in the average.
        cumulative: Cumulative production.
        fits: Regression fits of the commodity.
        prices: Annual mean closing price.
        extended: Draw the extended layout.
        out_dir: Output folder; defaults to the compact figures folder.

    Returns:
        Path of the saved PNG.
    """
    out_dir = out_dir or FIGURES_HISTORICAL_COMPACT_DIR
    ensure_dirs()

    grade_wide = _pivot(tidy, COL_GRADE, aggfunc="mean")
    prod_wide = _pivot(tidy, COL_PRODUCTION_T, aggfunc="sum")

    with plt.style.context(str(_STYLE_PATH)):
        if extended:
            # 4 x 2 grid at ES&T double-column width: the four compact panels
            # on top, the four grouped stacked areas below.
            fig, axes = plt.subplots(
                4,
                2,
                figsize=(
                    fpal.mm_to_inch(_EXT_WIDTH_MM),
                    fpal.mm_to_inch(_EXT_HEIGHT_MM),
                ),
            )
            (ax_avg, ax_grade), (ax_prod, ax_price) = axes[:2]
            bot_axes = list(axes[2:].ravel())
        else:
            # Publication layout: 2x2 grid sized to the JCLP double-column width.
            fig, ((ax_avg, ax_grade), (ax_prod, ax_price)) = plt.subplots(
                2,
                2,
                figsize=(
                    fpal.mm_to_inch(_PUB_WIDTH_MM),
                    fpal.mm_to_inch(_PUB_HEIGHT_MM),
                ),
            )
        fig.suptitle(commodity.capitalize(), fontweight="bold")

        _draw_pub_panels(
            ax_avg,
            ax_grade,
            ax_prod,
            ax_price,
            grade_wide,
            prod_wide,
            wavg,
            ndata,
            usgs,
            used_prod,
            cumulative,
            fits,
            prices=prices,
        )

        if extended:
            _move_legend_below(ax_avg, ncol=2)
            _move_legend_below(ax_grade, ncol=1)
            _move_legend_below(ax_prod, ncol=1)
            if ax_price.get_legend() is not None:
                ax_price.get_legend().remove()  # single series; named in the caption
            ax_prod.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1e6:g}"))
            ax_prod.set_ylabel("Mine production,\nmetal content (Mt/yr)")
            for ax, (group_col, title) in zip(bot_axes, _EXTENDED_GROUPS):
                _stacked_area_grouped(ax, tidy, group_col)
                ax.set_title(title)
                ax.set_xlabel("Year")
                ax.set_ylabel("Mine production,\nmetal content (Mt/yr)")
            out_path = out_dir / f"{commodity}_extended.png"
            fig.savefig(out_path)
        else:
            out_path = out_dir / f"{commodity}_combined.png"
            fig.savefig(out_path)
        plt.close(fig)
    return out_path


def _tier_groups(means: pd.Series) -> list[list[str]]:
    """Split commodities into value tiers, ordered high -> low.

    Returns a list of commodity groups (top panel first). Empty tiers are
    dropped, so the number of groups adapts to the data.

    Args:
        means: Mean grade per commodity.

    Returns:
        Commodity groups, highest tier first.
    """
    valid = means[means.notna()]
    edges = [-np.inf, *sorted(_TIER_BOUNDARIES), np.inf]
    groups = []
    for lo, hi in zip(edges[:-1], edges[1:]):  # ascending bins low -> high
        members = sorted(valid.index[(valid >= lo) & (valid < hi)])
        groups.append(members)
    # Reverse to high -> low and drop empty tiers.
    return [g for g in reversed(groups) if g]


def _tier_ylim(
    wide: pd.DataFrame, members: list[str], is_lowest: bool
) -> tuple[float, float]:
    """Return padded y-limits for one tier panel.

    Args:
        wide: Year x commodity grades.
        members: Commodities in the panel.
        is_lowest: Whether this is the bottom panel (anchored at zero).

    Returns:
        Lower and upper y-limit.
    """
    values = wide[members].to_numpy()
    gmin = float(np.nanmin(values))
    gmax = float(np.nanmax(values))
    span = gmax - gmin
    pad = span * 0.1 if span > 0 else (abs(gmax) * 0.1 or 1.0)
    lo = 0.0 if is_lowest else gmin - pad
    return lo, gmax + pad


def plot_weighted_average_lines_broken(
    wavg_wide: pd.DataFrame,
    out_dir: Path | None = None,
) -> Path:
    """All-commodities weighted-average ore-grade lines in one figure.

    Uses a broken y-axis split into value tiers (iron/manganese on top, the
    mid-grade commodities in the middle, gold/PGMs at the bottom) so lines at
    very different magnitudes remain readable.

    Args:
        wavg_wide: Year x commodity weighted-average grades.
        out_dir: Output folder; defaults to the compact figures folder.

    Returns:
        Path of the saved PNG.
    """
    out_dir = out_dir or FIGURES_HISTORICAL_COMPACT_DIR
    ensure_dirs()

    wavg_wide = wavg_wide.sort_index()
    commodities = list(wavg_wide.columns)
    cmap = plt.get_cmap("tab10")
    colors = {c: cmap(i % 10) for i, c in enumerate(commodities)}

    means = wavg_wide.mean(skipna=True)
    groups = _tier_groups(means)
    n_panels = len(groups)

    fig, axes = plt.subplots(
        n_panels,
        1,
        sharex=True,
        figsize=(11, 3 + 2.2 * n_panels),
        gridspec_kw={"hspace": 0.08},
        squeeze=False,
    )
    axes = [row[0] for row in axes]

    # Plot each commodity only on its own tier panel so values at very different
    # magnitudes each appear exactly once.
    handles: list = []
    labels: list = []
    for ax, members in zip(axes, groups):
        for c in members:
            s = wavg_wide[c].dropna()
            (line,) = ax.plot(
                s.index, s.values, marker="o", markersize=3, label=c, color=colors[c]
            )
            handles.append(line)
            labels.append(c)
        ax.grid(True, alpha=0.3)

    for k, (ax, members) in enumerate(zip(axes, groups)):
        ax.set_ylim(*_tier_ylim(wavg_wide, members, is_lowest=(k == n_panels - 1)))

    # Diagonal break marks between each adjacent pair of panels.
    d = 0.015
    for k in range(n_panels - 1):
        upper, lower = axes[k], axes[k + 1]
        upper.spines["bottom"].set_visible(False)
        lower.spines["top"].set_visible(False)
        upper.tick_params(labelbottom=False, bottom=False)
        kw = dict(transform=upper.transAxes, color="k", clip_on=False, lw=1)
        upper.plot((-d, +d), (-d, +d), **kw)
        upper.plot((1 - d, 1 + d), (-d, +d), **kw)
        kw.update(transform=lower.transAxes)
        lower.plot((-d, +d), (1 - d, 1 + d), **kw)
        lower.plot((1 - d, 1 + d), (1 - d, 1 + d), **kw)

    axes[-1].set_xlim(*_XLIM)
    axes[-1].set_xlabel("Year")
    fig.suptitle("Weighted-average ore grade by commodity", fontsize=13)
    fig.supylabel("Weighted-average ore grade (%)")
    axes[0].legend(handles, labels, fontsize="small", ncol=2, frameon=False)

    out_path = out_dir / "weighted_average_ore_grade.png"
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out_path
