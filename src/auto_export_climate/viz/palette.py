"""One colour palette for every figure in the manuscript.

Before this module the nine figures used three unrelated schemes: Okabe-Ito for
node types, a RdYlBu diverging pair for scenarios, and ad hoc picks such as
#7B3294 and #1A9850 elsewhere. The same variable therefore changed colour
between figures, and two of the schemes were not safe for readers with colour
vision deficiency.

Everything here comes from the Okabe-Ito qualitative set (Okabe and Ito, 2008),
which is distinguishable under deuteranopia, protanopia and tritanopia, plus a
single-hue blue ramp from ColorBrewer for the one variable that is ordinal
rather than categorical. Both are standard choices for print journals and both
survive greyscale reproduction with distinct luminance.

The red-green traffic light used for benefit-cost classification was removed.
Red against green is the least accessible pair in common use, and the variable
it encoded is ordered rather than categorical, so an orange-to-blue ramp carries
the same meaning without the accessibility cost.

Reference
  Okabe, M., Ito, K. (2008). Color Universal Design (CUD): how to make figures
    and presentations that are friendly to colorblind people.
    https://jfly.uni-koeln.de/color/
  Harrower, M., Brewer, C.A. (2003). ColorBrewer.org: an online tool for
    selecting colour schemes for maps. Cartogr. J. 40 (1), 27-37.
"""
from __future__ import annotations

# Okabe-Ito qualitative set
BLUE = "#0072B2"
ORANGE = "#E69F00"
VERMILLION = "#D55E00"
GREEN = "#009E73"
SKY = "#56B4E9"
PURPLE = "#CC79A7"
YELLOW = "#F0E442"
BLACK = "#000000"

# Node type. Used by the map, the network diagram and the decomposition bars, so
# a plant is the same blue wherever it appears.
NODE = {
    "plant": BLUE,
    "corridor": ORANGE,
    "port": VERMILLION,
    "buyer": GREEN,
}

# Emission pathway. Low pathway cool, high pathway warm, which is the convention
# readers expect and which also separates them in greyscale.
SCENARIO = {
    "baseline": SKY,
    "rcp45": BLUE,
    "rcp85": VERMILLION,
}

# Ordered three-level scale for a quantity classified against a threshold,
# running from the unfavourable end to the favourable end.
ORDINAL_3 = [VERMILLION, ORANGE, BLUE]

# Categorical sequence for variables with no order, such as shock type. The two
# blues sit at opposite ends so they never appear adjacent in a legend.
CATEGORY = [BLUE, ORANGE, GREEN, PURPLE, SKY, VERMILLION]

# Discount rate is ordinal, so it takes a single-hue ramp rather than a
# categorical set: darker means a higher rate.
DISCOUNT = {0.03: "#92C5DE", 0.05: "#2166AC", 0.08: "#08306B"}

# Structural greys
INK = "#222222"        # outlines, text, median rules
FRAME = "#666666"      # legend and axis frames
GRID = "#888888"       # gridlines and reference lines


# ---------------------------------------------------------------------------
# Names used by the exploratory outputs
#
# `viz/maps.py`, `viz/charts.py` and `viz/interactive.py` predate the manuscript
# figures and import the palette under these names. They are kept so the
# exploratory layer keeps working, and they now resolve to the same colours the
# manuscript figures use, which is the point of having one palette.
# ---------------------------------------------------------------------------

NODE_TYPE_COLORS = dict(NODE)

BOUNDARY_COLOR = INK
HIGHLIGHT_COLOR = VERMILLION

# Matplotlib colormap names. Both are perceptually ordered and both keep their
# ordering under the common forms of colour vision deficiency.
SEQUENTIAL_HAZARD = "YlOrBr"
DIVERGING_DELTA = "PuOr_r"


def custom_risk_cmap(name: str = "risk"):
    """Sequential white-to-vermillion ramp for risk surfaces.

    Single hue, monotone in lightness, so it stays ordered in greyscale and
    under colour vision deficiency. Built here rather than taken from the
    matplotlib defaults so the risk maps end on the same vermillion the
    manuscript figures use for the high-emissions pathway.
    """
    from matplotlib.colors import LinearSegmentedColormap

    return LinearSegmentedColormap.from_list(
        name, ["#FFF7EC", "#FDD9A6", ORANGE, VERMILLION, "#7F2704"]
    )


def use_manuscript_style() -> None:
    """Fonts for figures submitted to the journal.

    The artwork guidelines ask for a sans-serif face, "it is best to use
    Helvetica or Arial", lettering of about 8 to 12 point, and minimal
    variation of type size inside one illustration. Matplotlib's default is
    DejaVu Sans, which is sans-serif but is not one of the two named faces.
    """
    import matplotlib as mpl

    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 10,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 9,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })
