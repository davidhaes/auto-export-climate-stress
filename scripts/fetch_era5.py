from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import geopandas as gpd

from auto_export_climate.io_utils.cds_client import get_cds_client
from auto_export_climate.io_utils.metadata import append_manifest, write_sidecar
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.io_utils.storage_guard import assert_under_cap
from auto_export_climate.logging_setup import get_logger

log = get_logger("era5")

YEARS = [str(y) for y in range(2015, 2026)]
MONTHS = [f"{m:02d}" for m in range(1, 13)]

VARIABLES = [
    ("2m_temperature", "t2m"),
    ("total_precipitation", "tp"),
]


def aoi_bbox(aoi_path: Path, pad_deg: float = 0.5) -> tuple[float, float, float, float]:
    g = gpd.read_file(aoi_path)
    minx, miny, maxx, maxy = g.total_bounds
    # CDS expects [North, West, South, East]
    return (maxy + pad_deg, minx - pad_deg, miny - pad_deg, maxx + pad_deg)


def request_era5(client, var_long: str, year: str, area: tuple, dest: Path) -> None:
    if dest.exists():
        log.info(f"cached: {dest.name}")
        return
    log.info(f"requesting ERA5-Land {var_long} {year}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        client.retrieve(
            "reanalysis-era5-land-monthly-means",
            {
                "product_type": "monthly_averaged_reanalysis",
                "variable": var_long,
                "year": year,
                "month": MONTHS,
                "time": "00:00",
                "data_format": "netcdf",
                "download_format": "unarchived",
                "area": list(area),
            },
            str(dest),
        )
    except Exception as e:
        raise RuntimeError(
            f"ERA5 retrieval failed for {var_long} {year}: {e}. "
            "Check CDS_API_KEY validity and that you accepted the dataset license at "
            "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-monthly-means"
        ) from e


def build_meta(var_long: str, year: str, area: tuple) -> dict:
    return {
        "dataset_name": f"era5_land_{var_long}_{year}",
        "source": "Copernicus Climate Data Store, ERA5-Land monthly means",
        "source_url": "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-monthly-means",
        "license": "Copernicus License (free re-use with attribution)",
        "access_date": date.today().isoformat(),
        "spatial_resolution": "0.1 deg (~9 km)",
        "temporal_coverage": f"{year}-01 to {year}-12, monthly",
        "preprocessing_steps": f"Bounding box N/W/S/E={area}, no further processing",
        "unit": "K for t2m; m for total_precipitation (cumulative)",
        "citation_apa": (
            "Munoz-Sabater, J. (2019). ERA5-Land monthly averaged data from 1950 to present. "
            "Copernicus Climate Change Service (C3S) Climate Data Store (CDS). "
            "https://doi.org/10.24381/cds.68d2bb30"
        ),
        "citation_bibtex": (
            "@dataset{munozsabater2019era5land,\n"
            "  author = {Munoz-Sabater, Joaquin},\n"
            "  title = {ERA5-Land monthly averaged data from 1950 to present},\n"
            "  publisher = {Copernicus Climate Change Service (C3S) CDS},\n"
            "  year = {2019},\n"
            "  doi = {10.24381/cds.68d2bb30}\n"
            "}"
        ),
        "file_size_mb": 0.0,
        "crs": "EPSG:4326",
    }


def main() -> int:
    p = get_paths()
    aoi_path = p.data_aoi / "aoi_union_buffer50km.geojson"
    if not aoi_path.exists():
        log.error("AOI union missing, run prepare_aoi.py first")
        return 1
    area = aoi_bbox(aoi_path, pad_deg=0.5)
    log.info(f"ERA5 bbox N/W/S/E={area}")

    out_dir = p.data_raw / "era5_land"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = p.data_raw / "MANIFEST.md"

    client = get_cds_client()

    for var_long, _short in VARIABLES:
        for year in YEARS:
            dest = out_dir / f"{var_long}_{year}.nc"
            try:
                request_era5(client, var_long, year, area, dest)
            except Exception as e:
                log.error(str(e))
                continue
            if dest.exists():
                meta = build_meta(var_long, year, area)
                write_sidecar(dest, meta)
                append_manifest(manifest, {
                    "file": str(dest.relative_to(p.root)),
                    "dataset_name": meta["dataset_name"],
                    "source": "ERA5-Land",
                    "temporal_coverage": meta["temporal_coverage"],
                    "spatial_resolution": meta["spatial_resolution"],
                })
                assert_under_cap(f"era5:{var_long}:{year}")

    log.info("ERA5 fetch complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
