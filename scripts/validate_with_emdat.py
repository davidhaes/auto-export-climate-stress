"""Validate model hazard scores against EM-DAT historical events.

Compares the spatial pattern of modeled hazard scores at corridor nodes against
observed flood, storm and mass-movement events from EM-DAT covering Indonesia
2015-2025, filtered to the study AOI by scripts/parse_emdat.py.

AOI membership is now decided at two tiers, `province` (Jawa Barat, DKI Jakarta,
Banten) and `corridor` (a kabupaten or city the route passes through). Events
that name Java only at island level are recorded but excluded, because that text
cannot be verified to include the corridor. The previous filter matched a bare
"Java" substring and admitted events from Central Java, East Java, Sulawesi,
Kalimantan, Papua and Sumatra.

Outputs:
  1. AOI event summary and per-year counts.
  2. Spearman rank correlation between modeled node score and events attributed
     to that node's area. Reported with its power stated; with six nodes it is
     exploratory and cannot confirm the model.
  3. Coastal and inland event counts, descriptive only, with no inference.
  4. Empirical return periods by severity tier, for comparison against the
     assumed return periods used in the cost-benefit module.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from scipy import stats

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compute_mncri import EXCLUDED_HAZARDS  # noqa: E402

log = get_logger("validate_emdat")

# Map AOI nodes to the broader region used in EM-DAT geocoding
NODE_TO_REGION = {
    "plant_kiic": "Jawa Barat",
    "plant_mm2100": "Jawa Barat",
    "corridor_priok": "Jawa Barat / DKI Jakarta",
    "corridor_patimban": "Jawa Barat",
    "port_tanjung_priok": "DKI Jakarta",
    "port_patimban": "Jawa Barat",
}


def compute_aoi_event_summary(emdat_aoi: pd.DataFrame) -> dict:
    """Aggregate AOI-relevant events into summary statistics."""
    flood_events = emdat_aoi[emdat_aoi["disaster_type"] == "Flood"].copy()
    n_flood = len(flood_events)
    years_observed = sorted(emdat_aoi["start_year"].unique().tolist())
    year_span = max(years_observed) - min(years_observed) + 1 if years_observed else 0

    summary = {
        "total_events_aoi": len(emdat_aoi),
        "flood_events_aoi": n_flood,
        "years_covered": years_observed,
        "year_span": year_span,
        "empirical_return_period_any": (
            year_span / max(len(emdat_aoi), 1) if year_span > 0 else None
        ),
        "empirical_return_period_flood": (
            year_span / max(n_flood, 1) if year_span > 0 and n_flood > 0 else None
        ),
        "total_deaths": int(emdat_aoi["total_deaths"].fillna(0).sum()),
        "total_affected": int(emdat_aoi["total_affected"].fillna(0).sum()),
        "total_damage_usd_thousand": (
            float(emdat_aoi["total_damage_usd_thousand"].fillna(0).sum())
            if "total_damage_usd_thousand" in emdat_aoi.columns else None
        ),
    }
    return summary

def stratify_by_severity(emdat_aoi: pd.DataFrame) -> dict:
    """Stratify events by severity tiers for cross-comparison with
    cost-benefit return period assumptions.

    Severity tiers follow conventions used in disaster risk literature:
      - Minor: events with measurable impact but limited disruption
      - Moderate: 10+ deaths OR 10,000+ affected OR USD 1M+ damage
      - Major: 50+ deaths OR 100,000+ affected OR USD 50M+ damage
      - Catastrophic: 100+ deaths OR 500,000+ affected OR USD 500M+ damage

    These thresholds approximate the severity range that would correspond
    to the modeled shock scenarios (e.g., port closure 30 days, plant
    flood with significant production halt).
    """
    df = emdat_aoi.copy()
    df["deaths"] = df["total_deaths"].fillna(0)
    df["affected"] = df["total_affected"].fillna(0)
    df["damage"] = df["total_damage_usd_thousand"].fillna(0)

    minor = df[(df["deaths"] < 10) & (df["affected"] < 10000) & (df["damage"] < 1000)]
    moderate = df[
        ((df["deaths"] >= 10) | (df["affected"] >= 10000) | (df["damage"] >= 1000))
        & (df["deaths"] < 50) & (df["affected"] < 100000) & (df["damage"] < 50000)
    ]
    major = df[
        ((df["deaths"] >= 50) | (df["affected"] >= 100000) | (df["damage"] >= 50000))
        & (df["deaths"] < 100) & (df["affected"] < 500000) & (df["damage"] < 500000)
    ]
    catastrophic = df[
        (df["deaths"] >= 100) | (df["affected"] >= 500000) | (df["damage"] >= 500000)
    ]

    year_span = 11  # 2015-2025
    return {
        "minor_count": len(minor),
        "minor_empirical_rp_yr": year_span / max(len(minor), 1),
        "moderate_count": len(moderate),
        "moderate_empirical_rp_yr": year_span / max(len(moderate), 1),
        "major_count": len(major),
        "major_empirical_rp_yr": year_span / max(len(major), 1),
        "catastrophic_count": len(catastrophic),
        "catastrophic_empirical_rp_yr": year_span / max(len(catastrophic), 1),
        "catastrophic_events": catastrophic[
            ["emdat_id", "event_date", "disaster_type", "location_text",
             "total_deaths", "total_affected", "total_damage_usd_thousand"]
        ].to_dict("records"),
    }


def filter_aoi_specific_mentions(emdat_aoi: pd.DataFrame) -> dict:
    """Filter events that specifically mention AOI locations.

    Distinguishes events that name Karawang, Bekasi, Jakarta Utara,
    Tanjung Priok, or industrial estates from broader regional events.
    """
    # Areas the corridor actually passes through. Bogor and Bandung were
    # previously included here on the grounds that they are "often co-mentioned"
    # and are the West Java capital; neither lies on the Karawang-Priok or
    # Karawang-Patimban route, and between them they supplied 19 of the 26
    # events in the resulting table. Removed. Purwakarta is added because it is
    # one of the four kabupaten in the study area and was missing.
    aoi_keywords = {
        "Karawang": "karawang",
        "Bekasi": "bekasi|cikarang",
        "Purwakarta": "purwakarta",
        "Subang": "subang|patimban",
        "Jakarta_Utara": "jakarta utara|north jakarta|jakarta uta|tanjung priok",
    }
    df = emdat_aoi.copy()
    df["location_lower"] = df["location_text"].fillna("").str.lower()

    matches = {}
    for area, pattern in aoi_keywords.items():
        mask = df["location_lower"].str.contains(pattern, regex=True, na=False)
        n = int(mask.sum())
        sub = df[mask].copy()
        # Areas with zero matches are reported rather than dropped. Silently
        # omitting them, as the previous version did, hid the fact that Subang
        # -- which contains Patimban port, the node this study concludes should
        # not receive adaptation investment -- has no named event at all.
        matches[area] = {
            "n_events": n,
            "empirical_rp_yr": (11 / n) if n > 0 else None,
            "deaths": int(sub["total_deaths"].fillna(0).sum()) if n else 0,
            "affected": int(sub["total_affected"].fillna(0).sum()) if n else 0,
            "event_dates": sub["event_date"].tolist(),
        }
    return matches


def event_counts_per_year(emdat_aoi: pd.DataFrame) -> pd.DataFrame:
    """Count AOI-relevant events per year, separated by disaster type."""
    counts = emdat_aoi.groupby(["start_year", "disaster_type"]).size().reset_index(
        name="event_count"
    )
    return counts


def compute_node_modeled_score(hazard_scores: pd.DataFrame) -> pd.DataFrame:
    """Worst-of hazard score per node across future scenarios and horizons.

    Hazards held out of the index by compute_mncri.EXCLUDED_HAZARDS are excluded
    here too, so that the score validated against EM-DAT is the same score the
    MN-CRI is built from.
    """
    future = hazard_scores[hazard_scores["scenario"].isin(["rcp45", "rcp85"])]
    future = future[~future["hazard"].isin(EXCLUDED_HAZARDS)]
    if future.empty:
        return pd.DataFrame()
    by_node = future.groupby("node")["score"].max().reset_index()
    by_node.rename(columns={"score": "modeled_hazard_score"}, inplace=True)
    by_node["region"] = by_node["node"].map(NODE_TO_REGION)
    return by_node


def coastal_vs_inland_descriptive(emdat_aoi: pd.DataFrame,
                                  modeled: pd.DataFrame) -> dict:
    """Tabulate coastal-type and riverine-type event counts alongside node scores.

    This is descriptive only, and the returned dictionary says so. The previous
    version returned the same four numbers under the name "consistency check"
    and the report concluded from them that "a positive relationship between
    coastal event count and port-node modeled hazard supports the model's
    coastal-vs-inland risk attribution". Four aggregate numbers cannot establish
    a relationship: there is one observation on each side of each comparison, no
    null hypothesis, and no degrees of freedom. The conclusion also did not
    follow from the numbers, which showed more riverine events alongside a
    higher plant score, a pattern equally consistent with any model or none.

    No inferential claim may be drawn from this function's output.
    """
    coastal_events = emdat_aoi[
        emdat_aoi["disaster_type"].isin(["Storm", "Flood"])
        & emdat_aoi["disaster_subtype"].str.contains("Coastal|Storm|Flash",
                                                     case=False, na=False)
    ]
    riverine_events = emdat_aoi[
        emdat_aoi["disaster_subtype"].str.contains("Riverine|General",
                                                   case=False, na=False)
    ]
    return {
        "inferential": False,
        "caveat": (
            "Descriptive counts only. EM-DAT does not geocode subtype to node, "
            "so these totals cannot be attributed to port versus inland "
            "footprints, and no relationship between them and the modeled "
            "scores is tested or implied."
        ),
        "coastal_event_count": len(coastal_events),
        "riverine_event_count": len(riverine_events),
        "port_modeled_avg": float(
            modeled[modeled["node"].str.startswith("port_")]
            ["modeled_hazard_score"].mean()
        ) if not modeled.empty else None,
        "plant_modeled_avg": float(
            modeled[modeled["node"].str.startswith("plant_")]
            ["modeled_hazard_score"].mean()
        ) if not modeled.empty else None,
    }


# Keyword used to attribute an EM-DAT event to a modeled node, for the rank
# correlation. Matched against the free-text Location field.
NODE_TO_LOCATION_PATTERN = {
    "plant_kiic": "karawang",
    "plant_mm2100": "bekasi|cikarang",
    "corridor_priok": "bekasi|cikarang|cikampek|jakarta",
    "corridor_patimban": "subang|purwakarta|cikampek",
    "port_tanjung_priok": "jakarta utara|north jakarta|jakarta uta|tanjung priok",
    "port_patimban": "subang|patimban",
}


def correlation_test(modeled: pd.DataFrame, emdat_aoi: pd.DataFrame) -> dict:
    """Spearman rank correlation between modeled node score and observed events.

    Methods section 3.6 states that this correlation is computed. It was not:
    the previous implementation imported scipy.stats, computed no statistic, and
    returned event totals plus the name of the top-ranked node. This is the
    missing computation.

    Observed side: the number of AOI events whose Location field names a place
    attributable to that node (see NODE_TO_LOCATION_PATTERN), and the total
    affected persons across those events.

    The test is reported with its power stated. With six nodes, several of them
    sharing keywords and at least one expected to score zero, Spearman's rho
    cannot reach significance at any conventional level for most attainable
    orderings. It is reported because the Methods section promises it and
    because a null result is informative about the granularity gap, not because
    it can confirm the model.
    """
    if modeled.empty or emdat_aoi.empty:
        return {"valid": False, "reason": "missing input data"}

    loc = emdat_aoi["location_text"].fillna("").str.lower()
    affected = emdat_aoi["total_affected"].fillna(0)

    rows = []
    for _, r in modeled.iterrows():
        pattern = NODE_TO_LOCATION_PATTERN.get(r["node"])
        if pattern is None:
            continue
        mask = loc.str.contains(pattern, regex=True, na=False)
        rows.append({
            "node": r["node"],
            "modeled_hazard_score": float(r["modeled_hazard_score"]),
            "observed_event_count": int(mask.sum()),
            "observed_affected": int(affected[mask].sum()),
        })
    obs = pd.DataFrame(rows)
    if len(obs) < 3:
        return {"valid": False, "reason": f"only {len(obs)} nodes attributable"}

    out: dict = {
        "valid": True,
        "n_nodes": len(obs),
        "per_node": obs.to_dict("records"),
        "power_note": (
            f"n = {len(obs)} nodes. Spearman's rho on six paired ranks cannot "
            f"reach p < 0.05 unless the ordering is near-perfect, and several "
            f"nodes share location keywords because EM-DAT geocodes to province "
            f"rather than to facility. Treat as exploratory; a non-significant "
            f"result here is a statement about EM-DAT granularity, not about "
            f"the model."
        ),
    }
    for label, col in (("event_count", "observed_event_count"),
                       ("affected", "observed_affected")):
        if obs[col].nunique() < 2:
            out[f"spearman_{label}"] = {
                "rho": None, "p_value": None,
                "note": f"{col} is constant across nodes; correlation undefined",
            }
            continue
        rho, pval = stats.spearmanr(obs["modeled_hazard_score"], obs[col])
        out[f"spearman_{label}"] = {
            "rho": float(rho),
            "p_value": float(pval),
            "significant_at_5pct": bool(pval < 0.05),
        }
    return out


def write_validation_report(summary: dict, year_counts: pd.DataFrame,
                            modeled: pd.DataFrame, consistency: dict,
                            corr: dict, severity_tiers: dict,
                            aoi_specific: dict, out_path: Path) -> None:
    lines = [
        "# Validation Against EM-DAT International Disaster Database",
        "",
        "This report compares model hazard scores at corridor nodes against "
        "observed disaster events from EM-DAT (CRED, UCLouvain) for "
        "Indonesia 2015-2025, filtered to events affecting the AOI region "
        "(Jawa Barat, DKI Jakarta or Banten at province level, or a kabupaten "
        "or city on the corridor route). Events naming Java only at island "
        "level are excluded: that text cannot be verified to include the "
        "study area. An earlier filter matched a bare \"Java\" substring and "
        "returned 78 events, of which 33 were from Central Java, East Java, "
        "Bali, Sulawesi, Kalimantan, Papua or Sumatra.",
        "",
        "## AOI-relevant event summary",
        "",
        f"- Total events in AOI region 2015-2025: **{summary['total_events_aoi']}**",
        f"- Flood events specifically: **{summary['flood_events_aoi']}**",
        f"- Years covered: {summary['years_covered']}",
        f"- Year span: {summary['year_span']} years",
        f"- Empirical return period (any disaster, AOI region): "
        f"**{summary['empirical_return_period_any']:.2f} years**",
        f"- Empirical return period (flood only): "
        f"**{summary['empirical_return_period_flood']:.2f} years**"
        if summary['empirical_return_period_flood'] else "",
        f"- Total deaths from AOI events: {summary['total_deaths']:,}",
        f"- Total affected: {summary['total_affected']:,}",
        f"- Total damage (USD thousands): "
        f"{summary['total_damage_usd_thousand']:,.0f}"
        if summary['total_damage_usd_thousand'] else "",
        "",
        "## Events per year by disaster type",
        "",
        "| Year | Disaster Type | Event Count |",
        "|---|---|---|",
    ]
    for _, r in year_counts.iterrows():
        lines.append(
            f"| {int(r['start_year'])} | {r['disaster_type']} | {int(r['event_count'])} |"
        )

    lines.extend([
        "",
        "## Modeled hazard score per node",
        "",
        "| Node | Region | Modeled hazard (worst-of across future scenarios) |",
        "|---|---|---|",
    ])
    for _, r in modeled.sort_values("modeled_hazard_score", ascending=False).iterrows():
        lines.append(
            f"| {r['node']} | {r['region']} | {r['modeled_hazard_score']:.3f} |"
        )

    lines.extend([
        "",
        "## Coastal and inland event counts (descriptive)",
        "",
        f"- Coastal-type events in AOI (storm + coastal/flash flood): "
        f"**{consistency['coastal_event_count']}**",
        f"- Riverine-type events in AOI: **{consistency['riverine_event_count']}**",
        f"- Port nodes mean modeled hazard: "
        f"**{consistency['port_modeled_avg']:.3f}**"
        if consistency['port_modeled_avg'] else "",
        f"- Plant nodes mean modeled hazard: "
        f"**{consistency['plant_modeled_avg']:.3f}**"
        if consistency['plant_modeled_avg'] else "",
        "",
        f"**No inference is drawn from these four numbers.** "
        f"{consistency['caveat']} An earlier version of this report concluded "
        f"from the same figures that a positive relationship between coastal "
        f"event count and port-node hazard supported the model's risk "
        f"attribution. That conclusion was not supportable: there is one "
        f"observation on each side of each comparison, so no relationship can "
        f"be estimated, and the counts in fact showed more riverine events "
        f"alongside the higher plant score.",
        "",
        "## Rank correlation between modeled hazard and observed events",
        "",
    ])
    if corr.get("valid"):
        lines.extend([
            "Events are attributed to a node when the EM-DAT Location field "
            "names a place associated with that node. Because EM-DAT geocodes "
            "to province rather than to facility, several nodes necessarily "
            "share keywords.",
            "",
            "| Node | Modeled hazard | Events naming node area | Total affected |",
            "|---|---|---|---|",
        ])
        for r in corr["per_node"]:
            lines.append(
                f"| {r['node']} | {r['modeled_hazard_score']:.3f} | "
                f"{r['observed_event_count']} | {r['observed_affected']:,} |"
            )
        lines.append("")
        for label in ("event_count", "affected"):
            s = corr.get(f"spearman_{label}", {})
            if s.get("rho") is None:
                lines.append(f"- Spearman versus {label}: {s.get('note', 'not computed')}")
            else:
                verdict = "significant" if s["significant_at_5pct"] else "not significant"
                lines.append(
                    f"- Spearman versus {label}: rho = {s['rho']:.3f}, "
                    f"p = {s['p_value']:.3f} ({verdict} at 5%)"
                )
        lines.extend(["", corr["power_note"]])
    else:
        lines.append(f"- Not computed: {corr.get('reason', 'unknown')}")

    lines.extend([
        "",
        "## Severity-stratified empirical return periods",
        "",
        "Events are stratified into severity tiers using thresholds derived "
        "from disaster impact literature. The major and catastrophic tiers "
        "approximate the severity range modeled in the supply chain stress "
        "test scenarios.",
        "",
        "| Severity tier | Threshold | Events | Empirical RP (yr) |",
        "|---|---|---|---|",
        f"| Minor | < 10 deaths, < 10k affected, < USD 1M | "
        f"{severity_tiers['minor_count']} | "
        f"{severity_tiers['minor_empirical_rp_yr']:.2f} |",
        f"| Moderate | 10+ deaths OR 10k+ affected OR USD 1M+ | "
        f"{severity_tiers['moderate_count']} | "
        f"{severity_tiers['moderate_empirical_rp_yr']:.2f} |",
        f"| Major | 50+ deaths OR 100k+ affected OR USD 50M+ | "
        f"{severity_tiers['major_count']} | "
        f"{severity_tiers['major_empirical_rp_yr']:.2f} |",
        f"| Catastrophic | 100+ deaths OR 500k+ affected OR USD 500M+ | "
        f"{severity_tiers['catastrophic_count']} | "
        f"{severity_tiers['catastrophic_empirical_rp_yr']:.2f} |",
        "",
        "Comparison with cost-benefit return period assumptions:",
        f"- Port closure 30 days assumed RP: 50 years (cost-benefit) versus "
        f"catastrophic AOI event empirical RP: "
        f"{severity_tiers['catastrophic_empirical_rp_yr']:.2f} years (EM-DAT)",
        f"- Plant flood assumed RP: 15 years (cost-benefit) versus major AOI "
        f"event empirical RP: "
        f"{severity_tiers['major_empirical_rp_yr']:.2f} years (EM-DAT)",
        "",
        "The cost-benefit return periods are conservative compared to the "
        "EM-DAT empirical frequencies for the broader AOI region. This is "
        "because the cost-benefit assumptions target shocks specifically "
        "disrupting the corridor (port closure, plant production halt), "
        "which is a stricter criterion than any major flood occurring "
        "somewhere in the AOI region. The discrepancy is documented as a "
        "limitation requiring per-node disruption history (not available "
        "at this study's scope) for finer calibration.",
        "",
        "## Events specifically mentioning AOI locations",
        "",
        "| AOI Area | Events | Empirical RP (yr) | Deaths | Affected |",
        "|---|---|---|---|---|",
    ])
    for area, stats in aoi_specific.items():
        rp = stats["empirical_rp_yr"]
        rp_txt = f"{rp:.2f}" if rp is not None else "no event recorded"
        lines.append(
            f"| {area} | {stats['n_events']} | "
            f"{rp_txt} | {stats['deaths']:,} | "
            f"{stats['affected']:,} |"
        )
    lines.extend([
        "",
        "Areas listed are the four kabupaten of the study area plus the "
        "Tanjung Priok port district. Bogor and Bandung appeared in earlier "
        "versions of this table and have been removed: both are in Jawa Barat "
        "but neither lies on the Karawang-Priok or Karawang-Patimban route, "
        "and between them they contributed 19 of the 26 events previously "
        "reported here. Areas with no named event are shown rather than "
        "omitted.",
    ])

    if severity_tiers["catastrophic_events"]:
        lines.extend([
            "",
            "## Catastrophic events in AOI 2015-2025",
            "",
            "Events with 100+ deaths, 500,000+ affected, or USD 500M+ damage.",
            "These represent the upper bound of disaster impact in the study "
            "region during the observation period.",
            "",
            "| Date | Type | Location | Deaths | Affected | Damage (USD'000) |",
            "|---|---|---|---|---|---|",
        ])
        for e in severity_tiers["catastrophic_events"]:
            _loc = (e.get("location_text") or "")
            # Full text, not truncated. Truncation previously cut these
            # entries at the first named province, which made a multi-province
            # event listing Jakarta and Bekasi read as a purely Sumatran one.
            loc_short = _loc
            damage = e.get("total_damage_usd_thousand")
            damage_str = f"{int(damage):,}" if damage and not pd.isna(damage) else "n/a"
            lines.append(
                f"| {e['event_date']} | {e['disaster_type']} | {loc_short} | "
                f"{int(e['total_deaths']) if pd.notna(e['total_deaths']) else 0} | "
                f"{int(e['total_affected']) if pd.notna(e['total_affected']) else 0:,} | "
                f"{damage_str} |"
            )

    lines.extend([
        "",
        "## Validation limitations",
        "",
        "EM-DAT records events at country level with province-level Admin "
        "Units when available, not at the kabupaten (district) level. "
        "The validation is therefore a regional consistency check rather "
        "than a node-by-node correspondence test. Per-node validation "
        "would require disaster databases with finer spatial granularity, "
        "which we identify as a limitation in the manuscript.",
        "",
        "## Source attribution",
        "",
        "All historical events are sourced from EM-DAT, the International "
        "Disaster Database maintained by the Centre for Research on the "
        "Epidemiology of Disasters (CRED) at UCLouvain, Brussels, Belgium. "
        "Per-event source verification at the EM-DAT entry level can be "
        "performed using the DisNo. identifier provided in the parsed "
        "CSV at data/raw/emdat/emdat_aoi_events.csv.",
        "",
    ])
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    p = get_paths()
    emdat_csv = p.data_raw / "emdat" / "emdat_aoi_events.csv"
    hazard_csv = p.data_processed / "hazard_scores.csv"

    if not emdat_csv.exists():
        log.error("EM-DAT AOI CSV missing, run parse_emdat.py first")
        return 1
    if not hazard_csv.exists():
        log.error("hazard scores missing, run assess_hazards.py first")
        return 1

    emdat_aoi = pd.read_csv(emdat_csv)
    hazard_scores = pd.read_csv(hazard_csv)
    log.info(f"loaded EM-DAT AOI events: {len(emdat_aoi)}")
    log.info(f"loaded hazard scores: {len(hazard_scores)}")

    summary = compute_aoi_event_summary(emdat_aoi)
    year_counts = event_counts_per_year(emdat_aoi)
    modeled = compute_node_modeled_score(hazard_scores)
    consistency = coastal_vs_inland_descriptive(emdat_aoi, modeled)
    severity_tiers = stratify_by_severity(emdat_aoi)
    aoi_specific = filter_aoi_specific_mentions(emdat_aoi)

    log.info("=== Severity tier analysis ===")
    log.info(f"  minor events: {severity_tiers['minor_count']} "
             f"(empirical RP: {severity_tiers['minor_empirical_rp_yr']:.2f} yr)")
    log.info(f"  moderate events: {severity_tiers['moderate_count']} "
             f"(empirical RP: {severity_tiers['moderate_empirical_rp_yr']:.2f} yr)")
    log.info(f"  major events: {severity_tiers['major_count']} "
             f"(empirical RP: {severity_tiers['major_empirical_rp_yr']:.2f} yr)")
    log.info(f"  catastrophic events: {severity_tiers['catastrophic_count']} "
             f"(empirical RP: {severity_tiers['catastrophic_empirical_rp_yr']:.2f} yr)")

    log.info("=== AOI-specific location mentions ===")
    for area, stats in aoi_specific.items():
        rp = stats['empirical_rp_yr']
        rp_txt = f"{rp:.2f} yr" if rp is not None else "no event recorded"
        log.info(f"  {area}: {stats['n_events']} events, "
                 f"empirical RP: {rp_txt}, "
                 f"total deaths: {stats['deaths']}, affected: {stats['affected']}")
    corr = correlation_test(modeled, emdat_aoi)

    log.info("=== AOI event summary ===")
    for k, v in summary.items():
        log.info(f"  {k}: {v}")

    log.info("=== Coastal and inland event counts (descriptive only) ===")
    log.info(f"  coastal-type events: {consistency['coastal_event_count']}")
    log.info(f"  riverine-type events: {consistency['riverine_event_count']}")
    if consistency['port_modeled_avg']:
        log.info(f"  port nodes mean hazard: {consistency['port_modeled_avg']:.3f}")
    if consistency['plant_modeled_avg']:
        log.info(f"  plant nodes mean hazard: {consistency['plant_modeled_avg']:.3f}")

    # save derived empirical return period for downstream use
    rp_df = pd.DataFrame([
        {"tier": "any_disaster_aoi",
         "empirical_rp_yr": summary["empirical_return_period_any"],
         "n_events": summary["total_events_aoi"],
         "year_span": summary["year_span"],
         "source": "EM-DAT (CRED/UCLouvain), AOI region 2015-2025"},
        {"tier": "flood_only_aoi",
         "empirical_rp_yr": summary["empirical_return_period_flood"],
         "n_events": summary["flood_events_aoi"],
         "year_span": summary["year_span"],
         "source": "EM-DAT (CRED/UCLouvain), AOI region 2015-2025"},
        {"tier": "minor_severity",
         "empirical_rp_yr": severity_tiers["minor_empirical_rp_yr"],
         "n_events": severity_tiers["minor_count"],
         "year_span": summary["year_span"],
         "source": "EM-DAT severity-stratified, AOI 2015-2025"},
        {"tier": "moderate_severity",
         "empirical_rp_yr": severity_tiers["moderate_empirical_rp_yr"],
         "n_events": severity_tiers["moderate_count"],
         "year_span": summary["year_span"],
         "source": "EM-DAT severity-stratified, AOI 2015-2025"},
        {"tier": "major_severity",
         "empirical_rp_yr": severity_tiers["major_empirical_rp_yr"],
         "n_events": severity_tiers["major_count"],
         "year_span": summary["year_span"],
         "source": "EM-DAT severity-stratified, AOI 2015-2025"},
        {"tier": "catastrophic_severity",
         "empirical_rp_yr": severity_tiers["catastrophic_empirical_rp_yr"],
         "n_events": severity_tiers["catastrophic_count"],
         "year_span": summary["year_span"],
         "source": "EM-DAT severity-stratified, AOI 2015-2025"},
    ])

    rp_path = p.data_processed / "empirical_return_periods.csv"
    rp_df.to_csv(rp_path, index=False, encoding="utf-8")
    log.info(f"empirical return periods written to {rp_path.name}")

    report_path = p.data_processed / "validation_report.md"
    write_validation_report(summary, year_counts, modeled, consistency,
                            corr, severity_tiers, aoi_specific, report_path)
    log.info(f"validation report written to {report_path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
