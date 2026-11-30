"""Cumulative mine production and power-law regressions of ore grade.

Reads the weighted-average grades, the USGS production table and the SPGlobal
prices, and writes the cumulative production table and the regression equations
and parameters to ``reports/tables`` and ``reports/regression``. Grade is fitted
against year, annual production, cumulative production and price, using
``a * X^b`` or ``a * X^b + c``, whichever has the better R^2.
"""

from __future__ import annotations

from pathlib import Path
from typing import TypeAlias

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike
from scipy.optimize import curve_fit

from .prices import price_for
from .usgs import usgs_production_for
from .utils import REGRESSION_DIR, TABLES_DIR, YEAR_MAX, ensure_dirs

CUMULATIVE_START_YEAR = 1996

# Labels used as keys in the nested fits dict.
REG_TIME = "time"
REG_ANNUAL = "annual"
REG_CUMULATIVE = "cumulative"
REG_PRICE = "price"

# A fitted model: form, a, b, c, r2 and n.
FitDict: TypeAlias = dict[str, float | str | int]
# Fits per commodity and regression type; missing fits are None.
FitsByCommodity: TypeAlias = dict[str, dict[str, FitDict | None]]


def build_cumulative_table(
    commodities: list[str], usgs_df: pd.DataFrame | None
) -> pd.DataFrame:
    """Return a years x commodity table of cumulative mine production (tonnes).

    Args:
        commodities: Commodity keys to include.
        usgs_df: USGS production table.

    Returns:
        Cumulative production since ``CUMULATIVE_START_YEAR``; commodities
        without USGS data are omitted.
    """
    years = pd.RangeIndex(CUMULATIVE_START_YEAR, YEAR_MAX + 1, name="year")
    cols: dict[str, pd.Series] = {}
    for commodity in commodities:
        prod = usgs_production_for(commodity, usgs_df)
        if prod is None:
            continue
        annual = prod.reindex(years)
        cols[commodity] = annual.cumsum()
    table = pd.DataFrame(cols, index=years)
    return table.sort_index(axis=1)


def _r2(y: np.ndarray, y_hat: np.ndarray) -> float:
    """Return the coefficient of determination of ``y_hat`` against ``y``."""
    ss_res = float(np.sum((y - y_hat) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    return 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan


def _power(x: ArrayLike, a: float, b: float) -> np.ndarray:
    """Evaluate ``a * x^b``."""
    return a * np.power(x, b)


def _power_offset(x: ArrayLike, a: float, b: float, c: float) -> np.ndarray:
    """Evaluate ``a * x^b + c``."""
    return a * np.power(x, b) + c


def fit_power_law(x: ArrayLike, y: ArrayLike) -> FitDict | None:
    """Fit ``a*X^b`` and ``a*X^b+c`` and return the better (higher R^2) one.

    Non-finite and non-positive points are dropped before fitting.

    Args:
        x: Explanatory variable.
        y: Ore grades.

    Returns:
        The fit parameters, or ``None`` if fewer than three points remain or
        neither model could be fitted.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mask = np.isfinite(x) & np.isfinite(y) & (x > 0) & (y > 0)
    x, y = x[mask], y[mask]
    if len(x) < 3:
        return None

    candidates: list[FitDict] = []

    try:
        b_init, log_a_init = np.polyfit(np.log(x), np.log(y), 1)
        a_init = float(np.exp(log_a_init))
        y_hat = _power(x, a_init, b_init)
        candidates.append(
            {
                "form": "a*X^b",
                "a": a_init,
                "b": float(b_init),
                "c": 0.0,
                "r2": _r2(y, y_hat),
                "n": int(len(x)),
            }
        )
    except (ValueError, np.linalg.LinAlgError):
        a_init, b_init = 1.0, -0.1

    try:
        p0 = [
            a_init if np.isfinite(a_init) else 1.0,
            b_init if np.isfinite(b_init) else -0.1,
            float(np.min(y)),
        ]
        popt, _ = curve_fit(_power_offset, x, y, p0=p0, maxfev=20000)
        y_hat = _power_offset(x, *popt)
        candidates.append(
            {
                "form": "a*X^b + c",
                "a": float(popt[0]),
                "b": float(popt[1]),
                "c": float(popt[2]),
                "r2": _r2(y, y_hat),
                "n": int(len(x)),
            }
        )
    except (RuntimeError, ValueError):
        pass

    if not candidates:
        return None
    return max(candidates, key=lambda d: d["r2"] if np.isfinite(d["r2"]) else -np.inf)


def predict(fit: FitDict, x: ArrayLike) -> np.ndarray:
    """Evaluate a fitted model.

    Args:
        fit: Fit from ``fit_power_law``.
        x: Values of the explanatory variable.

    Returns:
        Predicted ore grades.
    """
    x = np.asarray(x, dtype=float)
    return fit["a"] * np.power(x, fit["b"]) + fit["c"]


def equation_string(fit: FitDict, var: str = "X") -> str:
    """Human-readable equation for a fit.

    Args:
        fit: Fit from ``fit_power_law``.
        var: Name of the x-variable in the equation.

    Returns:
        The equation text.
    """
    a, b, c = fit["a"], fit["b"], fit["c"]
    if fit["form"] == "a*X^b":
        return f"ore grade = {a:.4g} × {var}^{b:.4g}"
    return f"ore grade = {a:.4g} × {var}^{b:.4g} + {c:.4g}"


def _fit_joined(x: pd.Series | None, y: pd.Series) -> FitDict | None:
    """Fit a power law on the years where both series have values.

    Args:
        x: Year-indexed explanatory variable, or ``None`` if unavailable.
        y: Year-indexed ore grades.

    Returns:
        The fit, or ``None`` if ``x`` is missing or the fit fails.
    """
    if x is None:
        return None
    joined = pd.DataFrame({"x": x, "y": y}).dropna()
    return fit_power_law(joined["x"].to_numpy(), joined["y"].to_numpy())


def fit_all(
    weighted_avg_wide: pd.DataFrame,
    cumulative_table: pd.DataFrame,
    usgs_df: pd.DataFrame | None,
    prices_df: pd.DataFrame | None = None,
) -> FitsByCommodity:
    """Fit the four power-law regressions per commodity.

    Args:
        weighted_avg_wide: Years x commodity weighted-average grades.
        cumulative_table: Years x commodity cumulative production.
        usgs_df: USGS production table.
        prices_df: Annual mean prices, if available.

    Returns:
        ``{commodity: {REG_TIME: fit, REG_ANNUAL: fit, REG_CUMULATIVE: fit,
        REG_PRICE: fit}}``; missing fits are ``None``.
    """
    result: FitsByCommodity = {}

    for commodity in cumulative_table.columns:
        if commodity not in weighted_avg_wide.columns:
            continue
        grade = weighted_avg_wide[commodity]
        grade_valid = grade.dropna()
        result[commodity] = {
            REG_TIME: fit_power_law(
                grade_valid.index.astype(float).to_numpy(), grade_valid.to_numpy()
            ),
            REG_ANNUAL: _fit_joined(usgs_production_for(commodity, usgs_df), grade),
            REG_CUMULATIVE: _fit_joined(
                cumulative_table[commodity], grade.reindex(cumulative_table.index)
            ),
            REG_PRICE: _fit_joined(price_for(commodity, prices_df), grade),
        }

    return result


def save_cumulative_table(cumulative_table: pd.DataFrame) -> tuple[Path, Path]:
    """Save the cumulative production table as CSV and Excel.

    Args:
        cumulative_table: Table from ``build_cumulative_table``.

    Returns:
        Paths of the CSV and XLSX files.
    """
    ensure_dirs()
    csv_path = TABLES_DIR / "cumulative_mine_production.csv"
    xlsx_path = TABLES_DIR / "cumulative_mine_production.xlsx"
    cumulative_table.to_csv(csv_path)
    cumulative_table.to_excel(xlsx_path)
    return csv_path, xlsx_path


def save_regression(fits: FitsByCommodity) -> tuple[Path, Path]:
    """Save regression equations (.txt) and parameters (.csv).

    Args:
        fits: Fits from ``fit_all``.

    Returns:
        Paths of the text and CSV files.
    """
    ensure_dirs()
    txt_path = REGRESSION_DIR / "regression_equations.txt"
    csv_path = REGRESSION_DIR / "regression_parameters.csv"

    reg_types = [
        (REG_TIME, "x = year", "t"),
        (REG_ANNUAL, "x = USGS annual production", "P"),
        (REG_CUMULATIVE, "x = cumulative production", "X"),
        (REG_PRICE, "x = annual mean closing price", "price"),
    ]

    lines = [
        "Power-law regressions: ore grade (%) vs three x-variables",
        f"Data from {CUMULATIVE_START_YEAR} onwards. y = annual production-weighted ore grade.",
        "",
    ]
    rows = []
    for commodity in sorted(fits):
        lines.append(f"--- {commodity} ---")
        for reg_key, x_label, var in reg_types:
            fit = fits[commodity].get(reg_key)
            if fit is None:
                lines.append(f"  {x_label:<34} no fit")
                continue
            lines.append(
                f"  {x_label:<34} {equation_string(fit, var)}  "
                f"(R^2={fit['r2']:.4f}, n={fit['n']}, form={fit['form']})"
            )
            rows.append(
                {
                    "commodity": commodity,
                    "regression_type": reg_key,
                    "x_variable": x_label,
                    "form": fit["form"],
                    "a": fit["a"],
                    "b": fit["b"],
                    "c": fit["c"],
                    "r2": fit["r2"],
                    "n": fit["n"],
                }
            )
        lines.append("")

    txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    return txt_path, csv_path
