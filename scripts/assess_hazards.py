from __future__ import annotations

import json
import sys

import geopandas as gpd
import pandas as pd

from auto_export_climate.config import PROJECTION_HORIZONS, RCP_SCENARIOS
from auto_export_climate.hazards.coastal import coastal_score
from auto_export_climate.hazards.flood import flood_score, zonal_stats_depth
from auto_export_climate.hazards.heat import txx_score
from auto_export_climate.hazards.normalize import (
    calibration_status, compute_regional_thresholds,
)
from auto_export_climate.hazards.precip_extreme import r95p_score
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.scenarios.baseline import (
    BASELINE_ASYMMETRIES, BASELINE_COMPARABLE, BASELINE_NOTE,
)
from auto_export_climate.scenarios.projector import (
    aqueduct_path, cmip6_path, has_anchor, interpolate_score,
)
from auto_export_climate.scenarios.rcp_loader import SCENARIOS

log = get_logger("hazards")


def load_node_geoms() -> dict[str, gpd.GeoDataFrame]:
    p = get_paths()
    graph_json = json.loads((p.data_processed / "corridor_graph.json").read_text())
    geoms = {}
    for node in graph_json["nodes"]:
        gp = node.get("geom_path")
        if gp:
            geoms[node["id"]] = gpd.read_file(p.root / gp)
    return geoms


def assess_node_riverine(node: str, geom, scenario: str, horizon: int) -> dict:
    if scenario == "baseline":
        path = aqueduct_path("riverine", "baseline", 0)
        score = flood_score(path, geom, kind="riverine") if path.exists() else 0.0
        raw = zonal_stats_depth(path, geom)["max_depth_m"] if path.exists() else 0.0
        return {"score": score, "raw_value": raw, "source_raster": path.name}
    if has_anchor("riverine", scenario, horizon):
        path = aqueduct_path("riverine", scenario, horizon)
        score = flood_score(path, geom)
        raw = zonal_stats_depth(path, geom)["max_depth_m"]
        return {"score": score, "raw_value": raw, "source_raster": path.name}
    # interpolate 2040 from 2030 and 2050 anchors
    p30 = aqueduct_path("riverine", scenario, 2030)
    p50 = aqueduct_path("riverine", scenario, 2050)
    if p30.exists() and p50.exists():
        s30 = flood_score(p30, geom)
        s50 = flood_score(p50, geom)
        score = interpolate_score(s30, s50, 2030, 2050, horizon)
        return {"score": score, "raw_value": float("nan"), "source_raster": "interp_2030_2050"}
    return {"score": 0.0, "raw_value": 0.0, "source_raster": "missing"}


def assess_node_coastal(node: str, geom, scenario: str, horizon: int) -> dict:
    is_port = node.startswith("port_")
    if not is_port:
        return {"score": 0.0, "raw_value": 0.0, "source_raster": "n/a (non-port)"}
    if scenario == "baseline":
        path = aqueduct_path("coastal", "baseline", 0)
        return {
            "score": coastal_score(path, geom) if path.exists() else 0.0,
            "raw_value": zonal_stats_depth(path, geom)["max_depth_m"] if path.exists() else 0.0,
            "source_raster": path.name,
        }
    if has_anchor("coastal", scenario, horizon):
        path = aqueduct_path("coastal", scenario, horizon)
        return {
            "score": coastal_score(path, geom),
            "raw_value": zonal_stats_depth(path, geom)["max_depth_m"],
            "source_raster": path.name,
        }
    p30 = aqueduct_path("coastal", scenario, 2030)
    p50 = aqueduct_path("coastal", scenario, 2050)
    if p30.exists() and p50.exists():
        s = interpolate_score(coastal_score(p30, geom), coastal_score(p50, geom),
                              2030, 2050, horizon)
        return {"score": s, "raw_value": float("nan"), "source_raster": "interp_2030_2050"}
    return {"score": 0.0, "raw_value": 0.0, "source_raster": "missing"}


def assess_node_heat(node: str, geom, scenario: str, horizon: int) -> dict:
    if scenario == "baseline":
        # CMIP6 historical experiment, 1995-2014. Before this raster existed the
        # baseline returned zero, so a worst-of aggregation compared two scored
        # hazards at baseline against four in the future.
        path = get_paths().data_raw / "cmip6" / "TXx_annual_historical.tif"
        if path.exists():
            return {"score": txx_score(path, geom), "raw_value": float("nan"),
                    "source_raster": path.name}
        return {"score": 0.0, "raw_value": float("nan"),
                "source_raster": "missing_historical"}
    path = cmip6_path("TXx_annual", scenario, horizon)
    if path.exists():
        return {"score": txx_score(path, geom), "raw_value": float("nan"),
                "source_raster": path.name}
    return {"score": 0.0, "raw_value": 0.0, "source_raster": "missing"}


def assess_node_precip(node: str, geom, scenario: str, horizon: int) -> dict:
    if scenario == "baseline":
        path = get_paths().data_raw / "cmip6" / "R95p_annual_historical.tif"
        if path.exists():
            return {"score": r95p_score(path, geom), "raw_value": float("nan"),
                    "source_raster": path.name}
        return {"score": 0.0, "raw_value": float("nan"),
                "source_raster": "missing_historical"}
    path = cmip6_path("R95p_annual", scenario, horizon)
    if path.exists():
        return {"score": r95p_score(path, geom), "raw_value": float("nan"),
                "source_raster": path.name}
    return {"score": 0.0, "raw_value": 0.0, "source_raster": "missing"}


def main() -> int:
    p = get_paths()

    # Anchor the climatological thresholds on the local historical distribution
    # of the same index, per the ETCCDI convention, before any score is
    # computed. Without this the heat and precipitation windows are
    # uncalibrated placeholders with no literature support.
    cal = compute_regional_thresholds(p.data_raw / "cmip6")
    for key, res in cal.items():
        if res["calibrated"]:
            lo, hi = res["thresholds"]
            log.info(f"{key} calibrated to ({lo:.2f}, {hi:.2f}) from "
                     f"{res['n_cells']} historical cells")
        else:
            log.warning(f"{key} NOT calibrated: {res['reason']}")

    geoms = load_node_geoms()
    if not geoms:
        log.error("no node geometries found, run build_corridor_graph.py first")
        return 1

    rows = []
    scenarios = ["baseline"] + list(RCP_SCENARIOS)
    horizons_by_scn = {"baseline": [0], "rcp45": list(PROJECTION_HORIZONS),
                       "rcp85": list(PROJECTION_HORIZONS)}

    assessors = {
        "riverine_flood": assess_node_riverine,
        "coastal_flood": assess_node_coastal,
        "heat_txx": assess_node_heat,
        "r95p_precip": assess_node_precip,
    }

    for node, geom in geoms.items():
        for scenario in scenarios:
            for horizon in horizons_by_scn[scenario]:
                for hz, fn in assessors.items():
                    res = fn(node, geom, scenario, horizon)
                    rows.append({
                        "node": node, "hazard": hz, "scenario": scenario,
                        # Flood layers are CMIP5-RCP (Aqueduct) while the
                        # climate indices are CMIP6-SSP (NEX-GDDP). Labelling
                        # both "RCP 4.5" conflates two different pathways, so
                        # the dual label travels with every row.
                        "scenario_label": (
                            SCENARIOS[scenario].pretty
                            if scenario in SCENARIOS else "baseline (historical)"
                        ),
                        "horizon": horizon,
                        "score": res["score"], "raw_value": res["raw_value"],
                        "source_raster": res["source_raster"],
                        # Baseline rows document the historical layers used but
                        # cannot be differenced against the horizons. See
                        # auto_export_climate.scenarios.baseline.
                        "comparable_to_future": (
                            True if scenario != "baseline" else BASELINE_COMPARABLE
                        ),
                        "baseline_caveat": (
                            "" if scenario != "baseline"
                            else BASELINE_ASYMMETRIES.get(hz, "")
                        ),
                    })

    out = pd.DataFrame(rows)
    pd.DataFrame([
        {"hazard_key": k, "low": v["low"], "high": v["high"],
         "calibrated": v["calibrated"], "provenance": v["provenance"]}
        for k, v in calibration_status().items()
    ]).to_csv(p.data_processed / "threshold_calibration.csv",
              index=False, encoding="utf-8")

    out_path = p.data_processed / "hazard_scores.csv"
    out.to_csv(out_path, index=False, encoding="utf-8")
    log.info(f"wrote {len(out)} hazard rows -> {out_path.name}")
    if not BASELINE_COMPARABLE:
        log.warning(BASELINE_NOTE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
