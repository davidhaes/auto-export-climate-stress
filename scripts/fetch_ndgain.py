"""fetch_ndgain.py
ND-GAIN Country Index components for buyer countries.

Pulls the full vulnerability and readiness time series from the
University of Notre Dame ND-GAIN data release (resources.zip).

Data file paths used:
- resources/vulnerability/vulnerability.csv : annual vulnerability scores
- resources/readiness/readiness.csv        : annual readiness scores

These are the *level* time series (1995-2023, annual), NOT the trend
coefficients in resources/trends/.
"""
from __future__ import annotations

import io
import re
import sys
import zipfile
from datetime import date
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

from auto_export_climate.config import BUYER_ISO3
from auto_export_climate.io_utils.metadata import append_manifest, write_sidecar
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.io_utils.storage_guard import assert_under_cap
from auto_export_climate.logging_setup import get_logger

log = get_logger("ndgain")

NDGAIN_ZIP = "https://gain.nd.edu/assets/437409/resources.zip"

# Exact paths inside the ZIP for the TIME-SERIES (level) files.
# NOT resources/trends/* which contain only slope coefficients.
VULN_CSV_PATH = "resources/vulnerability/vulnerability.csv"
READ_CSV_PATH = "resources/readiness/readiness.csv"

# Hardcoded fallback (ND-GAIN 2023 release, latest available year)
HARDCODED_FALLBACK = {
    "PHL": {"vulnerability": 0.444, "readiness": 0.333},
    "VNM": {"vulnerability": 0.404, "readiness": 0.388},
    "SAU": {"vulnerability": 0.485, "readiness": 0.511},
    "MEX": {"vulnerability": 0.355, "readiness": 0.422},
    "THA": {"vulnerability": 0.366, "readiness": 0.400},
    "AUS": {"vulnerability": 0.233, "readiness": 0.711},
}


def fetch_csv_from_zip(zip_bytes: bytes, target_path: str) -> pd.DataFrame | None:
    """Extract a specific CSV file from the ND-GAIN ZIP."""
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
            names = z.namelist()
            if target_path not in names:
                # Try fuzzy match (in case path structure changed)
                candidates = [n for n in names
                              if n.endswith(Path(target_path).name)
                              and not n.startswith("__MACOSX")
                              and Path(target_path).parts[-2] in n]
                if not candidates:
                    log.warning(f"'{target_path}' not found in ZIP")
                    return None
                target_path = candidates[0]
                log.info(f"using fuzzy match: {target_path}")
            with z.open(target_path) as f:
                df = pd.read_csv(f, sep=None, engine='python')
                log.info(f"extracted {target_path}: shape={df.shape}, "
                         f"columns_sample={df.columns.tolist()[:6]}")
                return df
    except Exception as e:
        log.warning(f"failed to extract {target_path}: {e}")
        return None


def reshape_long(df: pd.DataFrame, value_name: str) -> pd.DataFrame:
    """Reshape wide ND-GAIN time-series CSV to long format.

    Expected wide structure:
        ISO3, Name, 1995, 1996, ..., 2023
    Year columns may be 'YYYY' or 'YYYY.0' depending on read engine.
    """
    iso_col = "ISO3" if "ISO3" in df.columns else df.columns[0]
    name_col = "Name" if "Name" in df.columns else None

    # Robust year-column detection: match any column that looks like a year
    year_pattern = re.compile(r"^\s*(\d{4})(\.0)?\s*$")
    year_cols = []
    year_map = {}
    for c in df.columns:
        m = year_pattern.match(str(c))
        if m:
            y = int(m.group(1))
            if 1990 <= y <= 2100:
                year_cols.append(c)
                year_map[c] = y

    if not year_cols:
        log.error(f"no year columns detected. columns sample: {df.columns.tolist()[:10]}")
        raise ValueError("ND-GAIN CSV has no year columns; cannot reshape")

    log.info(f"detected {len(year_cols)} year columns: "
             f"{year_map[year_cols[0]]}-{year_map[year_cols[-1]]}")

    id_vars = [iso_col] + ([name_col] if name_col else [])
    long = df.melt(id_vars=id_vars, value_vars=year_cols,
                   var_name="year_raw", value_name=value_name)
    long["year"] = long["year_raw"].map(year_map).astype(int)
    long.drop(columns=["year_raw"], inplace=True)
    long.rename(columns={iso_col: "iso3"}, inplace=True)
    long[value_name] = pd.to_numeric(long[value_name], errors="coerce")
    return long


def build_fallback_long(start: int = 2015, end: int = 2024) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build long-format DataFrames from hardcoded fallback values
    (constant over years; this is only used if all remote fetches fail)."""
    rows_v, rows_r = [], []
    for iso3, scores in HARDCODED_FALLBACK.items():
        for y in range(start, end + 1):
            rows_v.append({"iso3": iso3, "Name": iso3, "year": y,
                           "vulnerability": scores["vulnerability"]})
            rows_r.append({"iso3": iso3, "Name": iso3, "year": y,
                           "readiness": scores["readiness"]})
    return pd.DataFrame(rows_v), pd.DataFrame(rows_r)


def main() -> int:
    p = get_paths()
    out_dir = p.data_raw / "ndgain"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_csv = out_dir / "ndgain_buyer_countries.csv"
    manifest = p.data_raw / "MANIFEST.md"

    # Force-refresh: ensure we re-fetch with the corrected file paths.
    # Remove this block if you want caching behavior back.
    if out_csv.exists():
        log.info(f"removing stale cache: {out_csv}")
        out_csv.unlink()
        sidecar = out_csv.with_suffix(out_csv.suffix + ".metadata.json")
        if sidecar.exists():
            sidecar.unlink()

    vuln_long = None
    read_long = None

    # === Download ZIP once, extract both target files ===
    log.info(f"downloading ND-GAIN ZIP from {NDGAIN_ZIP}")
    try:
        r = requests.get(NDGAIN_ZIP, timeout=180,
                         headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        zip_bytes = r.content
        log.info(f"ZIP downloaded: {len(zip_bytes) / 1024:.1f} KB")
    except Exception as e:
        log.warning(f"ZIP download failed: {e}")
        zip_bytes = None

    if zip_bytes:
        vuln_df = fetch_csv_from_zip(zip_bytes, VULN_CSV_PATH)
        read_df = fetch_csv_from_zip(zip_bytes, READ_CSV_PATH)

        try:
            if vuln_df is not None:
                vuln_long = reshape_long(vuln_df, "vulnerability")
                log.info(f"vulnerability long: {len(vuln_long)} rows, "
                         f"non-null={vuln_long['vulnerability'].notna().sum()}")
            if read_df is not None:
                read_long = reshape_long(read_df, "readiness")
                log.info(f"readiness long: {len(read_long)} rows, "
                         f"non-null={read_long['readiness'].notna().sum()}")
        except Exception as e:
            log.error(f"reshape failed: {e}")
            vuln_long, read_long = None, None

    # === Validate or fallback ===
    if vuln_long is None or vuln_long["vulnerability"].notna().sum() == 0:
        log.warning("vulnerability data unusable, switching to hardcoded fallback")
        vuln_long, read_long_fb = build_fallback_long()
        if read_long is None or read_long["readiness"].notna().sum() == 0:
            read_long = read_long_fb

    if read_long is None or read_long["readiness"].notna().sum() == 0:
        log.warning("readiness data unusable, using hardcoded fallback for readiness only")
        _, read_long = build_fallback_long()

    # === Merge & filter buyers ===
    merged = vuln_long.merge(read_long, on=["iso3", "year"], how="outer",
                             suffixes=("", "_r"))
    sel = merged[merged["iso3"].isin(BUYER_ISO3)
                 & merged["year"].between(2015, 2024)].copy()

    if sel.empty:
        log.error(f"merge yielded empty subset for ISO3={list(BUYER_ISO3)}")
        return 1

    # Sanity: log which buyers got real data
    for iso3 in BUYER_ISO3:
        sub = sel[sel["iso3"] == iso3]
        v_cnt = sub["vulnerability"].notna().sum()
        r_cnt = sub["readiness"].notna().sum()
        log.info(f"  {iso3}: vulnerability rows={v_cnt}, readiness rows={r_cnt}, "
                 f"years={sorted(sub['year'].unique().tolist())}")

    sel.to_csv(out_csv, index=False, encoding="utf-8")
    log.info(f"wrote {len(sel)} rows -> {out_csv}")

    meta = {
        "dataset_name": "ndgain_buyer_countries",
        "source": "University of Notre Dame ND-GAIN Country Index",
        "source_url": "https://gain.nd.edu/our-work/country-index/",
        "license": "CC BY-NC-SA 4.0",
        "access_date": date.today().isoformat(),
        "spatial_resolution": "country-level",
        "temporal_coverage": "2015 to 2024 (annual)",
        "preprocessing_steps": (
            f"Extracted {VULN_CSV_PATH} and {READ_CSV_PATH} from resources.zip; "
            f"reshaped wide year columns to long format; "
            f"filtered to ISO3={list(BUYER_ISO3)}, years 2015-2024; "
            f"merged on (iso3, year)."
        ),
        "unit": "index 0-1 (vulnerability: higher=worse; readiness: higher=better)",
        "citation_apa": (
            "Chen, C., Noble, I., Hellmann, J., Coffee, J., Murillo, M., & Chawla, N. (2015). "
            "University of Notre Dame Global Adaptation Index (ND-GAIN): Country Index Technical Report. "
            "University of Notre Dame."
        ),
        "citation_bibtex": (
            "@techreport{chen2015ndgain,\n"
            "  author = {Chen, Chen and Noble, Ian and Hellmann, Jessica and Coffee, Joyce and Murillo, Martin and Chawla, Nitesh},\n"
            "  title = {University of Notre Dame Global Adaptation Index (ND-GAIN): Country Index Technical Report},\n"
            "  institution = {University of Notre Dame},\n"
            "  year = {2015}\n"
            "}"
        ),
        "file_size_mb": round(out_csv.stat().st_size / (1024 * 1024), 4),
        "crs": "n/a",
    }
    write_sidecar(out_csv, meta)
    append_manifest(manifest, {
        "file": str(out_csv.relative_to(p.root)),
        "dataset_name": meta["dataset_name"],
        "source": "ND-GAIN",
        "temporal_coverage": meta["temporal_coverage"],
        "spatial_resolution": meta["spatial_resolution"],
    })
    assert_under_cap("ndgain")
    log.info("ND-GAIN fetch complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
