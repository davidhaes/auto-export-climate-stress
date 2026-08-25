from __future__ import annotations

import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.patches import FancyArrow
from matplotlib_scalebar.scalebar import ScaleBar


def add_scalebar(ax: Axes, location: str = "lower left") -> None:
    # axes assumed to be in metric CRS for accurate scale
    ax.add_artist(ScaleBar(dx=1, units="m", location=location, frameon=False))


def add_north_arrow(ax: Axes, x: float = 0.94, y: float = 0.92, size: float = 0.05) -> None:
    arrow = FancyArrow(
        x, y - size, 0, size, transform=ax.transAxes,
        width=size * 0.18, head_width=size * 0.6, head_length=size * 0.5,
        length_includes_head=True, color="black",
    )
    ax.add_patch(arrow)
    ax.text(x, y + 0.005, "N", transform=ax.transAxes, ha="center", va="bottom",
            fontsize=9, fontweight="bold")


def add_source_attribution(ax: Axes, text: str) -> None:
    ax.text(
        0.01, 0.01, text, transform=ax.transAxes, ha="left", va="bottom",
        fontsize=7, color="#444444",
        bbox=dict(facecolor="white", edgecolor="none", alpha=0.7, pad=2),
    )


def base_axes(figsize=(10, 8)) -> tuple[plt.Figure, Axes]:
    fig, ax = plt.subplots(figsize=figsize, dpi=300)
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    return fig, ax


def add_basemap_safe(ax: Axes, crs) -> None:
    try:
        import contextily as cx
        cx.add_basemap(ax, crs=crs, source=cx.providers.CartoDB.Positron, attribution=False)
    except Exception:
        # offline fallback: keep plain background
        ax.set_facecolor("#F5F5F5")


def title_block(ax: Axes, title: str, subtitle: str) -> None:
    ax.set_title(title, fontsize=13, fontweight="bold", loc="left", pad=14)
    ax.text(0.0, 1.01, subtitle, transform=ax.transAxes, fontsize=9,
            color="#555555", ha="left", va="bottom")
