"""Leiden University palette, CVD-safe category selection, and journal canvas widths.

Import this alongside ``style.mplstyle`` for every figure::

    import matplotlib.pyplot as plt
    from palette import get_categorical, mm_to_inch, FIGWIDTH_MM

    plt.style.use("assets/style.mplstyle")
    fig, ax = plt.subplots(
        figsize=(mm_to_inch(FIGWIDTH_MM["elsevier"]["single"]), mm_to_inch(60))
    )
    colors = get_categorical(3)

The Leiden palette is a brand identity palette, not a perceptual data palette.
It is only colourblind-safe up to four categories; see references/color-guide.md
for the CAM02-UCS analysis behind that limit.
"""

from __future__ import annotations

import colorsys
import warnings

__all__ = [
    "LEIDEN_MAIN",
    "LEIDEN_SUB",
    "CVD_SAFE_ORDER",
    "OKABE_ITO",
    "TOL_BRIGHT",
    "CVD_SAFE_MAX",
    "CVD_MARGINAL_MAX",
    "get_categorical",
    "shade_family",
    "grouped_categorical",
    "FAMILY_BASES",
    "FAMILY_WINDOWS",
    "sequential",
    "diverging",
    "emphasize",
    "desaturate",
    "FIGWIDTH_MM",
    "MAX_HEIGHT_MM",
    "mm_to_inch",
    "inch_to_mm",
]

# --------------------------------------------------------------------------
# Palettes
# --------------------------------------------------------------------------

#: Official UL ``Hoofdkleuren``.
LEIDEN_MAIN = {
    "gga_teal": "#007679",
    "humanities_green": "#4D781F",
    "medicine_blue": "#0E67B9",
    "social_purple": "#6433AB",
    "law_magenta": "#A41467",
    "science_orange": "#BE4500",
    "archaeology_green": "#00653F",
    "navy": "#001158",
    "warm_grey": "#524F47",
}

#: Official UL ``Subkleuren``, paired to LEIDEN_MAIN by key.
LEIDEN_SUB = {
    "gga_teal": "#CAF5EB",
    "humanities_green": "#E2F6CB",
    "medicine_blue": "#CAE9FF",
    "social_purple": "#CCBBFF",
    "law_magenta": "#F7C8D7",
    "science_orange": "#FFF0D7",
    "archaeology_green": "#C0E1CC",
    "navy": "#BCD2FF",
    "warm_grey": "#C9BEC0",
}

#: Leiden colours ordered so that any prefix of this list stays CVD-safe.
#: Worst-case CAM02-UCS deltaE across deuteranomaly, protanomaly and
#: tritanomaly at severity 100: n=3 -> 30.4, n=4 -> 21.3, n=5 -> 13.5.
CVD_SAFE_ORDER = [
    "#007679",  # teal
    "#BE4500",  # science orange
    "#001158",  # navy
    "#6433AB",  # purple
    "#524F47",  # warm grey
]

#: Comfortable ceiling for the Leiden palette.
CVD_SAFE_MAX = 4
#: Absolute ceiling, marginal — requires redundant encoding.
CVD_MARGINAL_MAX = 5

#: Okabe-Ito, designed for colour vision deficiency. Safe at full length.
OKABE_ITO = [
    "#E69F00",  # orange
    "#56B4E9",  # sky blue
    "#009E73",  # bluish green
    "#F0E442",  # yellow
    "#0072B2",  # blue
    "#D55E00",  # vermillion
    "#CC79A7",  # reddish purple
    "#000000",  # black
]

#: Paul Tol bright. Safe at full length, softer register than Okabe-Ito.
TOL_BRIGHT = [
    "#4477AA",  # blue
    "#EE6677",  # red
    "#228833",  # green
    "#CCBB44",  # yellow
    "#66CCEE",  # cyan
    "#AA3377",  # purple
    "#BBBBBB",  # grey
]


# --------------------------------------------------------------------------
# Colour helpers
# --------------------------------------------------------------------------

def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        *(int(round(max(0.0, min(1.0, c)) * 255)) for c in rgb)
    )


def get_categorical(n: int, fallback: str = "okabe_ito") -> list[str]:
    """Return ``n`` categorical colours, enforcing colourblind safety.

    Up to four categories this returns Leiden colours in CVD-safe order. At
    five it returns Leiden colours but warns that redundant encoding is
    required. At six or more it switches to a purpose-built CVD-safe palette
    and warns, because the Leiden palette cannot separate that many categories
    for colourblind readers.

    The warning is deliberate: the user chose the institutional palette on
    purpose and should be told when it is being overridden, and why.

    Parameters
    ----------
    n : int
        Number of categories.
    fallback : {"okabe_ito", "tol_bright"}
        Which CVD-safe palette to use beyond the Leiden ceiling.
    """
    if n < 1:
        raise ValueError("n must be at least 1")

    if n <= CVD_SAFE_MAX:
        return CVD_SAFE_ORDER[:n]

    if n == CVD_MARGINAL_MAX:
        warnings.warn(
            "5 categories is marginal for the Leiden palette (worst-case "
            "deltaE 13.5 under simulated colour vision deficiency). Add "
            "redundant encoding — hatching, distinct markers, or direct "
            "labelling — so colour is not the sole carrier of the "
            "distinction. Consider aggregating categories instead.",
            stacklevel=2,
        )
        return CVD_SAFE_ORDER[:n]

    palettes = {"okabe_ito": OKABE_ITO, "tol_bright": TOL_BRIGHT}
    if fallback not in palettes:
        raise ValueError(f"fallback must be one of {sorted(palettes)}")
    chosen = palettes[fallback]

    warnings.warn(
        f"{n} categories exceeds what the Leiden palette can separate for "
        f"colourblind readers (worst-case deltaE drops to 8.1 at 6 "
        f"categories). Falling back to {fallback}. Tell the user the "
        f"institutional palette was overridden and why. Reducing the "
        f"category count — faceting, or aggregating a long tail into "
        f"'other' — is often the better fix.",
        stacklevel=2,
    )

    if n > len(chosen):
        raise ValueError(
            f"{n} categories exceeds the {len(chosen)}-colour {fallback} "
            f"palette. No categorical palette separates this many reliably; "
            f"facet the figure or aggregate categories instead."
        )
    return chosen[:n]


#: Base hues for shade families, verified by exhaustive CVD search.
#: These differ from CVD_SAFE_ORDER because a family must stay separable
#: across its whole lightness range, not just at full saturation. Teal and
#: navy are both dark blues: at full saturation they separate, but their
#: shade ramps collide badly (worst-case deltaE 0.6), so they never pair.
FAMILY_BASES = {
    2: ["#001158", "#BE4500"],                        # navy + orange, dE 22.7
    3: ["#0E67B9", "#007679", "#BE4500"],             # blue + teal + orange
    # 3 families of 3+ is marginal; see grouped_categorical warnings.
}

#: Alternative 2-family pair matching the purple/orange register of common
#: scenario figures. Slightly lower separation than navy+orange (21.3).
FAMILY_BASES_ALT = ["#6433AB", "#BE4500"]

#: Staggered lightness windows, one per family. Staggering matters: without
#: it, the lightest shade of every family converges toward white and the
#: pale members collide (deltaE 11.2 under tritanomaly).
FAMILY_WINDOWS = [
    (0.22, 0.75),
    (0.30, 0.90),
    (0.26, 0.82),
    (0.34, 0.86),
]


def shade_family(base: str, n: int, dark: float | None = None,
                 light: float | None = None) -> list[str]:
    """Return ``n`` shades of one hue, ordered dark to light.

    Use this when categories fall into natural groups — countries within a
    region, technologies within a class, processes within a life-cycle stage.
    Hue carries the group, lightness carries the member. This is the pattern
    that lets a figure exceed the four-category colour ceiling: lightness
    survives all three forms of colour vision deficiency, so a well-spaced
    shade ramp stays readable where six distinct hues would not.

    In a stacked area or bar, order members dark-at-the-bottom so the largest
    contributor sits on the flat baseline.

    Parameters
    ----------
    base : str
        Key in ``LEIDEN_MAIN``, or a hex string.
    n : int
        Number of shades.
    dark, light : float, optional
        HLS lightness bounds. Defaults come from ``FAMILY_WINDOWS[0]``.
    """
    if n < 1:
        raise ValueError("n must be at least 1")
    hex_color = LEIDEN_MAIN.get(base, base)
    if n == 1:
        return [hex_color]

    d, l = FAMILY_WINDOWS[0]
    dark = d if dark is None else dark
    light = l if light is None else light

    r, g, b = _hex_to_rgb(hex_color)
    h, _, s = colorsys.rgb_to_hls(r, g, b)
    step = (light - dark) / (n - 1)
    return [
        _rgb_to_hex(colorsys.hls_to_rgb(h, dark + i * step, s))
        for i in range(n)
    ]


def grouped_categorical(sizes: list[int],
                        bases: list[str] | None = None) -> list[list[str]]:
    """Return one shade family per group, as a list of colour lists.

    ``sizes`` gives the number of members in each group, e.g. ``[3, 3]`` for
    six categories split into two groups of three. Returns nested lists so
    the caller can keep the grouping when building the legend — a grouped
    legend is what makes this encoding readable.

    Verified worst-case CAM02-UCS deltaE across deuteranomaly, protanomaly
    and tritanomaly:

    ==================  =====  ========
    Configuration       Total  worst dE
    ==================  =====  ========
    2 groups of 3           6      22.7
    2 groups of 2           4      >25
    3 groups of 2           6      19.0
    3 groups of 3           9      15.7  (marginal)
    ==================  =====  ========

    Beyond three groups, or groups larger than three, colour alone stops
    working — facet the figure instead.
    """
    if not sizes or any(n < 1 for n in sizes):
        raise ValueError("sizes must be a non-empty list of positive ints")

    n_groups = len(sizes)
    total = sum(sizes)

    if bases is None:
        bases = FAMILY_BASES.get(n_groups)
        if bases is None:
            if n_groups > 3:
                raise ValueError(
                    f"{n_groups} shade families exceeds what stays separable "
                    f"under colour vision deficiency. Facet the figure, or "
                    f"aggregate groups, rather than adding more hues."
                )
            bases = FAMILY_BASES[max(FAMILY_BASES)][:n_groups]

    if len(bases) < n_groups:
        raise ValueError(f"need {n_groups} bases, got {len(bases)}")

    if n_groups >= 3 and max(sizes) >= 3:
        warnings.warn(
            f"{n_groups} groups with up to {max(sizes)} shades each "
            f"({total} colours) is marginal — worst-case deltaE around 15.7 "
            f"under simulated colour vision deficiency. Add direct labelling "
            f"or a grouped legend, and consider faceting instead.",
            stacklevel=2,
        )
    if max(sizes) > 4:
        warnings.warn(
            f"a shade family of {max(sizes)} members packs the lightness "
            f"range too tightly to read reliably. Split the group or facet.",
            stacklevel=2,
        )

    return [
        shade_family(bases[i], n, *FAMILY_WINDOWS[i % len(FAMILY_WINDOWS)])
        for i, n in enumerate(sizes)
    ]


def sequential(base: str = "science_orange", n: int = 5,
               light: float = 0.92, dark: float = 0.25) -> list[str]:
    """Build a single-hue sequential ramp from a Leiden colour.

    Lightness increases monotonically from ``light`` (low values) to ``dark``
    (high values), which is what makes a sequential scheme readable — a ramp
    that brightens then darkens reads as two groups rather than one scale.

    Parameters
    ----------
    base : str
        Key in ``LEIDEN_MAIN``, or a hex string.
    n : int
        Number of steps.
    light, dark : float
        HLS lightness at the low and high ends.
    """
    hex_color = LEIDEN_MAIN.get(base, base)
    r, g, b = _hex_to_rgb(hex_color)
    h, _, s = colorsys.rgb_to_hls(r, g, b)
    if n < 2:
        raise ValueError("n must be at least 2")
    step = (light - dark) / (n - 1)
    return [
        _rgb_to_hex(colorsys.hls_to_rgb(h, light - i * step, s))
        for i in range(n)
    ]


def diverging(low: str = "medicine_blue", high: str = "science_orange",
              n: int = 7, centre: str = "#F7F7F7") -> list[str]:
    """Build a diverging ramp between two Leiden hues, symmetric about centre.

    Use only when the data has a genuine midpoint — zero change, a baseline
    scenario, a policy threshold. Centring on the arithmetic midpoint of the
    data range invents a meaning that is not in the data, and readers will
    read the colour flip as crossing a threshold.

    ``n`` should be odd so one bin sits on the centre.
    """
    if n < 3:
        raise ValueError("n must be at least 3")
    half = n // 2
    low_ramp = sequential(low, n=half + 1, light=0.92, dark=0.30)[::-1][:half]
    high_ramp = sequential(high, n=half + 1, light=0.92, dark=0.30)[1:]
    if n % 2:
        return low_ramp + [centre] + high_ramp
    return low_ramp + high_ramp


def desaturate(hex_color: str, amount: float = 0.65,
               lighten: float = 0.15) -> str:
    """Push a colour toward grey so it recedes behind emphasized elements."""
    r, g, b = _hex_to_rgb(hex_color)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return _rgb_to_hex(
        colorsys.hls_to_rgb(h, min(1.0, l + lighten), max(0.0, s * (1 - amount)))
    )


def emphasize(colors: list[str], highlight: int | list[int]) -> list[str]:
    """Return ``colors`` with the highlighted entries kept at full saturation
    and everything else desaturated.

    What to emphasize depends on the figure's objective and audience — the
    same data emphasized differently is a different figure. Ask the user
    rather than guessing.

    Parameters
    ----------
    colors : list of str
        Hex colours, e.g. from ``get_categorical``.
    highlight : int or list of int
        Index or indices to keep at full saturation.
    """
    idx = {highlight} if isinstance(highlight, int) else set(highlight)
    out_of_range = [i for i in idx if not 0 <= i < len(colors)]
    if out_of_range:
        raise IndexError(f"highlight index out of range: {out_of_range}")
    return [c if i in idx else desaturate(c) for i, c in enumerate(colors)]


# --------------------------------------------------------------------------
# Canvas sizing
# --------------------------------------------------------------------------

#: Figure widths in mm by publisher/journal. Verified August 2026 — tell the
#: user to re-check the target journal's current Guide for Authors.
FIGWIDTH_MM = {
    "elsevier": {"minimal": 30, "single": 90, "onehalf": 140, "double": 190},
    "j_cleaner_production": {"minimal": 30, "single": 90, "onehalf": 140, "double": 190},
    "resources_conservation_recycling": {"minimal": 30, "single": 90, "onehalf": 140, "double": 190},
    "environmental_science_technology": {"single": 84.7, "double_min": 105.8, "double": 177.8},
    "int_j_lca": {"minimal": 39, "single": 84, "onehalf": 129, "double": 174},
    "nature": {"single": 89, "double": 183},
    # UNVERIFIED — Wiley house range only. Confirm against JIE Author Guidelines.
    "j_industrial_ecology": {"single": 80, "double": 178},
}

#: Maximum figure height in mm. ACS counts the caption inside its limit.
MAX_HEIGHT_MM = {
    "elsevier": 240,
    "j_cleaner_production": 240,
    "resources_conservation_recycling": 240,
    "environmental_science_technology": 233,  # includes caption, ~12 pt/line
    "int_j_lca": 234,
    "nature": 170,
    "j_industrial_ecology": None,  # not published by Wiley
}


def mm_to_inch(mm: float) -> float:
    """Convert millimetres to inches for ``figsize``."""
    return mm / 25.4


def inch_to_mm(inch: float) -> float:
    """Convert inches back to millimetres for checking against journal specs."""
    return inch * 25.4
