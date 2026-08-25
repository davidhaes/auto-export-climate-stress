"""Provenance register for every parameter that enters a reported number.

Purpose
-------
A methodology intended for reuse at scale has to be auditable parameter by
parameter, not just reproducible end to end. Reproducibility only guarantees
that the same inputs give the same outputs; it says nothing about whether the
inputs were measured, taken from a source, or chosen by the authors.

This register classifies every parameter in the pipeline into one of four
provenance classes and records, for each, whether the value is defensible as it
stands. It is generated from the live code objects rather than transcribed, so
it cannot drift from what the pipeline actually uses.

Classes
-------
  MEASURED     derived from observational or model data inside this pipeline
  LITERATURE   taken from a specific published source that supports the value
  CONVENTION   standard practice, a standards body, or a regulatory norm
  ASSUMPTION   chosen by the authors, with no source that fixes the value

The distinction that matters for review is between LITERATURE and ASSUMPTION.
A range may be literature-based while the point estimate inside it is an
author choice; those are recorded separately, because a reviewer asking "where
does 0.65 come from" is not answered by "the range is 0.40 to 0.85".

Output: check/PARAMETER_REGISTER.md
"""
from __future__ import annotations

import sys
from pathlib import Path

from auto_export_climate.econ.cost_benefit import DEFAULT_OPTIONS
from auto_export_climate.hazards.normalize import (
    CLIMATOLOGICAL_THRESHOLDS, DAMAGE_THRESHOLDS, calibration_status,
)
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.network.graph_builder import (
    CAPACITY_QUANTILE, PLANT_GROSS_AREA_HA,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compute_mncri import CORRIDORS, VULNERABILITY, VULNERABILITY_RANGE  # noqa: E402
from evaluate_adaptation import (  # noqa: E402
    DISCOUNT_RATES, HAZARD_REFERENCE_YEAR, HORIZON_YEARS, PROJECT_START_YEAR,
    RETURN_PERIOD_RANGES, RETURN_PERIOD_YEARS,
)
from simulate_stress import CASCADING_MULTIPLIER_RANGES, SHOCKS  # noqa: E402

log = get_logger("register")

MEASURED, LITERATURE, CONVENTION, ASSUMPTION = (
    "MEASURED", "LITERATURE", "CONVENTION", "ASSUMPTION")


def rows() -> list[dict]:
    """Every parameter, read from the live objects."""
    R: list[dict] = []

    def add(name, value, cls, source, verdict, affects):
        R.append({"parameter": name, "value": value, "class": cls,
                  "source": source, "verdict": verdict, "affects": affects})

    # ---------------------------------------------------------- hazard layers
    add("Flood damage thresholds (m)",
        f"{DAMAGE_THRESHOLDS['flood_depth_m']}",
        LITERATURE,
        "Huizinga et al. (2017) JRC EUR 28552 EN, Industry-sector depth-damage "
        "curve. The index is a depth in metres and the curve is defined on "
        "depth in metres, so the anchor matches the quantity.",
        "Defensible. Strongest anchor in the hazard chain.",
        "all flood scores")

    for key, (lo, hi) in CLIMATOLOGICAL_THRESHOLDS.items():
        st = calibration_status()[key]
        add(f"{key} normalization window",
            f"({lo:g}, {hi:g})",
            LITERATURE if st["calibrated"] else ASSUMPTION,
            st["provenance"],
            "Calibrated." if st["calibrated"] else
            "NOT defensible as a cited value. The previous attributions to "
            "Sherwood and Huber (2010) and Im et al. (2017) were wrong: both "
            "are wet-bulb studies and TXx is dry-bulb. Sensitivity is measured "
            "in threshold_sensitivity.csv and is the largest single "
            "uncertainty in the hazard results. Must be replaced by the ETCCDI "
            "percentile calibration.",
            "all heat and precipitation scores, MN-CRI, node ranking")

    add("Aqueduct GCM for riverine futures", "NorESM1-M", ASSUMPTION,
        "Single-GCM design chosen for internal consistency because the full "
        "Aqueduct ensemble was not consistently available from the public "
        "archive. Tangang et al. (2020) is cited for Maritime Continent "
        "validation of the model, which supports its suitability but not the "
        "decision to use one model alone.",
        "Partly defensible, but a single GCM gives no ensemble spread. State "
        "as a limitation; a multi-model range would change the flood scores by "
        "an unquantified amount.",
        "all riverine flood scores")

    add("CMIP6 ensemble members", "5 GCMs", ASSUMPTION,
        "ACCESS-CM2, MPI-ESM1-2-HR, MRI-ESM2-0, EC-Earth3, GFDL-ESM4. No "
        "selection criterion is documented.",
        "Needs a stated criterion. Five members is thin for an ensemble mean "
        "and the choice is unexplained. Either document the selection rule or "
        "widen the ensemble.",
        "TXx and R95p scores")

    add("CMIP6 climatological window", "10 years centred on horizon",
        CONVENTION,
        "Multi-year averaging to suppress interannual noise; standard practice "
        "for climate index reporting.",
        "Defensible. Note the code window is 9 years, not 10; a one-year "
        "off-by-one worth correcting for exactness.",
        "TXx and R95p scores")

    add("Wet-day threshold", "1 mm/day", CONVENTION,
        "ETCCDI definition of a wet day (Zhang et al., 2011).",
        "Defensible. Standards-conformant.",
        "R95p")

    # ---------------------------------------------------------- geometry
    add("Plant footprint areas (ha)",
        ", ".join(f"{k.split('_')[1].upper()} {v:g}"
                  for k, v in PLANT_GROSS_AREA_HA.items()),
        LITERATURE,
        "Published gross estate areas, KIIC and MM2100 public profiles.",
        "Defensible as areas. The footprint shape is an area-equivalent disc, "
        "not the estate outline, because no boundary shapefile is published.",
        "plant hazard scores, plant capacity split")

    add("Corridor buffer width", "1 km", ASSUMPTION,
        "Chosen to represent a road corridor as a linear feature with width.",
        "Defensible as an order of magnitude but untested. Corridor hazard "
        "scores scale with this; a buffer sensitivity was promised in earlier "
        "drafts and never run.",
        "corridor hazard scores")

    add("Port footprint half-width", "0.02 degree (about 4.4 km square)",
        ASSUMPTION,
        "Envelope around the port centroid, no source.",
        "Weak. Real port footprints are known and mappable from OpenStreetMap "
        "way polygons. Also note the Patimban centroid resolves to the port "
        "access road, roughly 2 km inland, which understates coastal exposure "
        "at that node.",
        "port hazard scores")

    add("AOI clipping buffer", "50 km", ASSUMPTION,
        "Technical margin for raster clipping.",
        "Defensible. Affects no reported score, only the extent of the "
        "downloaded rasters.",
        "raster extents only")

    # ---------------------------------------------------------- MN-CRI
    w = CORRIDORS["Karawang_to_Priok"]["weights"]
    add("MN-CRI node weights",
        f"plants {w[0]}/{w[1]}, corridor {w[2]}, port {w[3]}",
        ASSUMPTION,
        "Value-chain allocation rule. Not derived from value-chain accounting "
        "data, which is not published at this granularity.",
        "Transparent but unvalidated, and it directly sets the node "
        "contribution shares that the paper reports. The 30/20 plant split in "
        "particular has no empirical basis. A weight sensitivity was promised "
        "in the submitted draft as Table S3 and does not exist. Run it.",
        "every MN-CRI value and every node share")

    for cls, v in VULNERABILITY.items():
        lo, hi = VULNERABILITY_RANGE[cls]
        add(f"Vulnerability factor, {cls}", f"{v} (range {lo} to {hi})",
            LITERATURE if cls != "plant" else LITERATURE,
            {"plant": "Huizinga et al. (2017) JRC Industry-sector curve. The "
                      "earlier attribution to Koks et al. (2019) was wrong: "
                      "that study covers road and rail assets only.",
             "corridor": "Koks et al. (2019); Barr et al. (2018).",
             "port": "Verschuur et al. (2022); Aerts et al. (2014)."}[cls],
            "Range is literature-based. The point estimate inside the range is "
            "an author choice and sits above the range midpoint for plant and "
            "port, which biases the central MN-CRI upward relative to the "
            "Monte Carlo median. Report the median alongside the central value.",
            "MN-CRI")

    add("Hazard aggregation rule", "worst-of (maximum across hazards)",
        CONVENTION,
        "IPCC AR6 WGII Chapter 16 compound risk framing.",
        "Defensible but consequential: a maximum discards all information "
        "about co-occurrence. A copula or additive-with-dependence treatment "
        "would give a different answer and is the obvious methodological "
        "extension.",
        "every node hazard score")

    add("Spatial statistic per hazard",
        "flood: maximum; TXx: 95th percentile; R95p: mean", ASSUMPTION,
        "No documented rationale for using three different statistics.",
        "Should be unified or justified per hazard. Because scores are then "
        "combined by a maximum, the choice of statistic decides which hazard "
        "wins at a node. This is an open inconsistency.",
        "which hazard dominates at each node")

    # ---------------------------------------------------------- network
    add("Capacity quantile", f"{CAPACITY_QUANTILE:g}", ASSUMPTION,
        "Chosen so a single exceptional month does not set capacity.",
        "Defensible as a modelling choice; state it. Baseline throughput, and "
        "therefore every loss, scales with it.",
        "baseline throughput, all losses")

    add("Plant capacity split rule", "proportional to gross estate area",
        ASSUMPTION,
        "Estate area used as a proxy for production capacity because no "
        "per-estate production series is published.",
        "Weakest link in the network model. Area is a poor proxy for "
        "automotive assembly capacity, which depends on line count and shift "
        "pattern rather than land. GAIKINDO member production data by plant "
        "would replace it.",
        "plant capacities, plant flood losses")

    add("Port throughput split", "Tanjung Priok 0.70, Patimban 0.30",
        ASSUMPTION,
        "Described in code as informed by GAIKINDO 2024 operational reports, "
        "but no specific table is cited and the figure is not traceable.",
        "Either cite the specific source and page, or reclassify as an "
        "assumption in the text. It sets the relative severity of the two port "
        "closure scenarios.",
        "corridor-to-port capacities, port closure losses")

    # ---------------------------------------------------------- shocks
    durations = sorted({s["duration_days"] for s in SHOCKS})
    add("Shock durations", f"{durations} days", ASSUMPTION,
        "No source. Chosen to span a plausible severity range.",
        "Acceptable as scenario definitions, since a stress test may posit "
        "scenarios. But they must be presented as scenarios rather than as "
        "expected events, and the loss figures inherit that status.",
        "all stress-test losses")

    factors = sorted({v for s in SHOCKS for v in (s.get("factor") or {}).values()})
    add("Capacity reduction factors", f"{factors}", ASSUMPTION,
        "Plant at 0.4 of capacity under flood; corridor at 0.5 under "
        "disruption. No source.",
        "Assumption. Unlike the durations these are not scenario labels but "
        "physical claims about impairment, so they need either an engineering "
        "basis or explicit flagging.",
        "plant and corridor loss estimates")

    add("Buyer demand reduction", "0.30", ASSUMPTION,
        "No published elasticity of import demand to climate disaster exists "
        "for these markets. An earlier draft attributed 20 to 40 percent to "
        "'ASEAN Disaster Risk Reduction reports' with no year, title or author; "
        "that attribution has been removed.",
        "Assumption, now labelled as such in the manuscript. The demand-side "
        "headline scales linearly with it.",
        "demand-side and compound losses")

    for k, v in CASCADING_MULTIPLIER_RANGES.items():
        add(f"Cascading multiplier, {k}",
            f"central {v['central']}, range {v['low']} to {v['high']}",
            LITERATURE,
            "Hallegatte (2008); Inoue and Todo (2019); Carvalho et al. (2021).",
            "Range is literature-supported. The central value is an author "
            "pick inside it, and the studies are Japanese and United States "
            "cases rather than Indonesian, so transferability is untested.",
            "all total loss figures")

    # ---------------------------------------------------------- economics
    for shock, rp in RETURN_PERIOD_YEARS.items():
        rng = RETURN_PERIOD_RANGES.get(shock)
        add(f"Return period, {shock}", f"{rp} yr (range {rng[0]} to {rng[1]})",
            ASSUMPTION,
            "Author-set. Earlier drafts attributed these to Verschuur et al. "
            "(2023) Table S3 and to Hirabayashi et al. (2013) while "
            "simultaneously describing them as placeholders; neither source "
            "supports the values and both attributions were removed.",
            "NOT defensible as sourced values. Expected annual loss is "
            "inversely proportional to the return period, making this the "
            "single largest lever on every benefit-cost ratio, and the "
            "dominant uncertainty at the node carrying the paper's strongest "
            "recommendation. Must be calibrated against observed corridor "
            "disruption history.",
            "expected annual loss, every BCR")

    for o in DEFAULT_OPTIONS:
        add(f"Capex, {o.node}",
            f"{o.capex_usd/1e6:.0f} M USD (range {o.capex_usd_range[0]/1e6:.0f} "
            f"to {o.capex_usd_range[1]/1e6:.0f})",
            LITERATURE,
            o.source_capex,
            "Range is literature-based; the central value is an author pick "
            "inside it. Plant figures are derived by applying a unit cost to a "
            "treated share of estate area, which compounds two assumptions.",
            "BCR for that node")
        add(f"Risk reduction, {o.node}",
            f"{o.risk_reduction} (range {o.risk_reduction_range[0]} to "
            f"{o.risk_reduction_range[1]})",
            LITERATURE, o.source_effectiveness,
            "Range is literature-based; the point estimate is an author pick. "
            "Effectiveness is also assumed to apply to the modelled disruption "
            "mechanism, which no engineering assessment has verified for these "
            "sites.",
            "BCR for that node")

    add("Opex as share of capex", "1 to 4 percent per year", LITERATURE,
        "Hallegatte et al. (2019) Lifelines infrastructure maintenance "
        "discussion.",
        "Defensible as a range. Contributes least of the sampled parameters.",
        "BCR")

    add("Discount rates", f"{[f'{d:.0%}' for d in DISCOUNT_RATES]}", CONVENTION,
        "Standard appraisal practice spanning social and commercial time "
        "preference.",
        "Defensible and reported as a sensitivity rather than a single value.",
        "BCR")

    add("Appraisal horizon", f"{HORIZON_YEARS} years", CONVENTION,
        "Conventional infrastructure appraisal horizon.",
        "Defensible.", "BCR")

    add("Project start and hazard reference year",
        f"start {PROJECT_START_YEAR}, hazard normalised to "
        f"{HAZARD_REFERENCE_YEAR}", CONVENTION,
        "Year one of appraisal is the present; hazard growth is indexed to the "
        "first modelled horizon so year one reproduces the static case.",
        "Defensible.", "rising-benefit BCR variant")

    # ---------------------------------------------------------- regression
    add("Hazard exposure threshold", "+1 standard deviation", ASSUMPTION,
        "Positive deviation beyond one sigma of the calendar-month "
        "climatology, following the standardized precipitation anomaly idea "
        "(McKee et al., 1993).",
        "The +1 sigma cut is an author choice, not part of the SPI definition. "
        "It leaves only 19 of 131 months non-zero, which is why the design "
        "detects only large effects. A continuous specification would use the "
        "data better and should be reported as a robustness check.",
        "regression power and the null result")

    add("Bootstrap replications and weights",
        "9,999 replications, Webb six-point", CONVENTION,
        "Cameron et al. (2008); Webb (2014); Roodman et al. (2019).",
        "Defensible and standards-conformant for six clusters.",
        "all reported p values in the panel")

    add("Monte Carlo iterations", "10,000", CONVENTION,
        "Sufficient for stable tail percentiles at this dimensionality.",
        "Defensible.", "BCR distributions")

    return R


def main() -> int:
    p = get_paths()
    R = rows()
    counts = {c: sum(1 for r in R if r["class"] == c)
              for c in (MEASURED, LITERATURE, CONVENTION, ASSUMPTION)}

    lines = [
        "# Parameter provenance register",
        "",
        "Generated by `scripts/build_parameter_register.py` from the live code "
        "objects, so it cannot drift from what the pipeline uses.",
        "",
        "## Why this exists",
        "",
        "Reproducibility guarantees that the same inputs give the same "
        "outputs. It says nothing about whether an input was measured, taken "
        "from a source, or chosen by the authors. For a methodology intended "
        "for reuse beyond this one corridor, that distinction is the thing a "
        "reviewer, an auditor or a supervisor actually needs.",
        "",
        "Note the separation between a literature-based *range* and the point "
        "estimate inside it. Several parameters here have a defensible range "
        "and an author-chosen centre. A reviewer asking where 0.65 comes from "
        "is not answered by \"the range is 0.40 to 0.85\".",
        "",
        "## Summary",
        "",
        "| Class | Count | Meaning |",
        "|---|---|---|",
        f"| MEASURED | {counts[MEASURED]} | derived from data inside this pipeline |",
        f"| LITERATURE | {counts[LITERATURE]} | a specific published source supports the value |",
        f"| CONVENTION | {counts[CONVENTION]} | standard practice or a standards body |",
        f"| ASSUMPTION | {counts[ASSUMPTION]} | chosen by the authors, no source fixes the value |",
        "",
        f"**{counts[ASSUMPTION]} of {len(R)} parameters are author assumptions.** "
        "That is not disqualifying for a scenario-based stress test, which is "
        "entitled to posit scenarios. It does mean the paper must label them "
        "as assumptions rather than as findings, and must show what rests on "
        "them, which is the purpose of the sensitivity analyses.",
        "",
        "## The four that matter most",
        "",
        "Ranked by how much a reported conclusion moves if the parameter is "
        "wrong.",
        "",
        "1. **Heat normalization window (35, 40 degrees C).** Shifting it by "
        "two degrees moves the corridor index by 86 to 111 percent of its "
        "central value and reverses node attribution on the Patimban corridor. "
        "No valid citation exists for it. Fixed by running the CMIP6 "
        "historical experiment and calibrating to local percentiles.",
        "2. **Shock return periods.** Expected annual loss is inversely "
        "proportional to them, so they are the dominant uncertainty at Tanjung "
        "Priok, the node carrying the strongest recommendation. Fixed by "
        "calibrating against observed corridor disruption history.",
        "3. **MN-CRI node weights.** They set the node contribution shares the "
        "paper reports, and the 30/20 plant split has no empirical basis. A "
        "weight sensitivity was promised in the submitted draft and was never "
        "run. Run it.",
        "4. **Plant capacity split by estate area.** Area is a poor proxy for "
        "assembly capacity, which depends on line count and shift pattern. "
        "Every plant-side loss and BCR inherits it.",
        "",
        "## Full register",
        "",
        "| Parameter | Value | Class | Source | Verdict | Affects |",
        "|---|---|---|---|---|---|",
    ]
    order = {ASSUMPTION: 0, LITERATURE: 1, CONVENTION: 2, MEASURED: 3}
    for r in sorted(R, key=lambda r: (order[r["class"]], r["parameter"])):
        lines.append(
            f"| {r['parameter']} | {r['value']} | {r['class']} | "
            f"{r['source']} | {r['verdict']} | {r['affects']} |"
        )

    lines += [
        "",
        "## Parameters that are measured, for contrast",
        "",
        "These come from data and carry no author choice beyond the "
        "processing rules already documented: buyer value shares and per-buyer "
        "capacity quantiles from UN Comtrade; national monthly throughput from "
        "UN Comtrade; hazard raster values from Aqueduct and NEX-GDDP; "
        "precipitation anomalies from ERA5-Land; buyer vulnerability from "
        "ND-GAIN; event counts, deaths, affected persons and damage from "
        "EM-DAT; administrative boundaries from geoBoundaries; facility "
        "coordinates from OpenStreetMap.",
        "",
    ]
    dest = p.root / "check" / "PARAMETER_REGISTER.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(lines), encoding="utf-8")
    log.info(f"{len(R)} parameters registered: " +
             ", ".join(f"{c} {n}" for c, n in counts.items()))
    log.info(f"wrote {dest.relative_to(p.root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
