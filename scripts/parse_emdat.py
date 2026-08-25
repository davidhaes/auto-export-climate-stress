"""Parse the EM-DAT Excel export and extract events relevant to the study AOI.

EM-DAT is the international disaster database maintained by CRED at
UCLouvain, Belgium. Public access via https://public.emdat.be requires
academic registration. The Excel export file is downloaded manually and
placed in data/raw/emdat/.

Filtering logic:
  - Country: Indonesia (ISO IDN)
  - Years: 2015 through 2025
  - Disaster types relevant to the corridor: Flood (all subtypes), Storm,
    Mass movement, Drought (for completeness even if not in main analysis)
  - Geographic relevance: events whose Admin Units include any of the
    provinces overlapping the AOI: Jawa Barat (West Java), DKI Jakarta,
    Banten. Events affecting "Java Island" generally are also flagged
    as potentially AOI-relevant.

The parsed output is a clean CSV with one row per event, plus a flag
for AOI relevance for use in validation.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

from auto_export_climate.io_utils.metadata import append_manifest, write_sidecar
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.io_utils.storage_guard import assert_under_cap
from auto_export_climate.logging_setup import get_logger

log = get_logger("emdat")

EMDAT_XLSX = "emdat_indonesia_2015_2025.xlsx"
EMDAT_SHEET = "EM-DAT Data"

# Provinces that overlap the study AOI (Karawang-Bekasi corridor and the
# Tanjung Priok and Patimban port areas). Matched against Admin Units and, as a
# fallback, against the free-text Location field.
#
# "Java Barat" and "Jawa Barat" both occur in the EM-DAT location field; the
# former is a typo present in the source data, kept here so those events are not
# lost.
AOI_PROVINCES = [
    "Jawa Barat",
    "Java Barat",
    "West Java",
    "DKI Jakarta",
    "Jakarta",
    "Banten",
]

# Provinces that are on Java but outside the study AOI. An event naming any of
# these and none of AOI_PROVINCES is not AOI-relevant.
#
# This list exists because the previous filter carried a bare "Java" substring
# keyword, matched case-insensitively against the free-text Location field. That
# rule admitted 33 of 78 events, essentially all of them from Central Java, East
# Java, Bali, Sulawesi, Kalimantan, Papua, and North and West Sumatra, on
# strings such as "Central Java, Aceh Provinces (north-western Sumatra)" and
# "Pesisir Selatan, Padang Pariaman districts (Sumatra province); ... Central
# Java". Two of those events were being reported in the "Catastrophic events in
# AOI" table. The bare keyword is removed.
NON_AOI_JAVA_PROVINCES = [
    "Central Java",
    "Jawa Tengah",
    "East Java",
    "Jawa Timur",
    "Yogyakarta",
    "Jogjakarta",
]

# Retained only for events that name Java at island level with no province at
# all. Such an event may or may not include the AOI, so it is recorded with its
# own match reason and can be excluded from strict counts downstream.
AOI_ISLAND_KEYWORDS = [
    "Java Island",
    "Pulau Jawa",
]

# Kabupaten and cities that the corridor actually passes through. An event
# naming one of these is AOI-relevant at corridor rather than province level.
# Bogor and Bandung are deliberately absent: both are in Jawa Barat but neither
# lies on the Karawang-Priok or Karawang-Patimban route.
AOI_CORRIDOR_AREAS = [
    "Karawang",
    "Bekasi",
    "Purwakarta",
    "Subang",
    "Tanjung Priok",
    "Priok",
    "Patimban",
    "Jakarta Utara",
    "North Jakarta",
    "Cikarang",
    "Cikampek",
]

# Disaster types of interest for corridor risk assessment
TARGET_DISASTER_TYPES = [
    "Flood",
    "Storm",
    "Mass movement (wet)",
    "Mass movement (dry)",
]


def parse_admin_units(s: str) -> list[str]:
    """Parse the JSON-encoded Admin Units field into a list of province names."""
    if pd.isna(s) or not s:
        return []
    try:
        parsed = json.loads(s)
        return [unit.get("adm1_name", "") for unit in parsed if isinstance(unit, dict)]
    except (json.JSONDecodeError, TypeError):
        return []


def is_aoi_relevant(row: pd.Series) -> tuple[bool, str, str]:
    """Classify an event's relevance to the study AOI.

    Returns (is_relevant, match_reason, tier) where tier is one of:

      corridor  the location names a kabupaten or city the corridor passes
                through. This is the tier that supports node-level statements.
      province  the location names Jawa Barat, DKI Jakarta or Banten. The event
                affects the study region but not necessarily the corridor.
      island    the location names Java at island level with no province given.
                Recorded for audit but NOT counted as AOI-relevant: island-level
                text cannot be verified to include the study area, and on
                inspection these events are Central or East Java.
      none      not AOI-relevant.

    An event naming only a non-AOI Java province (Central Java, East Java,
    Yogyakarta) is rejected even though the string "Java" appears in it. That
    case was the source of the previous filter's 42 percent contamination.
    """
    admin_provinces = parse_admin_units(row.get("Admin Units", ""))
    location_text = str(row.get("Location", "") or "")
    haystack = " | ".join([location_text, *admin_provinces]).lower()

    for area in AOI_CORRIDOR_AREAS:
        if area.lower() in haystack:
            return True, f"corridor_match: {area}", "corridor"

    for prov in AOI_PROVINCES:
        if any(prov.lower() in p.lower() for p in admin_provinces):
            return True, f"province_match: {prov}", "province"
        if prov.lower() in location_text.lower():
            return True, f"location_text_match: {prov}", "province"

    # Island-level mention. Recorded, but not counted: "Java Island" with no
    # province attached cannot be verified to include the corridor, and every
    # such event in the current extract resolves to Central or East Java on
    # inspection.
    if any(kw.lower() in haystack for kw in AOI_ISLAND_KEYWORDS):
        blockers = [p for p in NON_AOI_JAVA_PROVINCES if p.lower() in haystack]
        reason = (
            f"island_only_non_aoi_province: {blockers[0]}" if blockers
            else "island_only_unverifiable"
        )
        return False, reason, "island"

    return False, "no_match", "none"


def assemble_event_date(row: pd.Series) -> str:
    """Build ISO date string from Start Year/Month/Day columns."""
    y = row.get("Start Year")
    m = row.get("Start Month")
    d = row.get("Start Day")
    if pd.isna(y):
        return ""
    y_i = int(y)
    m_i = int(m) if pd.notna(m) else 1
    d_i = int(d) if pd.notna(d) else 1
    try:
        return f"{y_i:04d}-{m_i:02d}-{d_i:02d}"
    except (ValueError, TypeError):
        return f"{y_i:04d}"


def main() -> int:
    p = get_paths()
    src = p.data_raw / "emdat" / EMDAT_XLSX
    if not src.exists():
        log.error(
            f"EM-DAT file not found at {src}. Download from "
            "https://public.emdat.be and save with the expected filename."
        )
        return 1

    log.info(f"reading EM-DAT from {src}")
    df = pd.read_excel(src, sheet_name=EMDAT_SHEET)
    log.info(f"loaded {len(df)} total events from EM-DAT")

    # filter to relevant disaster types
    if "Disaster Type" in df.columns:
        before = len(df)
        df = df[df["Disaster Type"].isin(TARGET_DISASTER_TYPES)].copy()
        log.info(f"filtered by disaster type: {before} -> {len(df)} events")

    # filter to year range 2015-2025 (just in case extra years got included)
    if "Start Year" in df.columns:
        before = len(df)
        df = df[df["Start Year"].between(2015, 2025)].copy()
        log.info(f"filtered by year 2015-2025: {before} -> {len(df)} events")

    # assemble clean date and AOI relevance
    df["event_date"] = df.apply(assemble_event_date, axis=1)
    aoi_results = df.apply(is_aoi_relevant, axis=1)
    df["aoi_relevant"] = [r[0] for r in aoi_results]
    df["aoi_match_reason"] = [r[1] for r in aoi_results]
    df["aoi_tier"] = [r[2] for r in aoi_results]

    # produce a clean schema CSV for downstream use
    keep_cols = {
        "DisNo.": "emdat_id",
        "Disaster Type": "disaster_type",
        "Disaster Subtype": "disaster_subtype",
        "Event Name": "event_name",
        "Country": "country",
        "Location": "location_text",
        "Origin": "origin",
        "event_date": "event_date",
        "Start Year": "start_year",
        "Start Month": "start_month",
        "Start Day": "start_day",
        "End Year": "end_year",
        "End Month": "end_month",
        "End Day": "end_day",
        "Total Deaths": "total_deaths",
        "No. Affected": "no_affected",
        "No. Homeless": "no_homeless",
        "Total Affected": "total_affected",
        "Total Damage ('000 US$)": "total_damage_usd_thousand",
        "Total Damage, Adjusted ('000 US$)": "total_damage_adjusted_usd_thousand",
        "Latitude": "latitude",
        "Longitude": "longitude",
        "Admin Units": "admin_units_json",
        "aoi_relevant": "aoi_relevant",
        "aoi_match_reason": "aoi_match_reason",
        "aoi_tier": "aoi_tier",
    }
    keep_cols_present = {k: v for k, v in keep_cols.items() if k in df.columns}
    clean = df[list(keep_cols_present.keys())].rename(columns=keep_cols_present)

    out_csv = p.data_raw / "emdat" / "emdat_indonesia_clean.csv"
    clean.to_csv(out_csv, index=False, encoding="utf-8")
    log.info(f"clean event table: {len(clean)} rows -> {out_csv.name}")

    # also save AOI-only subset
    aoi_subset = clean[clean["aoi_relevant"]].copy()
    aoi_csv = p.data_raw / "emdat" / "emdat_aoi_events.csv"
    aoi_subset.to_csv(aoi_csv, index=False, encoding="utf-8")
    log.info(f"AOI-relevant subset: {len(aoi_subset)} rows -> {aoi_csv.name}")

    # summary by disaster type within AOI
    log.info("AOI-relevant events by tier:")
    for tier, count in aoi_subset["aoi_tier"].value_counts().items():
        log.info(f"  {tier}: {count}")
    n_rejected = int((~clean["aoi_relevant"]).sum())
    n_java_reject = int(
        clean["aoi_match_reason"].str.startswith("non_aoi_java_province").sum()
    )
    log.info(
        f"rejected {n_rejected} events, of which {n_java_reject} name a non-AOI "
        f"Java province only"
    )

    log.info("AOI-relevant events by disaster type:")
    for dtype, count in aoi_subset["disaster_type"].value_counts().items():
        log.info(f"  {dtype}: {count}")

    log.info("AOI-relevant events by year:")
    for year, count in aoi_subset["start_year"].value_counts().sort_index().items():
        log.info(f"  {int(year)}: {count}")

    # metadata sidecar
    manifest = p.data_raw / "MANIFEST.md"
    meta = {
        "dataset_name": "emdat_indonesia_2015_2025_aoi_filtered",
        "source": (
            "EM-DAT, The International Disaster Database (CRED, UCLouvain, "
            "Brussels, Belgium)"
        ),
        "source_url": "https://public.emdat.be",
        "license": (
            "EM-DAT public data license: free for research and educational "
            "use with attribution; commercial use requires separate license"
        ),
        "access_date": date.today().isoformat(),
        "spatial_resolution": "country-level with province-level Admin Units where reported",
        "temporal_coverage": "2015-01 to 2025-12, annual coverage",
        "preprocessing_steps": (
            f"Filtered EM-DAT to Indonesia (ISO IDN), Disaster Type in "
            f"{TARGET_DISASTER_TYPES}, Start Year 2015-2025. Tagged AOI "
            f"relevance based on Admin Units province match against "
            f"{AOI_PROVINCES} or broader Java Island keywords."
        ),
        "unit": "event count; deaths; affected persons; damage in '000 USD",
        "citation_apa": (
            "Centre for Research on the Epidemiology of Disasters (CRED). (2025). "
            "EM-DAT: The OFDA/CRED International Disaster Database. "
            "Universite catholique de Louvain (UCLouvain), Brussels, Belgium. "
            "Retrieved from https://www.emdat.be"
        ),
        "citation_bibtex": (
            "@misc{cred2025emdat,\n"
            "  author = {{Centre for Research on the Epidemiology of Disasters (CRED)}},\n"
            "  title  = {{EM-DAT: The International Disaster Database}},\n"
            "  year   = {2025},\n"
            "  publisher = {{Universite catholique de Louvain (UCLouvain), Brussels}},\n"
            "  url    = {https://www.emdat.be}\n"
            "}"
        ),
        "file_size_mb": round(aoi_csv.stat().st_size / (1024 * 1024), 4),
        "crs": "n/a",
    }
    write_sidecar(aoi_csv, meta)
    append_manifest(manifest, {
        "file": str(aoi_csv.relative_to(p.root)),
        "dataset_name": meta["dataset_name"],
        "source": "EM-DAT (CRED/UCLouvain)",
        "temporal_coverage": meta["temporal_coverage"],
        "spatial_resolution": meta["spatial_resolution"],
    })
    assert_under_cap("emdat")

    log.info("EM-DAT parsing complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
