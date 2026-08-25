"""Download WRI Aqueduct Floods v2 rasters for the study AOI.

Two layers: riverine and coastal flood depth at the 100-year return period.

Notes on data choices:
  Riverine future projections in this study use NorESM1-M from the CMIP5
  ISIMIP fast-track ensemble. This is a single-GCM design. The full Aqueduct
  v2 ensemble (5 GCMs) is not consistently available through the public S3
  archive used here; mixed GCM coverage would introduce a different bias than
  using one GCM consistently. NorESM1-M has been validated for the Maritime
  Continent region (Tangang et al., 2020) and is used in several published
  Aqueduct-based studies (Lincke & Hinkel, 2021).

  Riverine baseline uses the WATCH 1979-2010 forcing dataset, the only
  historical riverine layer that WRI publishes openly. The baseline-future
  forcing asymmetry is a known limitation of public Aqueduct usage.

  Coastal layer is a single product per scenario-year (not GCM-decomposed in
  Aqueduct v2). Sea-level rise comes from Kopp et al. (2014) probabilistic
  framework. Note the convention asymmetry: the baseline filename below is
  `..._nosub_...` (no subsidence) while the futures are `..._wtsub_...` (with
  subsidence). Land subsidence is therefore switched off on one side of a
  baseline-to-future comparison and on for the other, which matters most at
  Tanjung Priok, where subsidence dominates relative sea-level change.

  Neither asymmetry is repairable from this source, and neither may be read as
  a climate signal. See auto_export_climate.scenarios.baseline, which disables
  baseline-to-future differencing across the pipeline.

ARCHIVE STATUS (checked 2026-08-24)
-----------------------------------
The WRI public S3 path used below no longer serves these files. Every object
under `AqueductFloodTool/download/` returns 404, and an S3 prefix listing of
that path returns an empty result set, including for files that were
successfully downloaded from it earlier in this project.

Consequences:
  * This stage can no longer re-acquire the rasters. The copies already in
    data/raw/aqueduct/ are the only ones available to this project.
  * Those copies must therefore be deposited with the paper, not merely cited.
    A reader following the source URL will not be able to reproduce this stage.
  * If the rasters are needed again, obtain them from the current WRI Aqueduct
    distribution channel and update WRI_BASE accordingly.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import geopandas as gpd
import rasterio
import requests
from rasterio.mask import mask
from tqdm import tqdm

from auto_export_climate.io_utils.metadata import append_manifest, write_sidecar
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.io_utils.storage_guard import assert_under_cap
from auto_export_climate.logging_setup import get_logger

log = get_logger("aqueduct")

WRI_BASE = "https://wri-projects.s3.amazonaws.com/AqueductFloodTool/download/v2"

# Selected GCM for the riverine future, see module docstring for justification.
GCM = "00000NorESM1-M"

SCENARIO_CODES = {"rcp45": "rcp4p5", "rcp85": "rcp8p5"}
FUTURE_YEARS = [2030, 2050]


def riverine_url(scenario: str, year: int) -> tuple[str, str]:
    if scenario == "baseline":
        fname = "inunriver_historical_000000000WATCH_1980_rp00100.tif"
    else:
        fname = f"inunriver_{SCENARIO_CODES[scenario]}_{GCM}_{year}_rp00100.tif"
    return fname, f"{WRI_BASE}/{fname}"


def coastal_url(scenario: str, year: int) -> tuple[str, str]:
    if scenario == "baseline":
        fname = "inuncoast_historical_nosub_hist_rp0100_0.tif"
    else:
        fname = f"inuncoast_{SCENARIO_CODES[scenario]}_wtsub_{year}_rp0100_0.tif"
    return fname, f"{WRI_BASE}/{fname}"


def stream_download(url: str, dest: Path, max_attempts: int = 3) -> bool:
    """Download a global GeoTIFF to a local cache. Retries on transient errors."""
    import time

    if dest.exists():
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")

    for attempt in range(1, max_attempts + 1):
        try:
            with requests.get(url, stream=True, timeout=300) as r:
                if r.status_code == 404:
                    log.warning(f"HTTP 404 for {dest.name} (file does not exist)")
                    return False
                if r.status_code != 200:
                    log.warning(f"HTTP {r.status_code} attempt {attempt} for {dest.name}")
                    time.sleep(2 ** attempt)
                    continue
                total = int(r.headers.get("content-length", 0))
                bytes_received = 0
                with tmp.open("wb") as fh, tqdm(
                    total=total, unit="B", unit_scale=True, desc=dest.name, leave=False
                ) as bar:
                    for block in r.iter_content(chunk_size=1 << 20):
                        if block:
                            fh.write(block)
                            bytes_received += len(block)
                            bar.update(len(block))
                # verify size
                if total > 0 and bytes_received < total:
                    log.warning(
                        f"incomplete download attempt {attempt} for {dest.name}: "
                        f"got {bytes_received} of {total} bytes"
                    )
                    if tmp.exists():
                        tmp.unlink()
                    time.sleep(2 ** attempt)
                    continue
            tmp.replace(dest)
            return True
        except Exception as e:
            log.warning(f"download attempt {attempt} failed for {dest.name}: {e}")
            if tmp.exists():
                tmp.unlink()
            if attempt < max_attempts:
                time.sleep(2 ** attempt)

    log.error(f"all {max_attempts} attempts failed for {dest.name}")
    return False

def clip_to_aoi(src_tif: Path, aoi: gpd.GeoDataFrame, dst_tif: Path) -> bool:
    try:
        with rasterio.open(src_tif) as src:
            aoi_proj = aoi.to_crs(src.crs)
            out_image, out_transform = mask(
                src, aoi_proj.geometry, crop=True, nodata=src.nodata, filled=True
            )
            meta = src.meta.copy()
            meta.update({
                "height": out_image.shape[1],
                "width": out_image.shape[2],
                "transform": out_transform,
                "compress": "deflate",
                "predictor": 2,
                "tiled": True,
            })
            dst_tif.parent.mkdir(parents=True, exist_ok=True)
            with rasterio.open(dst_tif, "w", **meta) as dst:
                dst.write(out_image)
        return True
    except Exception as e:
        log.error(f"clip failed for {src_tif.name}: {e}")
        return False


def meta_riverine(scenario: str, year: int) -> dict:
    if scenario == "baseline":
        prep = (
            "Riverine flood depth (100-year return period), historical baseline "
            "from the WATCH 1979-2010 climate forcing dataset. Aqueduct v2 "
            "provides historical riverine only via WATCH forcing in its public "
            "archive (Ward et al. 2020 Section 3.2). Clipped to AOI union with "
            "50 km buffer."
        )
        forcing = "WATCH 1979-2010"
    else:
        prep = (
            f"Riverine flood depth (100-year return period) under {scenario} "
            f"at {year}, downscaled and bias-corrected from CMIP5/ISIMIP "
            f"fast-track NorESM1-M (Bjerknes Centre, Norway). Aqueduct v2 "
            f"hydrodynamic processing per Ward et al. (2020). NorESM1-M was "
            f"validated for the Maritime Continent in Tangang et al. (2020) "
            f"and adopted in Aqueduct-based studies including Lincke and "
            f"Hinkel (2021). Clipped to AOI union with 50 km buffer."
        )
        forcing = f"NorESM1-M {scenario} {year}"

    return {
        "dataset_name": f"aqueduct_riverine_{scenario}_{year}",
        "source": "WRI Aqueduct Floods v2",
        "source_url": "https://www.wri.org/aqueduct/data",
        "license": "CC BY 4.0",
        "access_date": date.today().isoformat(),
        "spatial_resolution": "30 arc-seconds (~1 km)",
        "temporal_coverage": f"scenario={scenario}, year={year}, RP=100yr",
        "preprocessing_steps": prep,
        "unit": "meters (flood depth)",
        "citation_apa": (
            "Ward, P. J., Winsemius, H. C., Kuzma, S., Bierkens, M. F. P., "
            "Bouwman, A., de Moel, H., Diaz Loaiza, A., Eilander, D., "
            "Englhardt, J., Erkens, G., Gebremedhin, E. T., Iceland, C., "
            "Kooi, H., Ligtvoet, W., Luo, T., Perrone, D., Reimann, L., "
            "Smith, J., van Beek, L. P. H., Triana, K., and Hutton, C. W. "
            "(2020). Aqueduct Floods Methodology. World Resources Institute "
            "Technical Note."
        ),
        "citation_bibtex": (
            "@techreport{ward2020aqueduct,\n"
            "  author = {Ward, Philip J. and Winsemius, Hessel C. and Kuzma, Samantha and others},\n"
            "  title  = {Aqueduct Floods Methodology},\n"
            "  institution = {World Resources Institute},\n"
            "  year   = {2020},\n"
            "  url    = {https://www.wri.org/research/aqueduct-floods-methodology}\n"
            "}"
        ),
        "file_size_mb": 0.0,
        "crs": "EPSG:4326",
        "forcing": forcing,
    }


def meta_coastal(scenario: str, year: int) -> dict:
    return {
        "dataset_name": f"aqueduct_coastal_{scenario}_{year}",
        "source": "WRI Aqueduct Floods v2",
        "source_url": "https://www.wri.org/aqueduct/data",
        "license": "CC BY 4.0",
        "access_date": date.today().isoformat(),
        "spatial_resolution": "30 arc-seconds (~1 km)",
        "temporal_coverage": f"scenario={scenario}, year={year}, RP=100yr",
        "preprocessing_steps": (
            "Coastal flood depth (100-year return period storm surge). Future "
            "scenarios include subsidence (wtsub); baseline uses no-subsidence "
            "convention per Aqueduct v2. Sea level rise drawn from Kopp et al. "
            "(2014) 95th percentile probabilistic SLR. Clipped to AOI union "
            "with 50 km buffer."
        ),
        "unit": "meters (flood depth)",
        "citation_apa": (
            "Ward, P. J., Winsemius, H. C., Kuzma, S., Bierkens, M. F. P., "
            "et al. (2020). Aqueduct Floods Methodology. World Resources "
            "Institute Technical Note. Coastal SLR per: Kopp, R. E., Horton, "
            "R. M., Little, C. M., Mitrovica, J. X., Oppenheimer, M., "
            "Rasmussen, D. J., Strauss, B. H., and Tebaldi, C. (2014). "
            "Probabilistic 21st and 22nd century sea-level projections at a "
            "global network of tide-gauge sites. Earth's Future, 2(8), "
            "383-406."
        ),
        "citation_bibtex": (
            "@techreport{ward2020aqueduct,\n"
            "  author = {Ward, Philip J. and others},\n"
            "  title  = {Aqueduct Floods Methodology},\n"
            "  institution = {World Resources Institute},\n"
            "  year   = {2020}\n"
            "}\n"
            "@article{kopp2014probabilistic,\n"
            "  author = {Kopp, Robert E. and Horton, Radley M. and Little, Christopher M. and Mitrovica, Jerry X. and Oppenheimer, Michael and Rasmussen, D. J. and Strauss, Benjamin H. and Tebaldi, Claudia},\n"
            "  title  = {Probabilistic 21st and 22nd century sea-level projections at a global network of tide-gauge sites},\n"
            "  journal= {Earth's Future},\n"
            "  volume = {2},\n"
            "  number = {8},\n"
            "  pages  = {383--406},\n"
            "  year   = {2014},\n"
            "  doi    = {10.1002/2014EF000239}\n"
            "}"
        ),
        "file_size_mb": 0.0,
        "crs": "EPSG:4326",
    }


def fetch_layer(kind: str, scenario: str, year: int, aoi: gpd.GeoDataFrame,
                cache_dir: Path, out_dir: Path) -> Path | None:
    if kind == "riverine":
        out_name = (f"riverine_baseline_rp100_aoi.tif" if scenario == "baseline"
                    else f"riverine_{scenario}_{year}_rp100_aoi.tif")
        fname, url = riverine_url(scenario, year)
    else:
        out_name = (f"coastal_baseline_rp100_aoi.tif" if scenario == "baseline"
                    else f"coastal_{scenario}_{year}_rp100_aoi.tif")
        fname, url = coastal_url(scenario, year)

    out_path = out_dir / out_name
    if out_path.exists():
        log.info(f"cached: {out_name}")
        return out_path

    global_tif = cache_dir / fname
    if not stream_download(url, global_tif):
        log.error(f"download failed for {fname}")
        return None
    if not clip_to_aoi(global_tif, aoi, out_path):
        return None
    return out_path


def main() -> int:
    p = get_paths()
    aoi_path = p.data_aoi / "aoi_union_buffer50km.geojson"
    if not aoi_path.exists():
        log.error("AOI union missing, run prepare_aoi.py first")
        return 1
    aoi = gpd.read_file(aoi_path)

    out_dir = p.data_raw / "aqueduct"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = p.data_raw / "MANIFEST.md"

    cache_dir = out_dir / "_global_cache"
    cache_dir.mkdir(exist_ok=True)

    targets = [("riverine", "baseline", 0), ("coastal", "baseline", 0)]
    for scn in ("rcp45", "rcp85"):
        for yr in FUTURE_YEARS:
            targets.append(("riverine", scn, yr))
            targets.append(("coastal", scn, yr))

    results = []
    for kind, scenario, year in targets:
        log.info(f"=== {kind} {scenario} {year} ===")
        result = fetch_layer(kind, scenario, year, aoi, cache_dir, out_dir)
        if not result:
            results.append((kind, scenario, year, "FAIL"))
            continue
        meta = meta_riverine(scenario, year) if kind == "riverine" else meta_coastal(scenario, year)
        write_sidecar(result, meta)
        append_manifest(manifest, {
            "file": str(result.relative_to(p.root)),
            "dataset_name": meta["dataset_name"],
            "source": meta["source"],
            "temporal_coverage": meta["temporal_coverage"],
            "spatial_resolution": meta["spatial_resolution"],
        })
        assert_under_cap(f"aqueduct:{kind}:{scenario}:{year}")
        results.append((kind, scenario, year, "OK"))

    log.info("=" * 56)
    log.info("Fetch summary")
    log.info("=" * 56)
    ok = sum(1 for _, _, _, s in results if s == "OK")
    log.info(f"  succeeded: {ok}/{len(results)}")
    for kind, scn, yr, status in results:
        if status != "OK":
            log.info(f"  FAILED: {kind} {scn} {yr}")
    cache_mb = sum(f.stat().st_size for f in cache_dir.glob("*.tif")) / 1024**2
    log.info(f"  cache size: {cache_mb:.0f} MB at {cache_dir.relative_to(p.root)}")
    log.info("  delete the cache folder after verifying outputs")
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
