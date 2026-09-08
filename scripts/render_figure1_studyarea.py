"""Render Figure 1: study area map.

Single panel showing the two industrial estate footprints, the logistics
corridors and the port envelopes, with no wider-area inset.

Plant nodes are drawn from plant_kiic.geojson and plant_mm2100.geojson, the
area-equivalent estate discs the analysis uses. Earlier versions drew
plant_cluster.geojson, the four-kabupaten union, which is 6,563 km2 and is no
longer part of the model.

The Indonesia locator inset was removed to meet the journal's map policy, which
states that readers should be able to locate the study area using common mapping
platforms and that authors should not include a location map displaying a larger
area than the bounding box of the study area. Editors ask for changes during
review when a figure does not follow it. The caption carries the required note
that map lines delineate study areas and do not necessarily depict accepted
national boundaries.

Output: manuscript/figures/figure_1_studyarea.png at 300 dpi
"""
from __future__ import annotations
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.lines as mlines
import matplotlib.patches as mpatches
from matplotlib_scalebar.scalebar import ScaleBar
import contextily as cx

from auto_export_climate.io_utils.paths import get_paths


from auto_export_climate.viz.palette import use_manuscript_style

use_manuscript_style()

# ---- Color palette (colorblind-safe, Okabe-Ito) ----
COLOR_PLANT = "#0072B2"
COLOR_CORRIDOR = "#E69F00"
COLOR_PORT = "#D55E00"
COLOR_BOUNDARY = "#222222"
COLOR_ANNOTATION = "#000000"


def add_north_arrow(ax, x=0.05, y=0.95, size=0.06):
    """Compact north arrow placed at top-left of main map."""
    ax.annotate(
        "N", xy=(x, y), xytext=(x, y - size),
        xycoords="axes fraction",
        ha="center", va="center", fontsize=11, fontweight="bold",
        arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.55",
                        facecolor="black", edgecolor="black", lw=1.4),
        zorder=30,
    )


def label_with_box(ax, x, y, text, ha="left", va="center", fontsize=9):
    """Place a labeled text box at given map coordinates."""
    ax.annotate(
        text,
        xy=(x, y),
        fontsize=fontsize, fontweight="bold",
        color=COLOR_ANNOTATION,
        ha=ha, va=va,
        bbox=dict(boxstyle="round,pad=0.35",
                  facecolor="white", edgecolor="#333333",
                  linewidth=0.7, alpha=0.96),
        zorder=20,
    )


def main():
    p = get_paths()
    aoi_dir = p.data_aoi
    out_dir = p.root / "manuscript" / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Per-estate footprints, not the four-kabupaten polygon. The kabupaten
    # union was the geometry of the first release; it covered 6,563 km2 and made
    # the two plant nodes identical. Plotting it here would show a study area
    # that the analysis no longer uses.
    plant_kiic = gpd.read_file(aoi_dir / "plant_kiic.geojson").to_crs(3857)
    plant_mm2100 = gpd.read_file(aoi_dir / "plant_mm2100.geojson").to_crs(3857)
    plant = gpd.GeoDataFrame(
        gpd.pd.concat([plant_kiic, plant_mm2100], ignore_index=True), crs=3857)
    corridor_priok = gpd.read_file(aoi_dir / "corridor_priok.geojson").to_crs(3857)
    corridor_patimban = gpd.read_file(aoi_dir / "corridor_patimban.geojson").to_crs(3857)
    port_priok = gpd.read_file(aoi_dir / "port_tanjung_priok.geojson").to_crs(3857)
    port_patimban = gpd.read_file(aoi_dir / "port_patimban.geojson").to_crs(3857)

    # combined bounds with balanced padding
    all_aoi = gpd.GeoDataFrame(
        gpd.pd.concat([plant, corridor_priok, corridor_patimban,
                       port_priok, port_patimban], ignore_index=True),
        crs=3857
    )
    minx, miny, maxx, maxy = all_aoi.total_bounds

    # The corridors span about 100 km east to west while the whole study area is
    # only about 40 km north to south, so a square canvas would leave most of the
    # figure empty. Pad to a workable aspect, then size the canvas to match, so
    # the map fills the frame at equal scale in both directions.
    cx_mid, cy_mid = (minx + maxx) / 2, (miny + maxy) / 2
    half_w = (maxx - minx) / 2 * 1.18
    half_h = (maxy - miny) / 2 * 1.18
    target_aspect = 1.55  # width to height
    if half_w / half_h < target_aspect:
        half_w = half_h * target_aspect
    else:
        half_h = half_w / target_aspect
    # headroom at the top for the labels and the north arrow
    half_h *= 1.05
    cy_mid -= half_h * 0.02

    map_w = 11.0
    map_h = map_w / target_aspect * 1.05

    # ---- Figure setup ----
    fig = plt.figure(figsize=(map_w, map_h), dpi=300)

    ax = fig.add_axes([0.01, 0.01, 0.98, 0.98])
    ax.set_xlim(cx_mid - half_w, cx_mid + half_w)
    ax.set_ylim(cy_mid - half_h, cy_mid + half_h)
    ax.set_aspect("equal")

    # ---- Basemap ----
    basemap_added = False
    for provider in (cx.providers.CartoDB.Positron,
                     cx.providers.OpenStreetMap.Mapnik,
                     cx.providers.Esri.WorldGrayCanvas):
        try:
            cx.add_basemap(ax, crs=3857, source=provider,
                           attribution=False, zoom="auto")
            basemap_added = True
            break
        except Exception as e:
            print(f"basemap attempt failed: {e}")
            continue
    if not basemap_added:
        ax.set_facecolor("#F0F0F0")

    # ---- Data layers ----
    plant.plot(ax=ax, facecolor=COLOR_PLANT, edgecolor=COLOR_BOUNDARY,
               linewidth=0.9, alpha=0.95, zorder=6)
    # The estate footprints are 14.0 and 8.0 km2, small at corridor scale, so a
    # halo keeps them findable without exaggerating their true extent.
    plant.buffer(2600).plot(ax=ax, facecolor="none", edgecolor=COLOR_PLANT,
                            linewidth=1.4, alpha=0.55, zorder=5)
    corridor_priok.plot(ax=ax, facecolor=COLOR_CORRIDOR,
                        edgecolor="none", alpha=0.65, zorder=4)
    corridor_patimban.plot(ax=ax, facecolor=COLOR_CORRIDOR,
                           edgecolor="none", alpha=0.65, zorder=4)
    port_priok.plot(ax=ax, facecolor=COLOR_PORT,
                    edgecolor=COLOR_BOUNDARY, linewidth=1.0,
                    alpha=0.95, zorder=5)
    port_patimban.plot(ax=ax, facecolor=COLOR_PORT,
                       edgecolor=COLOR_BOUNDARY, linewidth=1.0,
                       alpha=0.95, zorder=5)

    # ---- Feature centroids ----
    priok_centroid = port_priok.geometry.iloc[0].centroid
    patimban_centroid = port_patimban.geometry.iloc[0].centroid
    kiic_centroid = plant_kiic.geometry.iloc[0].centroid
    mm2100_centroid = plant_mm2100.geometry.iloc[0].centroid

    # ---- Annotations with leader lines ----
    # Tanjung Priok: label above the port
    lx1, ly1 = priok_centroid.x + 1000, priok_centroid.y + 7500
    ax.plot([priok_centroid.x, lx1], [priok_centroid.y, ly1 - 900],
            color="#333333", lw=0.8, zorder=15)
    label_with_box(ax, lx1, ly1, "Tanjung Priok Port",
                   ha="center", va="bottom", fontsize=9)

    # Patimban: label above the port
    lx2, ly2 = patimban_centroid.x - 1000, patimban_centroid.y + 7500
    ax.plot([patimban_centroid.x, lx2], [patimban_centroid.y, ly2 - 900],
            color="#333333", lw=0.8, zorder=15)
    label_with_box(ax, lx2, ly2, "Patimban Port",
                   ha="center", va="bottom", fontsize=9)

    # Plant estates: label each one, since they are separate nodes
    kx, ky = kiic_centroid.x + 2500, kiic_centroid.y + 7000
    ax.plot([kiic_centroid.x, kx], [kiic_centroid.y, ky - 900],
            color="#333333", lw=0.8, zorder=15)
    label_with_box(ax, kx, ky, "KIIC estate", ha="center", va="bottom",
                   fontsize=9)

    mx, my = mm2100_centroid.x - 3000, mm2100_centroid.y + 7000
    ax.plot([mm2100_centroid.x, mx], [mm2100_centroid.y, my - 900],
            color="#333333", lw=0.8, zorder=15)
    label_with_box(ax, mx, my, "MM2100 estate", ha="center", va="bottom",
                   fontsize=9)

    # ---- Cartographic elements ----
    # Scale bar: bottom-right
    scale = ScaleBar(dx=1, units="m", location="lower right",
                     length_fraction=0.18, scale_loc="bottom",
                     box_alpha=0.92, color=COLOR_ANNOTATION,
                     font_properties={"size": 8.5},
                     pad=0.4, border_pad=0.6)
    ax.add_artist(scale)

    # North arrow: top-left of map
    add_north_arrow(ax, x=0.05, y=0.95, size=0.05)

    # Remove tick marks for clean look
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlabel("")
    ax.set_ylabel("")
    for spine in ax.spines.values():
        spine.set_linewidth(0.9)
        spine.set_edgecolor("#222222")

    # Elsevier puts the figure title in the caption, not in the artwork, so
    # every figure in this manuscript carries labels and a legend only.

    # ---- Legend: bottom-left ----
    # Each handle repeats the shape it stands for on the map: the estate
    # footprints are area-equivalent discs, the corridors are buffered lines
    # and the ports are rectangular envelopes. A square swatch for all three,
    # which is what mpatches.Patch gives, told the reader the plant nodes were
    # squares.
    legend_elements = [
        mlines.Line2D([], [], linestyle="none", marker="o", markersize=9,
                      markerfacecolor=COLOR_PLANT, markeredgecolor=COLOR_BOUNDARY,
                      markeredgewidth=0.9, alpha=0.95,
                      label="Plant node (industrial estate footprint)"),
        mlines.Line2D([], [], color=COLOR_CORRIDOR, linewidth=6,
                      solid_capstyle="butt", alpha=0.70,
                      label="Logistics corridor"),
        mlines.Line2D([], [], linestyle="none", marker="s", markersize=9,
                      markerfacecolor=COLOR_PORT, markeredgecolor=COLOR_BOUNDARY,
                      markeredgewidth=0.9, alpha=0.95, label="Port"),
    ]
    leg = ax.legend(handles=legend_elements,
                    loc="lower left",
                    framealpha=0.96, fontsize=9,
                    edgecolor="#444444",
                    bbox_to_anchor=(0.01, 0.02),
                    title="Legend", title_fontsize=9.5,
                    borderpad=0.6, labelspacing=0.6)
    leg.get_title().set_fontweight("bold")
    leg.set_zorder(25)

    # ---- Source attribution: bottom of figure (outside map frame) ----
    # Explanatory text lives in the manuscript caption, not burned into
    # the image. The journal asks authors to keep text in artwork to a
    # minimum, and caption text stays editable at proof stage.

    # ---- Export ----
    out_path = out_dir / "figure_1_studyarea.png"
    plt.savefig(out_path, dpi=300, bbox_inches="tight",
                facecolor="white", edgecolor="none")
    plt.close()
    print(f"Figure 1 saved: {out_path}")
    print(f"   file size: {out_path.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
