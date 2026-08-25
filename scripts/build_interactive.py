from __future__ import annotations

import sys

import geopandas as gpd
import pandas as pd

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.viz.interactive import (
    add_aoi_layer, assemble_html, base_map, plotly_div,
)
from auto_export_climate.viz.palette import NODE_TYPE_COLORS

log = get_logger("interactive")


def safe_load(path):
    return gpd.read_file(path).to_crs(4326) if path.exists() else None


def derive_export_at_risk(mn_cri: pd.DataFrame) -> pd.DataFrame:
    if mn_cri.empty:
        return pd.DataFrame()
    df = mn_cri.copy()
    df["value_at_risk_pct"] = df["mn_cri"].clip(0, 1) * 50.0
    df["year"] = df["horizon"].replace({0: 2025})
    return df.groupby(["scenario", "year"], as_index=False)["value_at_risk_pct"].mean()


def main() -> int:
    p = get_paths()

    # base map centered on Karawang area
    m = base_map(center=(-6.30, 107.30), zoom=9)

    # AOI layers
    pairs = [
        ("plant_cluster.geojson", "Plant cluster", NODE_TYPE_COLORS["plant"], 0.30),
        ("corridor_priok.geojson", "Corridor Priok", NODE_TYPE_COLORS["corridor"], 0.45),
        ("corridor_patimban.geojson", "Corridor Patimban", NODE_TYPE_COLORS["corridor"], 0.45),
        ("port_tanjung_priok.geojson", "Tanjung Priok", NODE_TYPE_COLORS["port"], 0.7),
        ("port_patimban.geojson", "Patimban", NODE_TYPE_COLORS["port"], 0.7),
    ]
    for fname, layer_name, color, op in pairs:
        gdf = safe_load(p.data_aoi / fname)
        if gdf is not None:
            add_aoi_layer(m, gdf, layer_name, color, op)

    import folium
    folium.LayerControl(collapsed=False, position="topleft").add_to(m)
    map_html = m.get_root().render()  # full HTML
    # fold the rendered HTML into a div so it embeds
    # we place it as an iframe-like body using srcdoc-free approach: directly inline
    # easier path: use _repr_html_() for embedding
    map_html_div = m.get_root().render()
    # extract body content for inlining
    inline = map_html_div
    if "<body" in inline and "</body>" in inline:
        inline = inline.split("<body", 1)[1].split(">", 1)[1]
        inline = inline.rsplit("</body>", 1)[0]

    mn = pd.read_csv(p.data_processed / "mncri_by_corridor.csv") \
        if (p.data_processed / "mncri_by_corridor.csv").exists() else pd.DataFrame()
    bcr = pd.read_csv(p.data_processed / "adaptation_bcr_by_node.csv") \
        if (p.data_processed / "adaptation_bcr_by_node.csv").exists() else pd.DataFrame()

    fan_df = derive_export_at_risk(mn)
    fan_div = plotly_div(fan_df, "fan")
    bcr_div = plotly_div(bcr, "bcr")

    out = p.interactive / "explorer.html"
    assemble_html(inline, fan_div, bcr_div, out)
    log.info(f"interactive HTML written -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
