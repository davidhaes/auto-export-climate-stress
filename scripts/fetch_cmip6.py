from __future__ import annotations

import sys
import time
from datetime import date

import ee
import geopandas as gpd
import requests

from auto_export_climate.io_utils.gee_client import init_ee
from auto_export_climate.io_utils.metadata import append_manifest, write_sidecar
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.io_utils.storage_guard import assert_under_cap
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.scenarios.rcp_loader import SCENARIOS

log = get_logger("cmip6")

GCMS = ["ACCESS-CM2", "MPI-ESM1-2-HR", "MRI-ESM2-0", "EC-Earth3", "GFDL-ESM4"]
HORIZONS = [2030, 2040, 2050]
INDICES = ["TXx_annual", "R95p_annual"]
# jendela klimatologis, bukan satu tahun tunggal, supaya tidak rentan
# terhadap noise interanual antar horizon
CLIMATOLOGY_WINDOW_YEARS = 10

# CMIP6 historical reference period. Two things depend on this run.
#
# First, it supplies a baseline for TXx and R95p. Without it those hazards are
# unscored at baseline while the future horizons carry all four hazards, so a
# worst-of aggregation makes every baseline-to-future increase partly an
# artefact of hazards appearing in the comparison.
#
# Second, it calibrates the normalization thresholds. The placeholder heat
# window has no valid literature anchor, and its sensitivity is the largest
# single uncertainty in the hazard results. The ETCCDI convention is to anchor
# on the local historical distribution of the same index (Zhang et al., 2011),
# which requires exactly this raster.
#
# 1995-2014 is the CMIP6 historical reference period used by the NEX-GDDP
# collection and matches the wet-day percentile baseline already used for R95p.
HISTORICAL_START, HISTORICAL_END = 1995, 2015
HISTORICAL_SCENARIO = "historical"


def aoi_geom() -> ee.Geometry:
    p = get_paths()
    g = gpd.read_file(p.data_aoi / "aoi_union_buffer50km.geojson").to_crs(4326)
    geom = g.geometry.iloc[0]
    if geom.geom_type == "Polygon":
        coords = [list(c) for c in geom.exterior.coords]
    else:
        coords = [list(c) for c in geom.convex_hull.exterior.coords]
    return ee.Geometry.Polygon(coords)


def compute_txx_memory_optimized(scenario_ssp: str, year: int, geom: ee.Geometry) -> ee.Image:
    """TXx dihitung sebagai rata rata annual max selama jendela 10 tahun
    berpusat di `year`, per GCM, baru diensembel rata rata antar GCM.
    Memakai satu tahun tunggal (versi sebelumnya) didominasi noise
    interanual dan bisa menghasilkan tren yang tidak monoton secara
    tidak realistis antar horizon."""
    half = CLIMATOLOGY_WINDOW_YEARS // 2
    win_start, win_end = year - half, year + half

    annual_max_per_gcm = []
    for gcm in GCMS:
        yearly_maxima = []
        for yr in range(win_start, win_end):
            coll = (
                ee.ImageCollection("NASA/GDDP-CMIP6")
                .filterDate(f"{yr}-01-01", f"{yr + 1}-01-01")
                .filter(ee.Filter.eq("model", gcm))
                .filter(ee.Filter.eq("scenario", scenario_ssp))
                .select("tasmax")
            )
            yearly_maxima.append(coll.max())
        window_mean = ee.ImageCollection(yearly_maxima).mean().rename("tasmax")
        annual_max_per_gcm.append(window_mean)

    ensemble = ee.ImageCollection(annual_max_per_gcm).mean()
    txx = ensemble.subtract(273.15).rename("TXx_annual_C").clip(geom)
    return txx


WET_DAY_MM = 1.0  # ETCCDI wet-day definition: daily precipitation >= 1 mm


def compute_txx_historical(geom: ee.Geometry) -> ee.Image:
    """TXx over the CMIP6 historical reference period, ensemble mean."""
    per_gcm = []
    for gcm in GCMS:
        yearly = []
        for yr in range(HISTORICAL_START, HISTORICAL_END):
            coll = (
                ee.ImageCollection("NASA/GDDP-CMIP6")
                .filterDate(f"{yr}-01-01", f"{yr + 1}-01-01")
                .filter(ee.Filter.eq("model", gcm))
                .filter(ee.Filter.eq("scenario", HISTORICAL_SCENARIO))
                .select("tasmax")
            )
            yearly.append(coll.max())
        per_gcm.append(ee.ImageCollection(yearly).mean().rename("tasmax"))
    ensemble = ee.ImageCollection(per_gcm).mean()
    return ensemble.subtract(273.15).rename("TXx_annual_C").clip(geom)


def compute_r95p_historical(geom: ee.Geometry) -> ee.Image:
    """R95p over the CMIP6 historical reference period, ensemble mean.

    The wet-day 95th percentile is computed on the same period the index is
    then evaluated over, so the historical value is the reference against which
    the future horizons are read, not a self-referential zero.
    """
    per_gcm = []
    for gcm in GCMS:
        hist = (
            ee.ImageCollection("NASA/GDDP-CMIP6")
            .filterDate(f"{HISTORICAL_START}-01-01", f"{HISTORICAL_END}-01-01")
            .filter(ee.Filter.eq("model", gcm))
            .filter(ee.Filter.eq("scenario", HISTORICAL_SCENARIO))
            .select("pr")
            .map(lambda img: img.multiply(86400))
        )
        wet = hist.map(lambda img: img.updateMask(img.gte(WET_DAY_MM)))
        p95 = wet.reduce(ee.Reducer.percentile([95])).rename("pr")

        yearly = []
        for yr in range(HISTORICAL_START, HISTORICAL_END):
            annual = (
                ee.ImageCollection("NASA/GDDP-CMIP6")
                .filterDate(f"{yr}-01-01", f"{yr + 1}-01-01")
                .filter(ee.Filter.eq("model", gcm))
                .filter(ee.Filter.eq("scenario", HISTORICAL_SCENARIO))
                .select("pr")
                .map(lambda img: img.multiply(86400))
            )
            above = annual.map(lambda img: img.where(img.lt(p95), 0))
            yearly.append(above.sum())
        per_gcm.append(ee.ImageCollection(yearly).mean())
    return ee.ImageCollection(per_gcm).mean().rename("R95p_mm").clip(geom)


def compute_r95p_memory_optimized(scenario_ssp: str, year: int, geom: ee.Geometry) -> ee.Image:
    """R95p per GCM, averaged over a climatological window centred on `year`.

    Two corrections relative to the first release:

    1. Wet-day percentile. ETCCDI defines R95p as the annual total precipitation
       on days exceeding the 95th percentile of *wet-day* precipitation in the
       reference period, where a wet day is one with at least 1 mm. The previous
       implementation took the 95th percentile over all days including dry ones.
       In a monsoon climate the majority of days are dry, so the all-day p95 sits
       far below the wet-day p95, and the resulting index was inflated and not
       comparable with published R95p values.

    2. Climatological averaging. The previous implementation evaluated a single
       future year per horizon, so the result carried the full interannual
       variability of extreme precipitation. Across the 2030, 2040 and 2050
       horizons this produced swings of a factor of six with no monotone signal,
       which is noise rather than trend. TXx already used a multi-year window;
       R95p now uses the same window so the two indices are comparable.
    """
    half = CLIMATOLOGY_WINDOW_YEARS // 2
    win_start, win_end = year - half, year + half

    r95p_per_gcm = []

    for gcm in GCMS:
        # Historical wet-day 95th percentile for this GCM (1995-2014 reference)
        hist_coll = (
            ee.ImageCollection("NASA/GDDP-CMIP6")
            .filterDate("1995-01-01", "2015-01-01")
            .filter(ee.Filter.eq("model", gcm))
            .filter(ee.Filter.eq("scenario", "historical"))
            .select("pr")
            .map(lambda img: img.multiply(86400))
        )
        wet_hist = hist_coll.map(lambda img: img.updateMask(img.gte(WET_DAY_MM)))
        p95 = wet_hist.reduce(ee.Reducer.percentile([95])).rename("pr")

        yearly_r95p = []
        for yr in range(win_start, win_end):
            future_mm = (
                ee.ImageCollection("NASA/GDDP-CMIP6")
                .filterDate(f"{yr}-01-01", f"{yr + 1}-01-01")
                .filter(ee.Filter.eq("model", gcm))
                .filter(ee.Filter.eq("scenario", scenario_ssp))
                .select("pr")
                .map(lambda img: img.multiply(86400))
            )
            # keep only days above the wet-day p95; zero elsewhere so the annual
            # sum counts extreme-day precipitation alone
            above = future_mm.map(lambda img: img.where(img.lt(p95), 0))
            yearly_r95p.append(above.sum())

        r95p = ee.ImageCollection(yearly_r95p).mean().rename("R95p_mm")
        r95p_per_gcm.append(r95p)

    # Ensemble mean of 5 R95p images
    ensemble = ee.ImageCollection(r95p_per_gcm).mean()
    r95p_final = ensemble.rename("R95p_annual_mm").clip(geom)
    return r95p_final


def export_image_to_local(img: ee.Image, geom: ee.Geometry, dest_path) -> None:
    url = img.getDownloadURL({
        "scale": 25000,
        "region": geom,
        "format": "GEO_TIFF",
        "crs": "EPSG:4326",
    })
    log.info(f"downloading GEE tif -> {dest_path.name}")
    r = requests.get(url, timeout=1800)
    if r.status_code == 429:
        time.sleep(15)
        r = requests.get(url, timeout=1800)
    if r.status_code != 200:
        raise RuntimeError(f"GEE download failed HTTP {r.status_code}: {r.text[:200]}")
    dest_path.write_bytes(r.content)


def build_meta(index: str, scenario: str, year: int) -> dict:
    return {
        "dataset_name": f"cmip6_{index}_{scenario}_{year}",
        "source": "NASA NEX-GDDP-CMIP6 via GEE",
        "source_url": "https://developers.google.com/earth-engine/datasets/catalog/NASA_GDDP-CMIP6",
        "license": "Public domain (NASA), see dataset terms",
        "access_date": date.today().isoformat(),
        "spatial_resolution": "0.25 deg (~25 km)",
        "temporal_coverage": f"year={year}, scenario={scenario}",
        "preprocessing_steps": (
            f"Memory-optimized: per-GCM annual stats then ensemble mean over GCMs={GCMS}; "
            "TXx = annual max of daily tasmax (C); "
            "R95p = annual sum of precip exceeding 1995-2014 historical 95th pct"
        ),
        "unit": "deg C (TXx), mm (R95p)",
        "citation_apa": (
            "Thrasher, B., Wang, W., Michaelis, A., Melton, F., Lee, T., & Nemani, R. (2022). "
            "NASA Global Daily Downscaled Projections, CMIP6. "
            "Scientific Data, 9, 262. https://doi.org/10.1038/s41597-022-01393-4"
        ),
        "citation_bibtex": (
            "@article{thrasher2022nexgddp,\n"
            "  author = {Thrasher, Bridget and Wang, Weile and Michaelis, Andrew and Melton, Forrest and Lee, Tsengdar and Nemani, Ramakrishna},\n"
            "  title = {NASA Global Daily Downscaled Projections, CMIP6},\n"
            "  journal = {Scientific Data},\n"
            "  volume = {9},\n"
            "  pages = {262},\n"
            "  year = {2022},\n"
            "  doi = {10.1038/s41597-022-01393-4}\n"
            "}"
        ),
        "file_size_mb": 0.0,
        "crs": "EPSG:4326",
    }


def main() -> int:
    init_ee()
    p = get_paths()
    out_dir = p.data_raw / "cmip6"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = p.data_raw / "MANIFEST.md"
    geom = aoi_geom()

    # Historical reference period first: it unblocks the baseline and the
    # threshold calibration, and it is the run the analysis is waiting on.
    for index, fn in (("TXx_annual", compute_txx_historical),
                      ("R95p_annual", compute_r95p_historical)):
        dest = out_dir / f"{index}_historical.tif"
        if dest.exists():
            log.info(f"cached: {dest.name}")
            continue
        log.info(f"computing {index} historical "
                 f"{HISTORICAL_START}-{HISTORICAL_END - 1}")
        try:
            export_image_to_local(fn(geom), geom, dest)
        except Exception as e:
            log.error(f"failed {index} historical: {e}")
            continue
        meta = build_meta(index, "historical", HISTORICAL_START)
        meta["temporal_coverage"] = (
            f"CMIP6 historical experiment, {HISTORICAL_START}-"
            f"{HISTORICAL_END - 1} reference period"
        )
        write_sidecar(dest, meta)
        append_manifest(manifest, {
            "file": str(dest.relative_to(p.root)),
            "dataset_name": meta["dataset_name"],
            "source": "NEX-GDDP-CMIP6 historical",
            "temporal_coverage": meta["temporal_coverage"],
            "spatial_resolution": meta["spatial_resolution"],
        })
        assert_under_cap(f"cmip6:{index}:historical")

    for rcp_key, spec in SCENARIOS.items():
        ssp = spec.ssp_code
        for year in HORIZONS:
            for index in INDICES:
                dest = out_dir / f"{index}_{rcp_key}_{year}.tif"
                if dest.exists():
                    log.info(f"cached: {dest.name}")
                    continue
                log.info(f"computing {index} {rcp_key} {year}")
                try:
                    if index == "TXx_annual":
                        img = compute_txx_memory_optimized(ssp, year, geom)
                    else:
                        img = compute_r95p_memory_optimized(ssp, year, geom)
                    export_image_to_local(img, geom, dest)
                except Exception as e:
                    log.error(f"failed {index} {rcp_key} {year}: {e}")
                    time.sleep(2)
                    continue
                meta = build_meta(index, rcp_key, year)
                write_sidecar(dest, meta)
                append_manifest(manifest, {
                    "file": str(dest.relative_to(p.root)),
                    "dataset_name": meta["dataset_name"],
                    "source": "NEX-GDDP-CMIP6",
                    "temporal_coverage": meta["temporal_coverage"],
                    "spatial_resolution": meta["spatial_resolution"],
                })
                assert_under_cap(f"cmip6:{index}:{rcp_key}:{year}")

    log.info("CMIP6 fetch complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())