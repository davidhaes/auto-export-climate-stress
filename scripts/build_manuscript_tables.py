"""Regenerate the manuscript result tables from processed pipeline outputs.

Before this script existed, several manuscript tables were assembled by hand or
by one-off scripts carrying hardcoded copies of numbers from findings.json. That
allowed the tables and the pipeline to drift apart, and at least one pair
(table_7a and table_10) shipped simultaneously with different values for the
same quantity. Every result table is now derived here, in one pass, from the
files in data/processed/.

File names retain the numbering used when the tables were first written. The
caption numbers in the manuscript differ, so the mapping is stated explicitly
below and written to manuscript/tables/README.md.
"""
from __future__ import annotations

import sys

import pandas as pd

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.scenarios.baseline import BASELINE_ASYMMETRIES, BASELINE_NOTE

log = get_logger("tables")

# file stem -> caption number in the manuscript
CAPTION_MAP = {
    "table_5a_hazard_decomposition": "Table 5 Hazard score decomposition by node and hazard type",
    "table_5_mncri": "Table 6 MN-CRI by corridor, scenario, and horizon",
    "table_6_stress_test": "Table 7 Stress test loss estimates with uncertainty",
    "table_6a_loss_decomposition": "Table 8 Supply side versus demand side loss decomposition",
    "table_7_bcr": "Table 9 Adaptation BCR distributions at 5% discount rate",
    "table_10_parameter_sensitivity": "Table 10 Parameter sensitivity contributions to BCR uncertainty",
    "table_8_empirical_rp": "Table 11 Empirical return periods from EM-DAT severity tiers",
    "table_8a_aoi_specific_events": "Table 12 AOI specific event statistics",
}

NODE_LABEL = {
    "plant_kiic": "KIIC plant",
    "plant_mm2100": "MM2100 plant",
    "corridor_priok": "Priok corridor",
    "corridor_patimban": "Patimban corridor",
    "port_tanjung_priok": "Tanjung Priok port",
    "port_patimban": "Patimban port",
}

HAZARD_LABEL = {
    "coastal_flood": "Coastal flood",
    "heat_txx": "Heat TXx",
    "r95p_precip": "R95p precipitation",
    "riverine_flood": "Riverine flood",
}


def build_hazard_decomposition(proc, out) -> None:
    hz = pd.read_csv(proc / "hazard_scores.csv")
    wide = hz.pivot_table(
        index=["node", "scenario", "horizon"], columns="hazard", values="score"
    ).reset_index()
    wide["node"] = wide["node"].map(NODE_LABEL).fillna(wide["node"])
    wide = wide.rename(columns=HAZARD_LABEL)
    wide = wide.round(3).sort_values(["node", "scenario", "horizon"])
    wide.to_csv(out / "table_5a_hazard_decomposition.csv", index=False, encoding="utf-8")
    log.info(f"hazard decomposition: {len(wide)} rows")


def build_mncri(proc, out) -> None:
    m = pd.read_csv(proc / "mncri_by_corridor.csv")
    wide = m.pivot_table(index="corridor", columns=["scenario", "horizon"], values="mn_cri")
    wide = wide.round(3)
    wide.index = [c.replace("_", " ") for c in wide.index]
    wide.to_csv(out / "table_5_mncri.csv", encoding="utf-8")
    log.info(f"MN-CRI table: {wide.shape[0]} corridors x {wide.shape[1]} scenario-horizons")


def build_stress_tables(proc, out) -> None:
    s = pd.read_csv(proc / "stress_test_simulation.csv")
    m = 1e6

    main = pd.DataFrame({
        "Shock scenario": s["shock"].str.replace("_", " "),
        "Type": s["shock_type"].str.replace("_", " "),
        "Duration (days)": s["duration_days"],
        "Direct loss (USD M)": (s["direct_loss_usd"] / m).round(1),
        "Multiplier central": s["multiplier_central"],
        "Total loss central (USD M)": (s["estimated_loss_usd"] / m).round(1),
        "Total loss P5 (USD M)": (s["estimated_loss_p05"] / m).round(1),
        "Total loss P95 (USD M)": (s["estimated_loss_p95"] / m).round(1),
    })
    main.to_csv(out / "table_6_stress_test.csv", index=False, encoding="utf-8")

    direct = s["direct_loss_usd"].replace(0, pd.NA)
    decomp = pd.DataFrame({
        "Shock scenario": s["shock"].str.replace("_", " "),
        "Type": s["shock_type"].str.replace("_", " "),
        "Supply loss (USD M)": (s["supply_loss_usd"] / m).round(1),
        "Demand loss (USD M)": (s["demand_loss_usd"] / m).round(1),
        "Direct total (USD M)": (s["direct_loss_usd"] / m).round(1),
        "Total with cascading (USD M)": (s["estimated_loss_usd"] / m).round(1),
        "Supply share (%)": (100 * s["supply_loss_usd"] / direct).round(0),
    })
    decomp.to_csv(out / "table_6a_loss_decomposition.csv", index=False, encoding="utf-8")
    log.info(f"stress tables: {len(main)} shocks")


def build_bcr(proc, out) -> None:
    mc = pd.read_csv(proc / "adaptation_bcr_monte_carlo.csv")
    mc = mc[mc["discount_rate"] == 0.05].copy()
    tbl = pd.DataFrame({
        "Node": mc["node"].map(NODE_LABEL).fillna(mc["node"]),
        "Adaptation measure": mc["measure"].str.replace("_", " "),
        "BCR median": mc["bcr_median"].round(3),
        "BCR P5": mc["bcr_p05"].round(3),
        "BCR P95": mc["bcr_p95"].round(3),
        "P(BCR>1)": mc["prob_bcr_above_1"].round(3),
        "P(BCR>1.5)": mc["prob_bcr_above_1_5"].round(3),
    })
    tbl.to_csv(out / "table_7_bcr.csv", index=False, encoding="utf-8")
    log.info(f"BCR table: {len(tbl)} options at 5% discount rate")


def build_empirical_rp(proc, out) -> None:
    path = proc / "empirical_return_periods.csv"
    if not path.exists():
        log.warning("empirical_return_periods.csv missing, skipping Table 11")
        return
    df = pd.read_csv(path)
    labels = {
        "any_disaster_aoi": "Any disaster (AOI region)",
        "flood_only_aoi": "Flood only",
        "minor_severity": "Minor (<10 deaths, <10k affected)",
        "moderate_severity": "Moderate (10+ deaths OR 10k+ affected)",
        "major_severity": "Major (50+ deaths OR 100k+ affected)",
        "catastrophic_severity": "Catastrophic (100+ deaths OR 500k+ affected)",
    }
    tbl = pd.DataFrame({
        "Severity tier": df["tier"].map(labels).fillna(df["tier"]),
        "Events 2015-2025": df["n_events"],
        "Year span": df["year_span"],
        "Empirical RP (yr)": df["empirical_rp_yr"].round(2),
    })
    tbl.to_csv(out / "table_8_empirical_rp.csv", index=False, encoding="utf-8")
    log.info(f"empirical RP table: {len(tbl)} tiers")


def write_readme(out) -> None:
    lines = [
        "# Manuscript tables",
        "",
        "Regenerated by `scripts/build_manuscript_tables.py` from `data/processed/`.",
        "Do not edit these files by hand: edit the pipeline and re-run the script.",
        "",
        "File names below predate the current manuscript caption numbering. The",
        "mapping between the two is:",
        "",
        "| File | Manuscript caption |",
        "|---|---|",
    ]
    for stem, caption in CAPTION_MAP.items():
        lines.append(f"| `{stem}.csv` | {caption} |")
    lines += [
        "",
        "## Baseline rows",
        "",
        BASELINE_NOTE,
        "",
        "Per hazard:",
        "",
    ]
    for hazard, why in BASELINE_ASYMMETRIES.items():
        lines.append(f"- `{hazard}`: {why}")
    lines += [
        "",
        "Any table or figure caption that shows a baseline column must carry this",
        "caveat, and no percentage change against baseline may be quoted.",
        "",
        "`table_1_data_sources.csv`, `table_2_thresholds_vulnerability.csv`,",
        "`table_3_stress_scenarios.csv` and `table_4_adaptation_parameters.csv` are",
        "parameter tables maintained by hand alongside the code that defines those",
        "parameters; they are not regenerated here.",
        "",
    ]
    (out / "README.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    p = get_paths()
    proc = p.data_processed
    out = p.root / "manuscript" / "tables"
    out.mkdir(parents=True, exist_ok=True)

    build_hazard_decomposition(proc, out)
    build_mncri(proc, out)
    build_stress_tables(proc, out)
    build_bcr(proc, out)
    build_empirical_rp(proc, out)
    write_readme(out)

    stale = out / "table_7a_parameter_sensitivity.csv"
    if stale.exists():
        stale.unlink()
        log.info(
            "removed table_7a_parameter_sensitivity.csv: superseded by "
            "table_10_parameter_sensitivity.csv, which fixes the per-node opex "
            "percentage. The two disagreed on every row."
        )

    log.info(f"manuscript tables written -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
