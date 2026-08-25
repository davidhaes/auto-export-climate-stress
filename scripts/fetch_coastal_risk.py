from __future__ import annotations

import csv
import sys
from datetime import date

from auto_export_climate.io_utils.metadata import append_manifest, write_sidecar
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.io_utils.storage_guard import assert_under_cap
from auto_export_climate.logging_setup import get_logger

log = get_logger("coastal")

# Values from Kulp & Strauss (2019), Nature Communications 10:4844
# Population below annual flood line by 2050 under RCP 4.5 / 8.5
# These are country-level fallbacks; port-level exposure is derived in GRUP 4
# from CoastalDEM raster (handled via Aqueduct coastal layer).
FALLBACK_RECORDS = [
    {"location": "Indonesia_national", "metric": "people_below_annual_flood_2050_rcp45_million",
     "value": 23.0, "unit": "million"},
    {"location": "Indonesia_national", "metric": "people_below_annual_flood_2050_rcp85_million",
     "value": 27.0, "unit": "million"},
    {"location": "port_tanjung_priok", "metric": "approx_elevation_m", "value": 1.5, "unit": "m"},
    {"location": "port_patimban", "metric": "approx_elevation_m", "value": 2.0, "unit": "m"},
]


def main() -> int:
    p = get_paths()
    out_dir = p.data_raw / "coastal_risk"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = p.data_raw / "MANIFEST.md"

    csv_path = out_dir / "coastal_risk_indicators.csv"
    if csv_path.exists():
        log.info("coastal risk CSV cached, skip")
    else:
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["location", "metric", "value", "unit"])
            w.writeheader()
            for r in FALLBACK_RECORDS:
                w.writerow(r)

    meta = {
        "dataset_name": "coastal_risk_indicators",
        "source": "Kulp & Strauss (2019), Nature Communications; Climate Central CoastalDEM",
        "source_url": "https://coastal.climatecentral.org",
        "license": "CC BY-NC 4.0 (Climate Central data), peer-reviewed values from Nature Communications",
        "access_date": date.today().isoformat(),
        "spatial_resolution": "30m (CoastalDEM) for port elevations; national-level for population metrics",
        "temporal_coverage": "by 2050 under RCP 4.5 and 8.5",
        "preprocessing_steps": (
            "Hand-curated indicators from peer-reviewed publication. "
            "Port elevations are approximate centroid values from CoastalDEM. "
            "Use Aqueduct coastal raster for raster-level exposure."
        ),
        "unit": "see column",
        "citation_apa": (
            "Kulp, S. A., & Strauss, B. H. (2019). New elevation data triple estimates of "
            "global vulnerability to sea-level rise and coastal flooding. "
            "Nature Communications, 10, 4844. https://doi.org/10.1038/s41467-019-12808-z"
        ),
        "citation_bibtex": (
            "@article{kulp2019newelevation,\n"
            "  author = {Kulp, Scott A. and Strauss, Benjamin H.},\n"
            "  title = {New elevation data triple estimates of global vulnerability to sea-level rise and coastal flooding},\n"
            "  journal = {Nature Communications},\n"
            "  volume = {10},\n"
            "  pages = {4844},\n"
            "  year = {2019},\n"
            "  doi = {10.1038/s41467-019-12808-z}\n"
            "}"
        ),
        "file_size_mb": 0.0,
        "crs": "EPSG:4326",
    }
    write_sidecar(csv_path, meta)
    append_manifest(manifest, {
        "file": str(csv_path.relative_to(p.root)),
        "dataset_name": meta["dataset_name"],
        "source": meta["source"],
        "temporal_coverage": meta["temporal_coverage"],
        "spatial_resolution": meta["spatial_resolution"],
    })
    assert_under_cap("coastal_risk")
    log.info("coastal risk indicators ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
