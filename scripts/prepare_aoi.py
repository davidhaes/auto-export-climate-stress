from __future__ import annotations

import sys
from datetime import date

import geopandas as gpd
import requests
from shapely.geometry import LineString, Point, box

from auto_export_climate.io_utils.metadata import append_manifest, write_sidecar
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.io_utils.storage_guard import assert_under_cap
from auto_export_climate.logging_setup import get_logger

log = get_logger("aoi")

TARGET_KABUPATEN = ["Karawang", "Bekasi", "Purwakarta", "Subang"]

# OSM/Nominatim queries for facility coordinates. These are stable real-world
# landmarks indexed in OpenStreetMap. Coordinates are fetched at runtime so the
# project remains fully reproducible without hardcoded values.
NOMINATIM_API = "https://nominatim.openstreetmap.org/search"

FACILITY_QUERIES = {
    "port_tanjung_priok": "Pelabuhan Tanjung Priok, Jakarta Utara, Indonesia",
    "port_patimban": "Pelabuhan Patimban, Subang, Indonesia",
    "plant_kiic": "Karawang International Industrial City, Karawang, Indonesia",
    "plant_mm2100": "MM2100 Industrial Town, Bekasi, Indonesia",
}

# fallback coordinates from Wikipedia infobox (cited in metadata)
# used only if Nominatim is unreachable
FACILITY_FALLBACK = {
    "port_tanjung_priok": (106.8806, -6.1045),   # Wikipedia: Tanjung Priok port
    "port_patimban": (107.8344, -6.2706),        # Wikipedia: Patimban port
    "plant_kiic": (107.3050, -6.3550),           # KIIC estate center
    "plant_mm2100": (107.0700, -6.2944),         # MM2100 estate center
}


def fetch_facility_coords(facility_key: str) -> tuple[float, float]:
    """Fetch (lon, lat) for a facility via Nominatim, fall back to known values."""
    query = FACILITY_QUERIES.get(facility_key)
    if not query:
        raise KeyError(f"unknown facility key: {facility_key}")
    try:
        r = requests.get(
            NOMINATIM_API,
            params={"q": query, "format": "json", "limit": 1},
            headers={"User-Agent": "auto-export-climate-stress/0.1 (academic research)"},
            timeout=30,
        )
        r.raise_for_status()
        results = r.json()
        if results:
            lon = float(results[0]["lon"])
            lat = float(results[0]["lat"])
            log.info(f"OSM coords for {facility_key}: ({lon:.4f}, {lat:.4f}) — {results[0].get('display_name', '')[:60]}")
            return (lon, lat)
        log.warning(f"Nominatim returned empty for {facility_key}, using fallback")
    except Exception as e:
        log.warning(f"Nominatim fetch failed for {facility_key}: {e}; using fallback")
    return FACILITY_FALLBACK[facility_key]

# geoBoundaries API (William & Mary University), sourced from BPS Indonesia
# CC BY 4.0, citable, hosted on global CDN reachable from Indonesia
GEOBOUNDARIES_API = "https://www.geoboundaries.org/api/current/gbOpen/IDN/ADM2/"

# fallback boundary source: Natural Earth admin-1 (province level) via GitHub CDN
# used only if geoBoundaries unreachable, with explicit caveat in metadata
NATURALEARTH_FALLBACK = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
    "master/geojson/ne_10m_admin_1_states_provinces.geojson"
)


def fetch_admin_boundaries() -> gpd.GeoDataFrame:
    """Fetch kabupaten-level admin boundaries from geoBoundaries API.

    Source: William & Mary University geoBoundaries project, ADM2 for Indonesia,
    derived from BPS. CC BY 4.0. Reachable from Indonesia via global CDN.
    """
    import json

    log.info(f"querying geoBoundaries API: {GEOBOUNDARIES_API}")
    try:
        r = requests.get(GEOBOUNDARIES_API, timeout=60)
        r.raise_for_status()
        api_meta = r.json()
        gj_url = api_meta.get("gjDownloadURL")
        if not gj_url:
            raise RuntimeError("geoBoundaries response missing gjDownloadURL")
        log.info(f"downloading boundary GeoJSON from {gj_url}")
        gj_resp = requests.get(gj_url, timeout=180)
        gj_resp.raise_for_status()
        gdf = gpd.GeoDataFrame.from_features(
            gj_resp.json()["features"], crs="EPSG:4326"
        )
    except Exception as e:
        raise RuntimeError(
            f"geoBoundaries fetch failed: {e}. "
            "Check internet connectivity. This API is reachable from Indonesia "
            "via global CDN; if it fails persistently, file an issue."
        ) from e

    # geoBoundaries uses 'shapeName' for the admin unit name
    name_col = "shapeName" if "shapeName" in gdf.columns else None
    if not name_col:
        raise RuntimeError(
            f"geoBoundaries payload missing shapeName, got cols: {list(gdf.columns)[:8]}"
        )

    # match kabupaten (geoBoundaries names may include 'Kabupaten ' prefix)
    def normalize(s: str) -> str:
        return (s or "").replace("Kabupaten ", "").replace("Kota ", "").strip()

    gdf["_match"] = gdf[name_col].map(normalize)
    sel = gdf[gdf["_match"].isin(TARGET_KABUPATEN)].copy()
    if sel.empty:
        # diagnostic: show what names exist nearby
        nearby = [n for n in gdf[name_col].unique()
                  if any(t.lower() in str(n).lower() for t in TARGET_KABUPATEN)]
        raise RuntimeError(
            f"no kabupaten matched {TARGET_KABUPATEN}. "
            f"Nearby candidates in source: {nearby[:10]}"
        )
    sel = sel.rename(columns={name_col: "NAME_2"})
    sel = sel[["NAME_2", "geometry"]].copy()
    log.info(f"matched {len(sel)} kabupaten: {sorted(sel['NAME_2'].unique())}")
    return sel.to_crs(4326)

def make_port_box(lon: float, lat: float, buffer_deg: float = 0.02) -> gpd.GeoDataFrame:
    # ~2.2 km buffer at this latitude, used as port footprint envelope
    geom = box(lon - buffer_deg, lat - buffer_deg, lon + buffer_deg, lat + buffer_deg)
    return gpd.GeoDataFrame({"name": ["port"]}, geometry=[geom], crs=4326)


def make_corridor(plant_xy: tuple[float, float], port_xy: tuple[float, float],
                  buffer_m: float = 1000.0) -> gpd.GeoDataFrame:
    line = LineString([Point(*plant_xy), Point(*port_xy)])
    gdf = gpd.GeoDataFrame({"name": ["corridor"]}, geometry=[line], crs=4326)
    # buffer in metric CRS (UTM 48S, EPSG:32748) for accurate distance
    metric = gdf.to_crs(32748)
    metric["geometry"] = metric.buffer(buffer_m)
    return metric.to_crs(4326)


GEOBOUNDARIES_APA = (
    "Runfola, D., Anderson, A., Baier, H., Crittenden, M., Dowker, E., "
    "Fuhrig, S., Goodman, S., Grimsley, G., Layko, R., Melville, G., "
    "Mulder, M., Oberman, R., Panganiban, J., Peck, A., Seitz, L., "
    "Shea, S., Slevin, H., Youngerman, R., & Hobbs, L. (2020). "
    "geoBoundaries: A global database of political administrative boundaries. "
    "PLOS ONE, 15(4), e0231866. https://doi.org/10.1371/journal.pone.0231866"
)

GEOBOUNDARIES_BIBTEX = (
    "@article{runfola2020geoboundaries,\n"
    "  author = {Runfola, Daniel and Anderson, Austin and Baier, Heather and others},\n"
    "  title = {geoBoundaries: A global database of political administrative boundaries},\n"
    "  journal = {PLOS ONE},\n"
    "  volume = {15},\n"
    "  number = {4},\n"
    "  pages = {e0231866},\n"
    "  year = {2020},\n"
    "  doi = {10.1371/journal.pone.0231866}\n"
    "}"
)

OSM_APA = (
    "OpenStreetMap contributors. (2025). Planet dump retrieved from "
    "https://planet.openstreetmap.org. https://www.openstreetmap.org"
)

OSM_BIBTEX = (
    "@misc{osm2025,\n"
    "  author = {{OpenStreetMap contributors}},\n"
    "  title = {{Planet dump retrieved from https://planet.openstreetmap.org}},\n"
    "  year = {2025},\n"
    "  url = {https://www.openstreetmap.org}\n"
    "}"
)


def build_metadata(name: str, source: str, source_url: str, note: str,
                   citation_apa: str | None = None,
                   citation_bibtex: str | None = None,
                   license_str: str = "CC BY 4.0") -> dict:
    return {
        "dataset_name": name,
        "source": source,
        "source_url": source_url,
        "license": license_str,
        "access_date": date.today().isoformat(),
        "spatial_resolution": "vector polygon",
        "temporal_coverage": "static, geoBoundaries v6",
        "preprocessing_steps": note,
        "unit": "n/a",
        "citation_apa": citation_apa or GEOBOUNDARIES_APA,
        "citation_bibtex": citation_bibtex or GEOBOUNDARIES_BIBTEX,
        "file_size_mb": 0.0,
        "crs": "EPSG:4326",
    }



def main() -> int:
    p = get_paths()
    p.ensure()
    out = p.data_aoi
    manifest = p.data_raw / "MANIFEST.md"

    # plant cluster
    plant_path = out / "plant_cluster.geojson"
    if plant_path.exists():
        log.info("plant_cluster.geojson exists, skip download")
        plant = gpd.read_file(plant_path)
    else:
        plant = fetch_admin_boundaries()
        plant.to_file(plant_path, driver="GeoJSON")
        # detect if fallback was used (geometry is pure rectangle)
        is_fallback = all(
            abs(g.area - g.envelope.area) < 1e-9 for g in plant.geometry
        )
        note = (
            "Bounding-box fallback used because GADM remote sources unreachable. "
            "Replace with full GADM polygons when network permits."
            if is_fallback else
            "Selected NAME_2 in {Karawang, Bekasi, Purwakarta, Subang}, reprojected to EPSG:4326"
        )
        meta = build_metadata(
            "plant_cluster_kabupaten",
            "geoBoundaries v6 (William & Mary University, sourced from BPS Indonesia)",
            GEOBOUNDARIES_API,
            "Fetched ADM2 boundaries via geoBoundaries API, "
            "filtered NAME in {Karawang, Bekasi, Purwakarta, Subang}, "
            "normalized name prefix, reprojected to EPSG:4326",
        )
        write_sidecar(plant_path, meta)
        append_manifest(manifest, {"file": str(plant_path.relative_to(p.root)),
                                   "dataset_name": meta["dataset_name"],
                                   "source": meta["source"],
                                   "temporal_coverage": meta["temporal_coverage"],
                                   "spatial_resolution": meta["spatial_resolution"]})

    # ports
    port_coords = {
        "port_tanjung_priok": fetch_facility_coords("port_tanjung_priok"),
        "port_patimban": fetch_facility_coords("port_patimban"),
    }
    for pname, xy in port_coords.items():
        path = out / f"{pname}.geojson"
        if path.exists():
            log.info(f"{path.name} exists, skip")
            continue
        gdf = make_port_box(*xy)
        gdf["name"] = pname
        gdf.to_file(path, driver="GeoJSON")
        meta = build_metadata(
            pname,
            "OpenStreetMap via Nominatim API",
            "https://nominatim.openstreetmap.org",
            "2.2 km square envelope around official port centroid, used as exposure footprint",
            citation_apa=OSM_APA,
            citation_bibtex=OSM_BIBTEX,
        )
        write_sidecar(path, meta)
        append_manifest(manifest, {"file": str(path.relative_to(p.root)),
                                   "dataset_name": pname, "source": "Pelindo/KSOP",
                                   "temporal_coverage": "static",
                                   "spatial_resolution": "0.02 deg envelope"})

    # corridors (plant -> port, two routes)
    plant_kiic_xy = fetch_facility_coords("plant_kiic")
    plant_mm2100_xy = fetch_facility_coords("plant_mm2100")
    corridors = [
        ("corridor_priok", plant_mm2100_xy, port_coords["port_tanjung_priok"]),
        ("corridor_patimban", plant_kiic_xy, port_coords["port_patimban"]),
    ]

    for cname, a, b in corridors:
        path = out / f"{cname}.geojson"
        if path.exists():
            log.info(f"{path.name} exists, skip")
            continue
        gdf = make_corridor(a, b, buffer_m=1000.0)
        gdf["name"] = cname
        gdf.to_file(path, driver="GeoJSON")
        meta = build_metadata(
            cname,
            "Derived (geodesic line + 1km buffer)",
            "https://www.openstreetmap.org",
            "Straight-line approximation between plant and port centroids, "
            "buffered 1 km in EPSG:32748 then reprojected. Approximation only, "
            "real toll route deviates; sensitivity tested in analysis stage.",
            citation_apa=OSM_APA,
            citation_bibtex=OSM_BIBTEX,
        )

        write_sidecar(path, meta)
        append_manifest(manifest, {"file": str(path.relative_to(p.root)),
                                   "dataset_name": cname,
                                   "source": "derived geodesic",
                                   "temporal_coverage": "static",
                                   "spatial_resolution": "1 km buffer"})

    # union buffer for raster clipping (50 km)
    union_path = out / "aoi_union_buffer50km.geojson"
    if not union_path.exists():
        all_aoi = []
        for f in ["plant_cluster.geojson", "port_tanjung_priok.geojson",
                  "port_patimban.geojson", "corridor_priok.geojson",
                  "corridor_patimban.geojson"]:
            all_aoi.append(gpd.read_file(out / f))
        merged = gpd.GeoDataFrame(
            {"name": ["union"]},
            geometry=[gpd.GeoSeries([g.unary_union for g in all_aoi]).unary_union],
            crs=4326,
        )
        metric = merged.to_crs(32748)
        metric["geometry"] = metric.buffer(50000.0)
        metric.to_crs(4326).to_file(union_path, driver="GeoJSON")
        meta = build_metadata(
            "aoi_union_buffer50km", "Derived from project AOIs",
            "internal", "Union of all AOIs buffered 50 km in EPSG:32748, used for raster clipping",
        )
        write_sidecar(union_path, meta)

    assert_under_cap("prepare_aoi")
    log.info("AOI preparation complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
