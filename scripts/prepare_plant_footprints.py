"""Build separate hazard footprints for the two automotive industrial estates.

Why this exists
---------------
The first release of this pipeline assigned the same geometry, the union of
the Karawang, Bekasi, Purwakarta and Subang kabupaten polygons, to both the
`plant_kiic` and `plant_mm2100` nodes. Two consequences followed:

1. The two nodes were geometrically identical, so every hazard score, and
   therefore every node-level comparison between the two estates, was
   identical by construction rather than by measurement.
2. The shared polygon covers roughly 6,563 km2. Because the flood score is the
   maximum depth inside the footprint, both plant nodes inherited the deepest
   flood cell anywhere across four districts, which is not a property of either
   estate.

This script replaces that geometry with an estate-scale footprint per node.

Footprint construction
----------------------
Public estate boundary shapefiles are not distributed for either estate, so the
footprint is an area-equivalent disc centred on the estate centroid:

    r = sqrt(A / pi)

with A the published gross estate area. KIIC reports approximately 1,400 ha and
MM2100 approximately 805 ha, giving radii of 2.11 km and 1.60 km respectively.
The disc is constructed in EPSG:32748 (UTM 48S) so the radius is metric, then
reprojected to EPSG:4326.

This is an approximation of estate shape, not of estate size: the area is
correct to the published figure, the outline is not. It is a strictly better
representation than the four-kabupaten union it replaces, and the residual
shape error is documented as a limitation.

Centroids are resolved from OpenStreetMap via Nominatim, with the values
observed on 2026-08-24 pinned as the fallback so that a network outage cannot
silently change the study geometry.
"""
from __future__ import annotations

import sys
from datetime import date

import geopandas as gpd
import requests
from shapely.geometry import Point

from auto_export_climate.io_utils.metadata import write_sidecar
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

log = get_logger("plant_footprints")

NOMINATIM_API = "https://nominatim.openstreetmap.org/search"

ESTATES = {
    "plant_kiic": {
        "query": "Karawang International Industrial City, Karawang, Indonesia",
        # Nominatim result observed 2026-08-24
        "fallback_lonlat": (107.2730857, -6.3717599),
        "gross_area_ha": 1400.0,
        "label": "Karawang International Industrial City (KIIC)",
        "tenants": "Toyota Astra Motor, Daihatsu, Astra Honda Motor",
    },
    "plant_mm2100": {
        "query": "MM2100 Industrial Town, Bekasi, Indonesia",
        # Nominatim result observed 2026-08-24
        "fallback_lonlat": (107.1003540, -6.3193107),
        "gross_area_ha": 805.0,
        "label": "MM2100 Industrial Town",
        "tenants": "Suzuki, Isuzu, Hino, Mitsubishi Fuso",
    },
}

OSM_APA = (
    "OpenStreetMap contributors. (2025). Planet dump retrieved from "
    "https://planet.openstreetmap.org. https://www.openstreetmap.org"
)


def fetch_centroid(key: str) -> tuple[tuple[float, float], str]:
    """Return ((lon, lat), provenance) for an estate centroid."""
    spec = ESTATES[key]
    try:
        r = requests.get(
            NOMINATIM_API,
            params={"q": spec["query"], "format": "json", "limit": 1},
            headers={"User-Agent": "auto-export-climate-stress/0.1 (academic research)"},
            timeout=30,
        )
        r.raise_for_status()
        results = r.json()
        if results:
            lon, lat = float(results[0]["lon"]), float(results[0]["lat"])
            log.info(f"{key}: Nominatim ({lon:.6f}, {lat:.6f})")
            return (lon, lat), "OpenStreetMap Nominatim, queried at runtime"
    except Exception as e:
        log.warning(f"{key}: Nominatim unavailable ({e}), using pinned value")
    return spec["fallback_lonlat"], "pinned OpenStreetMap value observed 2026-08-24"


def area_equivalent_disc(lon: float, lat: float, gross_area_ha: float) -> gpd.GeoDataFrame:
    area_m2 = gross_area_ha * 10_000.0
    radius_m = (area_m2 / 3.141592653589793) ** 0.5
    gdf = gpd.GeoDataFrame({"name": ["estate"]}, geometry=[Point(lon, lat)], crs=4326)
    metric = gdf.to_crs(32748)
    metric["geometry"] = metric.buffer(radius_m)
    log.info(f"  disc radius {radius_m:.0f} m for {gross_area_ha:.0f} ha")
    return metric.to_crs(4326)


def main() -> int:
    p = get_paths()
    p.ensure()
    out_dir = p.data_aoi

    for key, spec in ESTATES.items():
        path = out_dir / f"{key}.geojson"
        (lon, lat), provenance = fetch_centroid(key)
        gdf = area_equivalent_disc(lon, lat, spec["gross_area_ha"])
        gdf["name"] = key
        gdf.to_file(path, driver="GeoJSON")

        check_km2 = float(gdf.to_crs(32748).area.iloc[0]) / 1e6
        log.info(f"  wrote {path.name}, area {check_km2:.2f} km2")

        write_sidecar(path, {
            "dataset_name": key,
            "source": "Derived: OpenStreetMap centroid + published gross estate area",
            "source_url": "https://nominatim.openstreetmap.org",
            "license": "ODbL 1.0 (OpenStreetMap)",
            "access_date": date.today().isoformat(),
            "spatial_resolution": "vector polygon",
            "temporal_coverage": "static",
            "preprocessing_steps": (
                f"{spec['label']}. Centroid ({lon:.6f}, {lat:.6f}) via {provenance}. "
                f"Area-equivalent disc of {spec['gross_area_ha']:.0f} ha "
                f"(r = sqrt(A/pi)) buffered in EPSG:32748, reprojected to EPSG:4326. "
                f"Approximates estate area exactly and estate outline only "
                f"approximately; no public estate boundary shapefile is distributed. "
                f"Tenants: {spec['tenants']}."
            ),
            "unit": "n/a",
            "citation_apa": OSM_APA,
            "citation_bibtex": (
                "@misc{osm2025,\n"
                "  author = {{OpenStreetMap contributors}},\n"
                "  title = {{Planet dump retrieved from https://planet.openstreetmap.org}},\n"
                "  year = {2025},\n"
                "  url = {https://www.openstreetmap.org}\n"
                "}"
            ),
            "file_size_mb": round(path.stat().st_size / 1e6, 6),
            "crs": "EPSG:4326",
        })

    log.info("plant footprints complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
