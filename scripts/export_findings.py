from __future__ import annotations

import json
import sys

import pandas as pd

from auto_export_climate.config import BUYER_ISO3, PROJECTION_HORIZONS, RCP_SCENARIOS
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.scenarios.baseline import (
    BASELINE_ASYMMETRIES, BASELINE_COMPARABLE, BASELINE_NOTE,
)

log = get_logger("findings")


def load_csv(path):
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def main() -> int:
    p = get_paths()
    proc = p.data_processed

    mncri = load_csv(proc / "mncri_by_corridor.csv")
    hz = load_csv(proc / "hazard_scores.csv")
    panel = load_csv(proc / "panel_regression_results.csv")
    stress = load_csv(proc / "stress_test_simulation.csv")
    bcr = load_csv(proc / "adaptation_bcr_by_node.csv")

    headline: dict = {}
    if not mncri.empty:
        worst = mncri.sort_values("mn_cri", ascending=False).head(1).iloc[0]
        headline["worst_mn_cri"] = {
            "corridor": worst["corridor"],
            "scenario": worst["scenario"],
            "horizon": int(worst["horizon"]),
            "value": float(worst["mn_cri"]),
        }
        # Baseline-to-future differencing is disabled: see
        # auto_export_climate.scenarios.baseline for the three asymmetries that
        # make it invalid. Change statements use future-versus-future
        # comparisons instead, which share forcing, subsidence convention, and
        # hazard set.
        headline["baseline_comparability"] = {
            "comparable_to_future": BASELINE_COMPARABLE,
            "note": BASELINE_NOTE,
            "asymmetries": BASELINE_ASYMMETRIES,
        }

        rcp85_2050 = mncri[(mncri["scenario"] == "rcp85") & (mncri["horizon"] == 2050)]
        rcp45_2050 = mncri[(mncri["scenario"] == "rcp45") & (mncri["horizon"] == 2050)]
        if not rcp85_2050.empty and not rcp45_2050.empty:
            join = rcp85_2050[["corridor", "mn_cri"]].merge(
                rcp45_2050[["corridor", "mn_cri"]],
                on="corridor", suffixes=("_rcp85", "_rcp45"),
            )
            join["delta"] = join["mn_cri_rcp85"] - join["mn_cri_rcp45"]
            join["pct_of_rcp45"] = 100.0 * join["delta"] / join["mn_cri_rcp45"]
            headline["scenario_spread_2050"] = join.to_dict("records")

        for scn in RCP_SCENARIOS:
            early = mncri[(mncri["scenario"] == scn) & (mncri["horizon"] == 2030)]
            late = mncri[(mncri["scenario"] == scn) & (mncri["horizon"] == 2050)]
            if early.empty or late.empty:
                continue
            join = late[["corridor", "mn_cri"]].merge(
                early[["corridor", "mn_cri"]],
                on="corridor", suffixes=("_2050", "_2030"),
            )
            join["delta"] = join["mn_cri_2050"] - join["mn_cri_2030"]
            join["pct_of_2030"] = 100.0 * join["delta"] / join["mn_cri_2030"]
            headline.setdefault("horizon_growth_2030_to_2050", {})[scn] = (
                join.to_dict("records")
            )

    hazard_summary = []
    if not hz.empty:
        for (node, scn, hz_year), sub in hz.groupby(["node", "scenario", "horizon"]):
            top = sub.sort_values("score", ascending=False).head(1).iloc[0]
            hazard_summary.append({
                "node": node, "scenario": scn, "horizon": int(hz_year),
                "hazard_dominant": top["hazard"], "score": float(top["score"]),
            })

    stress_records = stress.to_dict("records") if not stress.empty else []
    if stress_records:
        worst_shock = max(stress_records, key=lambda r: r.get("estimated_loss_usd", 0))
        headline["worst_shock"] = {
            "shock": worst_shock["shock"],
            "loss_usd": float(worst_shock["estimated_loss_usd"]),
            "duration_days": int(worst_shock["duration_days"]),
        }

    bcr_med = bcr[bcr["discount_rate"] == 0.05].to_dict("records") if not bcr.empty else []
    if bcr_med:
        winner = max(bcr_med, key=lambda r: r.get("bcr", 0))
        headline["highest_bcr_node"] = {
            "node": winner["node"], "measure": winner["measure"],
            "bcr": float(winner["bcr"]), "npv_usd": float(winner["npv_usd"]),
        }

    panel_dict = panel.to_dict("records") if not panel.empty else []
    panel_full = {}
    panel_json = proc / "panel_regression_full.json"
    if panel_json.exists():
        panel_full = json.loads(panel_json.read_text(encoding="utf-8"))

    # The headline hazard signal is taken from specification A, the aggregate
    # time series with year and month-of-year effects and HAC standard errors.
    # Earlier versions read it from the one-way fixed-effects panel, whose
    # p value came from a six-cluster sandwich estimator and is not reliable.
    spec_a = panel_full.get("A_aggregate_timeseries", {})
    if spec_a:
        cum = spec_a["cumulative_response"]
        headline["historical_hazard_signal"] = {
            "specification": "A_aggregate_timeseries",
            "quantity": "cumulative response over 0 and 1 month lag",
            "estimate_log_points": float(cum["estimate"]),
            "std_error": float(cum["std_error"]),
            "p_value": float(cum["p_value"]),
            "significant_at_5pct": float(cum["p_value"]) < 0.05,
            "n_months": int(spec_a["n_obs"]),
            "n_months_with_exposure": int(spec_a["n_months_with_exposure"]),
            "minimum_detectable_effect_pct": float(
                spec_a["power"]["mde_percent_change"]
            ),
            "interpretation": (
                "No detectable association between Indonesian extreme-wet "
                "anomalies and monthly automotive export value over 2015-2025, "
                "once year and month-of-year effects are absorbed. The design "
                "can only detect effects larger than the stated minimum "
                "detectable effect, so this is a bounded null, not evidence of "
                "no effect."
            ),
        }
    if panel_full:
        headline["historical_hazard_alternatives"] = {
            k: {
                "coefficients": v["coefficients"],
                "note": v.get("caveat") or v.get("identification_note", ""),
            }
            for k, v in panel_full.items() if k != "A_aggregate_timeseries"
        }

    out = {
        "meta": {
            "project": "auto-export-climate-stress",
            "scenarios": list(RCP_SCENARIOS),
            "horizons": list(PROJECTION_HORIZONS),
            "buyers": list(BUYER_ISO3),
        },
        "mncri": mncri.to_dict("records") if not mncri.empty else [],
        "hazard_summary": hazard_summary,
        "panel_regression": panel_dict,
        "stress_test": stress_records,
        "adaptation": bcr_med,
        "headline_metrics": headline,
    }
    p.insights.mkdir(parents=True, exist_ok=True)
    out_path = p.insights / "findings.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info(f"findings written -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
