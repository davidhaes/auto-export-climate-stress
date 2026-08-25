from __future__ import annotations

import sys
import time
from datetime import date

import pandas as pd
import requests
from tqdm import tqdm

from auto_export_climate.config import BUYER_ISO3
from auto_export_climate.io_utils.metadata import append_manifest, write_sidecar
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.io_utils.storage_guard import assert_under_cap
from auto_export_climate.logging_setup import get_logger

log = get_logger("trade")

API = "https://comtradeapi.un.org/public/v1/preview/C/M/HS"
HS_CODES = ["8703", "8704", "8708"]
YEARS = list(range(2015, 2026))

ISO3_TO_M49 = {
    "PHL": "608", "VNM": "704", "SAU": "682",
    "MEX": "484", "THA": "764", "AUS": "036",
    "EGY": "818",
}


def fetch_year(year: int, partner_m49: str, hs: str) -> pd.DataFrame:
    params = {
        "reporterCode": "360",  # Indonesia
        "partnerCode": partner_m49,
        "cmdCode": hs,
        "flowCode": "X",
        "period": ",".join([f"{year}{m:02d}" for m in range(1, 13)]),
        "freqCode": "M",
    }
    try:
        r = requests.get(API, params=params, timeout=60)
    except Exception as e:
        log.warning(f"network error year={year} partner={partner_m49} hs={hs}: {e}")
        return pd.DataFrame()
    if r.status_code != 200:
        log.warning(f"comtrade HTTP {r.status_code} year={year} partner={partner_m49} hs={hs}")
        return pd.DataFrame()
    payload = r.json()
    rows = payload.get("data", [])
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    keep = ["period", "reporterISO", "partnerISO", "cmdCode", "primaryValue", "netWgt", "qty"]
    df = df[[c for c in keep if c in df.columns]].copy()
    df.rename(columns={
        "period": "year_month",
        "primaryValue": "value_usd",
        "netWgt": "net_weight_kg",
        "qty": "quantity",
    }, inplace=True)
    df["hs_code"] = hs
    return df


def main() -> int:
    p = get_paths()
    out_dir = p.data_raw / "trade"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_csv = out_dir / "exports_id_to_buyers_monthly.csv"
    manifest = p.data_raw / "MANIFEST.md"

    if out_csv.exists():
        log.info("trade CSV cached, skip download")
    else:
        chunks = []
        total = len(BUYER_ISO3) * len(HS_CODES) * len(YEARS)
        with tqdm(total=total, desc="comtrade", leave=False) as bar:
            for iso3 in BUYER_ISO3:
                m49 = ISO3_TO_M49.get(iso3)
                if not m49:
                    log.warning(f"no M49 mapping for {iso3}, skipped")
                    bar.update(len(HS_CODES) * len(YEARS))
                    continue
                for hs in HS_CODES:
                    for year in YEARS:
                        df = fetch_year(year, m49, hs)
                        if not df.empty:
                            df["partner_iso3"] = iso3
                            chunks.append(df)
                        bar.update(1)
                        time.sleep(0.5)  # be polite to the public API
        if not chunks:
            log.error(
                "no trade data retrieved. Public preview API may be rate-limited. "
                "Re-run later or register for a Comtrade API key."
            )
            return 1
        df_all = pd.concat(chunks, ignore_index=True)
        df_all.to_csv(out_csv, index=False, encoding="utf-8")

    meta = {
        "dataset_name": "indonesia_automotive_exports_monthly",
        "source": "UN Comtrade public preview API",
        "source_url": "https://comtradeplus.un.org",
        "license": "UN Comtrade terms of use",
        "access_date": date.today().isoformat(),
        "spatial_resolution": "country-level",
        "temporal_coverage": "2015-01 to 2025-12 (subject to data availability)",
        "preprocessing_steps": (
            f"Reporter=Indonesia (360), partners={list(BUYER_ISO3)}, "
            f"HS in {HS_CODES}, flow=X (export), monthly frequency"
        ),
        "unit": "USD (value_usd), kg (net_weight_kg), units (quantity where reported)",
        "citation_apa": (
            "United Nations Statistics Division. (2025). UN Comtrade Database. "
            "https://comtradeplus.un.org"
        ),
        "citation_bibtex": (
            "@misc{uncomtrade,\n"
            "  author = {{United Nations Statistics Division}},\n"
            "  title = {UN Comtrade Database},\n"
            "  year = {2025},\n"
            "  url = {https://comtradeplus.un.org}\n"
            "}"
        ),
        "file_size_mb": 0.0,
        "crs": "n/a",
    }
    write_sidecar(out_csv, meta)
    append_manifest(manifest, {
        "file": str(out_csv.relative_to(p.root)),
        "dataset_name": meta["dataset_name"],
        "source": "UN Comtrade",
        "temporal_coverage": meta["temporal_coverage"],
        "spatial_resolution": meta["spatial_resolution"],
    })
    assert_under_cap("trade")
    log.info("trade data fetch complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
