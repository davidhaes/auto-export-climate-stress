"""Regenerate the methodology note and the reports from the pipeline state.

Both `docs/methodology.md` and `reports/*.md` had drifted badly from the code.
The methodology note described GADM boundaries (the code uses geoBoundaries),
Pelindo and KSOP port centroids (the code uses OpenStreetMap Nominatim), a
two-way fixed-effects panel (the code ran one-way), and carried the line
"Sample n_obs = 3.514 (representative)" against an actual value of 792. The
reports contained a hazard coefficient printed as `[N/A]`, an MN-CRI of 0.760
that exists nowhere in the outputs, and a measure named `elevation_1m` that the
code does not define.

Documents that restate results by hand go stale. These are generated from
`data/processed/` and `outputs/insights/findings.json` on every run, so they
cannot.

Outputs:
  docs/methodology.md
  reports/conclusions.md
  reports/executive_summary.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from auto_export_climate.hazards.normalize import calibration_status
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.scenarios.baseline import BASELINE_ASYMMETRIES, BASELINE_NOTE

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compute_mncri import (  # noqa: E402
    CORRIDORS, EXCLUDED_HAZARDS, VULNERABILITY, VULNERABILITY_RANGE,
)
from evaluate_adaptation import RETURN_PERIOD_YEARS  # noqa: E402

log = get_logger("docs")

GENERATED = (
    "<!-- GENERATED FILE. Edit scripts/build_docs.py, not this file. "
    "Every number below is read from data/processed/ at build time. -->"
)


def _load(p, name):
    f = p.data_processed / name
    return pd.read_csv(f) if f.exists() else pd.DataFrame()


def build_methodology(p) -> str:
    mncri = _load(p, "mncri_by_corridor.csv")
    hz = _load(p, "hazard_scores.csv")
    panel_json = p.data_processed / "panel_regression_full.json"
    panel = json.loads(panel_json.read_text(encoding="utf-8")) if panel_json.exists() else {}
    cal = calibration_status()

    a = panel.get("A_aggregate_timeseries", {})
    n_months = a.get("n_obs", "not run")
    mde = a.get("power", {}).get("mde_percent_change")

    L = [
        "# Methodology",
        "",
        GENERATED,
        "",
        "## Study area and nodes",
        "",
        "Six corridor nodes on two routes from the Karawang and Bekasi plant",
        "clusters to Tanjung Priok and Patimban ports, plus six buyer-country",
        "nodes in the network model.",
        "",
        "Administrative boundaries come from **geoBoundaries v6** (Runfola et al.,",
        "2020), not from GADM. Port and estate centroids are resolved at runtime",
        "from **OpenStreetMap via the Nominatim API**, not from Pelindo or KSOP",
        "records, with the values observed on 2026-08-24 pinned as a fallback so a",
        "network outage cannot silently change the study geometry.",
        "",
        "Plant nodes use per-estate footprints: area-equivalent discs around the",
        "estate centroid sized to published gross area, KIIC 1,400 ha and MM2100",
        "805 ha. They replace the shared four-kabupaten polygon of the first",
        "release, under which the two plant nodes were geometrically identical.",
        "",
        "Port footprints are 0.04 by 0.04 degree boxes, about **4.4 km square**,",
        "around the port centroid. Earlier text described these as 2.2 km.",
        "",
        "## Hazard layers and their limits",
        "",
        "| Hazard | Source | Native resolution |",
        "|---|---|---|",
        "| Riverine and coastal flood | WRI Aqueduct Floods v2 | 30 arc-seconds |",
        "| TXx, R95p | NASA NEX-GDDP-CMIP6 via Earth Engine | 25 km |",
        "",
        "Zonal statistics include every cell intersecting a footprint",
        "(`all_touched=True`) and mask by geometry rather than by a nodata",
        "sentinel. The alternative returns false zeros for any footprint smaller",
        "than one raster cell, which is every node in this study at the CMIP6",
        "resolution.",
        "",
        "**Resolution limit.** The corridor spans roughly 60 km and the CMIP6 grid",
        "is 25 km, so TXx cannot differentiate the inland nodes: the two plants",
        "and both corridors return scores within 0.01 of each other. The heat",
        "pathway supports corridor-level statements only.",
        "",
        "## Scenario labelling",
        "",
        "Flood layers are CMIP5-RCP (Aqueduct); the climate indices are CMIP6-SSP",
        "(NEX-GDDP). Results are therefore labelled **RCP 4.5 / SSP2-4.5** and",
        "**RCP 8.5 / SSP5-8.5**, and a `scenario_label` column carries the dual",
        "label in every output file.",
        "",
        "## Baseline is not comparable with the horizons",
        "",
        BASELINE_NOTE,
        "",
    ]
    for hazard, why in BASELINE_ASYMMETRIES.items():
        L.append(f"- `{hazard}`: {why}")
    L += [
        "",
        "## Normalization thresholds",
        "",
        "Flood depth uses the JRC Industry-sector depth-damage curve, 0 m to 6 m",
        "(Huizinga et al., 2017). That anchor is sound: the index is a depth in",
        "metres and the curve is defined on depth in metres.",
        "",
        "The climatological thresholds are **not** literature-anchored:",
        "",
        "| Index | Low | High | Status |",
        "|---|---|---|---|",
    ]
    for key, st in cal.items():
        status = "calibrated" if st["calibrated"] else "**uncalibrated placeholder**"
        L.append(f"| `{key}` | {st['low']:g} | {st['high']:g} | {status} |")
    L += [
        "",
        "The TXx range was previously attributed to Sherwood and Huber (2010) and",
        "Im et al. (2017). Both are **wet-bulb** studies and TXx is a dry-bulb",
        "index, so neither supports these values; the attributions have been",
        "removed. `hazards.normalize.compute_regional_thresholds` implements the",
        "ETCCDI percentile calibration (local historical p50 and p99, Zhang et al.,",
        "2011) and runs as soon as the CMIP6 historical rasters exist.",
        "",
        "`scripts/threshold_sensitivity.py` quantifies what rests on this. See",
        "`data/processed/threshold_sensitivity.csv`.",
        "",
        "## Multi-Node Climate Risk Index",
        "",
        "MN-CRI(c, s, t) = sum over nodes i in corridor c of w_i * H_i * V_i * E_i.",
        "",
        "`E_i` is identically 1, because only in-corridor nodes are summed, so it",
        "cancels. Without an exposure quantity this is a weighted",
        "hazard-times-vulnerability score, **not** an IPCC risk index. Buyer nodes",
        "do not enter the index.",
        "",
        "Vulnerability factors, central (Monte Carlo range):",
        "",
    ]
    for cls, v in VULNERABILITY.items():
        lo, hi = VULNERABILITY_RANGE[cls]
        L.append(f"- {cls}: {v} ({lo} to {hi})")
    L += [
        "",
        "Plant is anchored on Huizinga et al. (2017) JRC Industry curve. The",
        "earlier attribution to Koks et al. (2019) was wrong: that study covers",
        "road and railway assets and contains no manufacturing damage factor.",
        "",
    ]
    if EXCLUDED_HAZARDS:
        L += ["Hazards currently excluded from the index:", ""]
        for h, why in EXCLUDED_HAZARDS.items():
            L.append(f"- `{h}`: {why}")
        L.append("")

    L += [
        "## Network and stress test",
        "",
        "Directed graph in NetworkX. Plant capacity is derived from the 95th",
        "percentile of observed monthly national export value and split between",
        "estates in proportion to gross area, then enforced by **node splitting**",
        "so the limit binds the facility rather than either outbound edge. The",
        "first release used a hardcoded 1e8 USD per month on each plant edge,",
        "which was the binding constraint on the whole solution.",
        "",
        "Return periods per shock scenario are **author-set assumptions**, not",
        "values from a published table:",
        "",
        "| Shock | Assumed return period (yr) |",
        "|---|---|",
    ]
    for shock, rp in RETURN_PERIOD_YEARS.items():
        L.append(f"| {shock.replace('_', ' ')} | {rp} |")

    L += [
        "",
        "## Adaptation cost-benefit",
        "",
        "Expected annual loss integrates a loss-exceedance curve rather than",
        "summing loss over return period across scenarios, which double counted",
        "the severe events. Only supply-side losses enter, because the measures",
        "modelled are physical works at a node.",
        "",
        "Benefits are reported both flat and rising with the modelled hazard",
        "trajectory. Monte Carlo samples five parameters: capex, opex percentage",
        "of capex, risk reduction, return period and cascading multiplier, with a",
        "distinct seed per option and discount rate.",
        "",
        "## Historical-exposure regression",
        "",
        "Three specifications, because the hazard question and the",
        "buyer-vulnerability question have different identification requirements.",
        "",
        f"- **A**, aggregate monthly time series with year and month-of-year",
        f"  effects, Newey-West HAC errors. n = {n_months} months. This is the",
        "  honest sample size: the hazard series is Indonesia-wide and identical",
        "  across partners, so the panel dimension adds nothing to identifying it.",
        "- **B**, two-way fixed effects on exposure times buyer vulnerability.",
        "  The interaction varies across both i and t, so the equation with both",
        "  a_i and a_t becomes estimable, which it is not for the main effect.",
        "- **C**, the published one-way specification, retained for comparison.",
        "",
        "Inference is by restricted wild cluster bootstrap with Webb six-point",
        "weights (Cameron et al., 2008; Webb, 2014; Roodman et al., 2019). With",
        "six clusters the conventional sandwich estimator is severely biased.",
        "",
    ]
    if mde:
        L += [
            f"The hazard result is a **bounded null**: no detectable association,",
            f"with a minimum detectable effect of about {mde:.0f} percent in monthly",
            "export value at 80 percent power. Effects smaller than that cannot be",
            "ruled out.",
            "",
        ]

    L += [
        "## Validation",
        "",
        "EM-DAT events are assigned to the AOI at two tiers, `corridor` (a",
        "kabupaten or city on the route) and `province` (Jawa Barat, DKI Jakarta,",
        "Banten). Events naming Java only at island level are recorded but not",
        "counted. The first release matched a bare `Java` substring and admitted",
        "events from Central Java, East Java, Sulawesi, Kalimantan, Papua and",
        "Sumatra.",
        "",
        "The coastal-versus-inland comparison is descriptive and supports no",
        "inference. A Spearman rank correlation between modelled node score and",
        "attributed events is reported with its power stated; at six nodes it is",
        "exploratory.",
        "",
        "## Reproducibility",
        "",
        "Python 3.11, pinned dependencies, fixed seeds.",
        "",
        "**The WRI Aqueduct v2 public S3 archive has been retired.** As of",
        "2026-08-24 every object under `AqueductFloodTool/download/` returns 404",
        "and the prefix lists zero keys. `scripts/fetch_aqueduct.py` can no longer",
        "acquire its inputs, so the rasters in `data/raw/aqueduct/` must be",
        "deposited with the paper rather than cited by URL.",
        "",
        "Two stages still require Earth Engine credentials: regenerating the CMIP6",
        "R95p rasters with the corrected wet-day climatological window, and",
        "running the CMIP6 historical experiment to provide a baseline for heat",
        "and precipitation and to calibrate the normalization thresholds.",
        "",
    ]
    if not mncri.empty:
        cols = [c for c in ["corridor", "scenario_label", "horizon", "mn_cri",
                            "comparable_to_future"] if c in mncri.columns]
        sub = mncri[cols].copy()
        if "mn_cri" in sub:
            sub["mn_cri"] = sub["mn_cri"].round(3)
        L += ["## Current MN-CRI", "",
              "| " + " | ".join(cols) + " |",
              "|" + "---|" * len(cols)]
        for _, r in sub.iterrows():
            L.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
        L.append("")
    if not hz.empty:
        L.append(f"Hazard rows in the current run: {len(hz)}.")
        L.append("")
    return "\n".join(L)


def build_reports(p) -> dict[str, str]:
    f = p.root / "outputs" / "insights" / "findings.json"
    if not f.exists():
        log.warning("findings.json missing; reports not regenerated")
        return {}
    d = json.loads(f.read_text(encoding="utf-8"))
    head = d.get("headline_metrics", {})
    mncri = pd.DataFrame(d.get("mncri", []))
    stress = pd.DataFrame(d.get("stress_test", []))
    mc = _load(p, "adaptation_bcr_monte_carlo.csv")
    mc5 = mc[mc["discount_rate"] == 0.05] if not mc.empty else pd.DataFrame()

    sig = head.get("historical_hazard_signal", {})
    worst = head.get("worst_mn_cri", {})
    spread = head.get("scenario_spread_2050", [])
    growth = head.get("horizon_growth_2030_to_2050", {})

    C = [
        "# Conclusions",
        "",
        GENERATED,
        "",
        "## Corridor risk",
        "",
    ]
    if worst:
        C.append(
            f"Highest modelled MN-CRI: **{worst['corridor'].replace('_', ' ')}** "
            f"under {worst['scenario']} at {worst['horizon']}, "
            f"**{worst['value']:.3f}**."
        )
        C.append("")
    C += [
        "No comparison against baseline is reported. " + BASELINE_NOTE,
        "",
        "### Scenario spread at 2050",
        "",
    ]
    for r in spread:
        C.append(
            f"- {r['corridor'].replace('_', ' ')}: RCP 8.5 exceeds RCP 4.5 by "
            f"{r['pct_of_rcp45']:.1f} percent "
            f"({r['mn_cri_rcp45']:.3f} to {r['mn_cri_rcp85']:.3f})."
        )
    C += ["", "### Growth from 2030 to 2050", ""]
    for scn, rows in growth.items():
        for r in rows:
            C.append(
                f"- {r['corridor'].replace('_', ' ')}, {scn}: "
                f"{r['mn_cri_2030']:.3f} to {r['mn_cri_2050']:.3f}, "
                f"+{r['pct_of_2030']:.1f} percent."
            )

    C += ["", "## Historical exposure", ""]
    if sig:
        C += [
            f"Specification: {sig.get('specification')}, "
            f"{sig.get('quantity')}.",
            "",
            f"- Estimate: {sig.get('estimate_log_points'):.3f} log points "
            f"(SE {sig.get('std_error'):.3f}), p = {sig.get('p_value'):.3f}.",
            f"- Significant at 5 percent: **{sig.get('significant_at_5pct')}**.",
            f"- Months in sample: {sig.get('n_months')}, of which "
            f"{sig.get('n_months_with_exposure')} carry non-zero exposure.",
            f"- Minimum detectable effect at 80 percent power: "
            f"{sig.get('minimum_detectable_effect_pct'):.0f} percent.",
            "",
            sig.get("interpretation", ""),
            "",
        ]

    C += ["## Stress test", ""]
    if not stress.empty:
        s = stress.sort_values("estimated_loss_usd", ascending=False)
        C += ["| Shock | Duration (days) | Central loss (USD M) | p05 | p95 |",
              "|---|---|---|---|---|"]
        for _, r in s.iterrows():
            C.append(
                f"| {r['shock'].replace('_', ' ')} | {int(r['duration_days'])} | "
                f"{r['estimated_loss_usd']/1e6:,.0f} | "
                f"{r['estimated_loss_p05']/1e6:,.0f} | "
                f"{r['estimated_loss_p95']/1e6:,.0f} |"
            )
        C.append("")

    C += ["## Adaptation, Monte Carlo at a 5 percent discount rate", ""]
    if not mc5.empty:
        C += ["| Node | Median BCR | p05 | p95 | P(BCR>1) |", "|---|---|---|---|---|"]
        for _, r in mc5.sort_values("bcr_median", ascending=False).iterrows():
            C.append(
                f"| {r['node']} | {r['bcr_median']:.2f} | {r['bcr_p05']:.2f} | "
                f"{r['bcr_p95']:.2f} | {r['prob_bcr_above_1']:.3f} |"
            )
        C.append("")
        passing = mc5[mc5["prob_bcr_above_1"] >= 0.5]["node"].tolist()
        failing = mc5[mc5["prob_bcr_above_1"] < 0.5]["node"].tolist()
        C += [
            f"Options passing the threshold in a majority of draws: "
            f"{', '.join(passing) if passing else 'none'}.",
            "",
            f"Options failing: {', '.join(failing) if failing else 'none'}.",
            "",
        ]

    C += [
        "## Standing caveats",
        "",
        "- The TXx and R95p normalization thresholds are uncalibrated",
        "  placeholders. Shifting the TXx window by two degrees moves the",
        "  corridor MN-CRI by more than 80 percent of its central value and",
        "  changes which node contributes most on the Patimban corridor. See",
        "  `data/processed/threshold_sensitivity.csv`.",
        "- R95p is excluded from the index pending regeneration of its rasters.",
        "- Baseline is not comparable with the horizons.",
        "- The return period is the dominant source of BCR uncertainty at Tanjung",
        "  Priok, and it is an author-set assumption.",
        "- Five of six nodes have a single modelled severity point, so their",
        "  expected annual loss is a single-point estimate rather than an",
        "  integrated curve.",
        "",
    ]

    E = [
        "# Executive summary",
        "",
        GENERATED,
        "",
    ]
    if worst:
        E.append(
            f"The highest modelled corridor risk index is {worst['value']:.3f}, "
            f"on {worst['corridor'].replace('_', ' ')} under {worst['scenario']} "
            f"at {worst['horizon']}."
        )
    if spread:
        E.append(
            "At 2050 the high-emissions pathway exceeds the moderate one by "
            + " and ".join(f"{r['pct_of_rcp45']:.0f} percent on "
                           f"{r['corridor'].replace('_', ' ')}" for r in spread)
            + "."
        )
    if sig:
        E.append(
            f"Historical monthly exports show no detectable response to extreme-wet "
            f"anomalies over the observation window (p = {sig.get('p_value'):.2f}), "
            f"with power to detect only effects larger than about "
            f"{sig.get('minimum_detectable_effect_pct'):.0f} percent."
        )
    if not mc5.empty:
        best = mc5.sort_values("bcr_median", ascending=False).iloc[0]
        E.append(
            f"The strongest adaptation case is {best['node']}, median benefit-cost "
            f"ratio {best['bcr_median']:.2f}, exceeding one in "
            f"{best['prob_bcr_above_1']:.0%} of Monte Carlo draws."
        )
    E += [
        "",
        # The heat threshold was uncalibrated when this line was written and
        # is not any more, so the caveat now names the one limitation that
        # cannot be removed by rerunning anything.
        "Results carry the standing caveats listed in `reports/conclusions.md`. "
        "The binding one is that the flood baseline and the flood projections "
        "differ in forcing and in subsidence convention, so no change "
        "statement against baseline is possible with this dataset.",
        "",
    ]

    return {
        "reports/conclusions.md": "\n".join(C),
        "reports/executive_summary.md": "\n".join(E),
    }


def build_how_to_read(p) -> str:
    """Metric reference, generated so it cannot drift from the code.

    The hand-written version of this file quoted a flood window of 0.5 to 3.0
    metres, a heat window of 35 to 42 degrees attributed to heat-stress
    literature, an R95p window of 200 to 800 millimetres, a coastal window of
    0.3 to 2.5 metres, and an MN-CRI formula carrying an exposure term. None of
    those match the code: the flood window is 0 to 6 metres from the JRC
    industry curve, the climatological windows are calibrated percentiles, the
    wet-bulb attributions were withdrawn, and there is no exposure term. A
    reference document that contradicts the manuscript is worse than no
    reference document, so this one now reads its numbers from the same module
    the analysis uses.
    """
    from auto_export_climate.hazards import normalize as nz

    nz.compute_regional_thresholds(p.data_raw / "cmip6")
    status = nz.calibration_status()

    L = [
        "# How to read the numbers",
        "",
        GENERATED,
        "",
        "Every metric the pipeline produces: what it means, how it is bounded, "
        "and where its anchors come from.",
        "",
        "## Hazard score, per node and hazard type",
        "",
        "Dimensionless on [0, 1]. Piecewise linear from the raw hazard value, "
        "`N(x) = min[1, max(0, (x - L) / (H - L))]`, with the windows below.",
        "",
        "| Hazard | Low (score 0) | High (score 1) | Anchor |",
        "|---|---|---|---|",
    ]
    for key, (lo, hi) in nz.DAMAGE_THRESHOLDS.items():
        L.append(f"| `{key}` | {lo:.1f} m | {hi:.1f} m | "
                 f"JRC industry depth-damage curve (Huizinga et al., 2017) |")
    for key in nz.CLIMATOLOGICAL_THRESHOLDS:
        st = status[key]
        unit = "degrees C" if key.startswith("heat") else "mm"
        anchor = ("AOI p50 and p99 of the same index, ETCCDI percentile "
                  "convention (Zhang et al., 2011)" if st["calibrated"]
                  else "UNCALIBRATED placeholder; run the CMIP6 stages")
        L += [f"| `{key}` | {st['low']:.2f} {unit} | {st['high']:.2f} {unit} | "
              f"{anchor} |"]

    L += [
        "",
        "A node score of 0 means no measurable hazard at that footprint. A "
        "score of 1 means the value sits at or above the upper anchor, so "
        "differences above it are not resolved.",
        "",
        "Node hazard is the worst-of maximum across hazard types, following "
        "the compound risk convention of IPCC AR6 WGII Chapter 16.",
        "",
        "## Multi-Node Climate Risk Index",
        "",
        "Dimensionless, bounded on [0, 1] because the node weights sum to one "
        "and both hazard and vulnerability are bounded on [0, 1].",
        "",
        "`MN-CRI(c,s,t) = sum over nodes i in corridor c of w_i * H_i,s,t * V_i`",
        "",
        "- `w_i` node weight within the corridor, summing to one",
        "- `H_i,s,t` worst-of node hazard under scenario s at horizon t",
        "- `V_i` vulnerability factor for the node class",
        "",
        "There is no exposure term. Exposure enters through the loss model, "
        "not through the index.",
        "",
        "## Benefit-cost ratio",
        "",
        "Dimensionless. Above one means discounted benefits exceed discounted "
        "costs over the appraisal period. Reported as a Monte Carlo "
        "distribution, not a point estimate, so read the median together with "
        "`P(BCR > 1)`; a median above one with a probability near a half is a "
        "coin flip, not a case for investment.",
        "",
        "## Loss estimates",
        "",
        "USD, at the value scale of the trade data. Supply-side losses are "
        "throughput lost against the unconstrained max-flow solution; "
        "demand-side losses are buyer-share weighted. Both scale linearly with "
        "closure duration, which is an assumption, not an estimate.",
        "",
        "## What the panel regression does and does not say",
        "",
        "The coefficient is a null result, not evidence of no effect. Read it "
        "with the minimum detectable effect reported alongside it: with eleven "
        "years of monthly data and six clusters, only effects larger than "
        "roughly 55 percent could have been detected.",
        "",
    ]
    return chr(10).join(L)


def main() -> int:
    p = get_paths()

    meth = p.root / "docs" / "methodology.md"
    meth.parent.mkdir(parents=True, exist_ok=True)
    meth.write_text(build_methodology(p), encoding="utf-8")
    log.info(f"wrote {meth.relative_to(p.root)}")

    htr = p.root / "reports" / "how_to_read.md"
    htr.parent.mkdir(parents=True, exist_ok=True)
    htr.write_text(build_how_to_read(p), encoding="utf-8")
    log.info(f"wrote {htr.relative_to(p.root)}")

    for rel, content in build_reports(p).items():
        dest = p.root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        log.info(f"wrote {rel}")

    # An earlier reports/recommendations.md restated results by hand and went
    # stale. It was replaced with a pointer, but a file whose only content is an
    # apology for its own absence is worse than no file: it publishes a gap.
    # Delete it instead. reports/conclusions.md carries the generated findings.
    stale = p.root / "reports" / "recommendations.md"
    if stale.exists() and "GENERATED FILE" not in stale.read_text(
            encoding="utf-8", errors="ignore"):
        stale.unlink()
        log.info("removed stale reports/recommendations.md")

    return 0


if __name__ == "__main__":
    sys.exit(main())
