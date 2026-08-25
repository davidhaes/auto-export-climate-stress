from __future__ import annotations

import sys

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.viz.maps import (
    add_basemap_safe, add_north_arrow, add_scalebar,
    add_source_attribution, base_axes, title_block,
)
from auto_export_climate.viz.palette import (
    BOUNDARY_COLOR, DIVERGING_DELTA, HIGHLIGHT_COLOR,
    NODE_TYPE_COLORS, SEQUENTIAL_HAZARD, custom_risk_cmap,
)

log = get_logger("maps")

BUYER_COORDS = {
    "PHL": (121.0, 14.6), "VNM": (106.0, 16.0), "SAU": (45.0, 24.0),
    "MEX": (-99.1, 19.4), "THA": (100.5, 13.7), "AUS": (133.0, -27.0),
}


def load_aois() -> dict[str, gpd.GeoDataFrame]:
    p = get_paths()
    out = {}
    for name in ["plant_cluster", "port_tanjung_priok", "port_patimban",
                 "corridor_priok", "corridor_patimban"]:
        f = p.data_aoi / f"{name}.geojson"
        if f.exists():
            out[name] = gpd.read_file(f).to_crs(3857)
    return out


def map_overview() -> None:
    p = get_paths()
    aois = load_aois()
    fig, ax = base_axes(figsize=(11, 8))
    aois["plant_cluster"].plot(ax=ax, facecolor=NODE_TYPE_COLORS["plant"], alpha=0.30,
                               edgecolor=BOUNDARY_COLOR, linewidth=0.8, label="Plant cluster")
    for c in ["corridor_priok", "corridor_patimban"]:
        if c in aois:
            aois[c].plot(ax=ax, facecolor=NODE_TYPE_COLORS["corridor"], alpha=0.45,
                         edgecolor="none")
    for c in ["port_tanjung_priok", "port_patimban"]:
        if c in aois:
            aois[c].plot(ax=ax, facecolor=NODE_TYPE_COLORS["port"], alpha=0.7,
                         edgecolor=BOUNDARY_COLOR, linewidth=0.6)
    add_basemap_safe(ax, crs=3857)
    title_block(ax, "Indonesian Automotive Export Corridor — Domestic AOI",
                "Plants (green), corridors (purple), ports (blue) | EPSG:3857")
    add_scalebar(ax)
    add_north_arrow(ax)
    add_source_attribution(ax, "Sources: GADM 4.1, Pelindo/KSOP, OSM derivative | Basemap: CartoDB Positron")
    # legend manual to keep it clean
    handles = [
        plt.Line2D([0], [0], marker="s", linestyle="", color=NODE_TYPE_COLORS["plant"],
                   markersize=10, alpha=0.6, label="Plant cluster"),
        plt.Line2D([0], [0], marker="s", linestyle="", color=NODE_TYPE_COLORS["corridor"],
                   markersize=10, alpha=0.6, label="Logistics corridor"),
        plt.Line2D([0], [0], marker="s", linestyle="", color=NODE_TYPE_COLORS["port"],
                   markersize=10, alpha=0.8, label="Port"),
    ]
    ax.legend(handles=handles, loc="upper right", frameon=True)
    out_path = p.maps / "overview_aoi_corridor.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    log.info(f"saved {out_path.name}")


def map_hazard_composite_baseline() -> None:
    p = get_paths()
    hz = pd.read_csv(p.data_processed / "hazard_scores.csv")
    base = hz[hz["scenario"] == "baseline"].groupby("node", as_index=False)["score"].max()
    aois = load_aois()
    fig, ax = base_axes(figsize=(11, 8))

    cmap = plt.get_cmap(SEQUENTIAL_HAZARD)
    # paint each AOI by its node's worst-of hazard score
    node_to_aoi = {
        "plant_kiic": "plant_cluster", "plant_mm2100": "plant_cluster",
        "corridor_priok": "corridor_priok", "corridor_patimban": "corridor_patimban",
        "port_tanjung_priok": "port_tanjung_priok", "port_patimban": "port_patimban",
    }
    plotted = set()
    for _, r in base.iterrows():
        layer = node_to_aoi.get(r["node"])
        if not layer or layer in plotted or layer not in aois:
            continue
        # for plant, average two nodes if both present
        score = float(r["score"])
        if layer == "plant_cluster":
            mask = base["node"].isin(["plant_kiic", "plant_mm2100"])
            if mask.any():
                score = float(base.loc[mask, "score"].max())
        aois[layer].plot(ax=ax, facecolor=cmap(min(score, 1.0)),
                         alpha=0.85, edgecolor=BOUNDARY_COLOR, linewidth=0.8)
        plotted.add(layer)

    add_basemap_safe(ax, crs=3857)
    title_block(ax, "Multi-Hazard Composite — Baseline (worst-of normalized score)",
                "Hazards combined: riverine + coastal flood, heat TXx, R95p | Score range 0–1 (Quantile shading)")
    add_scalebar(ax)
    add_north_arrow(ax)
    add_source_attribution(ax,
        "Hazard sources: WRI Aqueduct v2, NEX-GDDP-CMIP6, Climate Central")

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(0, 1))
    cbar = fig.colorbar(sm, ax=ax, fraction=0.03, pad=0.02)
    cbar.set_label("Hazard score (0 low → 1 critical)")
    out_path = p.maps / "hazard_composite_baseline.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    log.info(f"saved {out_path.name}")


def map_delta_mncri() -> None:
    p = get_paths()
    mn = pd.read_csv(p.data_processed / "mncri_by_corridor.csv")
    if mn.empty:
        log.warning("mncri_by_corridor.csv empty, skipping delta map")
        return
    base = mn[mn["scenario"] == "baseline"].set_index("corridor")["mn_cri"]
    fut = mn[(mn["scenario"] == "rcp85") & (mn["horizon"] == 2050)].set_index("corridor")["mn_cri"]
    delta = (fut - base).dropna()

    aois = load_aois()
    fig, ax = base_axes(figsize=(11, 8))
    cmap = plt.get_cmap(DIVERGING_DELTA)
    vmax = max(0.01, float(np.nanmax(np.abs(delta.values))))

    corridor_to_layers = {
        "Karawang_to_Priok": ["plant_cluster", "corridor_priok", "port_tanjung_priok"],
        "Karawang_to_Patimban": ["plant_cluster", "corridor_patimban", "port_patimban"],
    }
    drawn = set()
    for corr, d in delta.items():
        rgba = cmap(0.5 + 0.5 * (d / vmax))
        for layer in corridor_to_layers.get(corr, []):
            if layer in aois and layer not in drawn:
                aois[layer].plot(ax=ax, facecolor=rgba, alpha=0.85,
                                 edgecolor=BOUNDARY_COLOR, linewidth=0.8)
                drawn.add(layer)

    add_basemap_safe(ax, crs=3857)
    title_block(ax, "Change in MN-CRI: RCP 8.5 (2050) minus Baseline",
                "Diverging palette anchored at zero | Manual classification")
    add_scalebar(ax)
    add_north_arrow(ax)
    add_source_attribution(ax,
        "Computed from data/processed/mncri_by_corridor.csv | IPCC AR5 risk framing")

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(-vmax, vmax))
    cbar = fig.colorbar(sm, ax=ax, fraction=0.03, pad=0.02)
    cbar.set_label("Δ MN-CRI (unitless)")
    out_path = p.maps / "delta_mncri_rcp85_2050.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    log.info(f"saved {out_path.name}")


def map_bcr_priority() -> None:
    p = get_paths()
    bcr = pd.read_csv(p.data_processed / "adaptation_bcr_by_node.csv")
    bcr = bcr[bcr["discount_rate"] == 0.05].copy()
    aois = load_aois()
    fig, ax = base_axes(figsize=(11, 8))

    cmap = custom_risk_cmap()
    vmax = max(2.0, float(bcr["bcr"].max()) if not bcr.empty else 2.0)

    node_to_layer = {
        "port_tanjung_priok": "port_tanjung_priok",
        "port_patimban": "port_patimban",
        "plant_kiic": "plant_cluster", "plant_mm2100": "plant_cluster",
        "corridor_priok": "corridor_priok", "corridor_patimban": "corridor_patimban",
    }
    drawn = set()
    for _, r in bcr.iterrows():
        layer = node_to_layer.get(r["node"])
        if not layer or layer not in aois:
            continue
        if layer == "plant_cluster" and "plant_cluster" in drawn:
            continue
        v = float(r["bcr"])
        rgba = cmap(min(max(v / vmax, 0.0), 1.0))
        aois[layer].plot(ax=ax, facecolor=rgba, alpha=0.9,
                         edgecolor=BOUNDARY_COLOR, linewidth=0.8)
        drawn.add(layer)
        # label
        cent = aois[layer].geometry.iloc[0].centroid
        ax.annotate(f"BCR {v:.2f}", xy=(cent.x, cent.y), ha="center", va="center",
                    fontsize=8, color="white",
                    path_effects=[])

    add_basemap_safe(ax, crs=3857)
    title_block(ax, "Adaptation Benefit-Cost Ratio per Node",
                "Discount rate 5%, 25-year horizon, RCP 8.5 risk profile")
    add_scalebar(ax)
    add_north_arrow(ax)
    add_source_attribution(ax,
        "BCR computed from stress test losses + Hallegatte 2013 cost references")
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(0, vmax))
    cbar = fig.colorbar(sm, ax=ax, fraction=0.03, pad=0.02)
    cbar.set_label("BCR (>1 economically attractive)")
    out_path = p.maps / "bcr_map_priority.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    log.info(f"saved {out_path.name}")


def main() -> int:
    p = get_paths()
    p.maps.mkdir(parents=True, exist_ok=True)
    map_overview()
    map_hazard_composite_baseline()
    map_delta_mncri()
    map_bcr_priority()
    return 0


if __name__ == "__main__":
    sys.exit(main())
