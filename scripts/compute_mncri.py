"""Compute the Multi-Node Climate Risk Index per corridor and scenario.

The index aggregates hazard and vulnerability across corridor nodes, weighted by
a value-chain allocation rule.

A note on what this index is not
--------------------------------
The manuscript presents MN-CRI as following the IPCC AR5 hazard-exposure-
vulnerability risk framing. The exposure term `E_node` is identically 1 for
every node, because only in-corridor nodes are summed, so it cancels and the
index reduces to a weighted hazard-times-vulnerability score. Without an
exposure quantity, asset value, throughput, employment or replacement cost, this
is not an IPCC risk index. Either add exposure, for which export value routed
through each node is already available from the trade data, or reframe the
index as what it computes. Tracked as audit item B4.

Vulnerability sources, corrected
--------------------------------
Plant (manufacturing), central 0.65: Huizinga et al. (2017) JRC Technical
  Report EUR 28552 EN, Industry-sector depth-damage curve. The earlier
  attribution to "Koks et al. (2019) Table 2 mean damage factor for
  manufacturing assets" was wrong: Koks et al. (2019, Nature Communications) is
  a global multi-hazard risk analysis of *road and railway* infrastructure and
  contains no manufacturing damage factor.
Logistics corridor (road), central 0.45: Koks et al. (2019). Appropriate for
  this asset class, which is what that study covers.
Port, central 0.85: Verschuur et al. (2022) port disruption susceptibility
  under coastal flood and storm events.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.scenarios.baseline import BASELINE_COMPARABLE, BASELINE_NOTE
from auto_export_climate.scenarios.rcp_loader import SCENARIOS

log = get_logger("mncri")

# Vulnerability factors expressed as central estimate plus literature range.
# Central estimates are within the range reported by published infrastructure
# fragility studies for the respective asset class. The wider ranges capture
# parameter uncertainty across studies and are used in Monte Carlo sensitivity
# analysis.
#
# Plant (manufacturing): industrial assets exposed to flood damage exhibit
#   damage factors in the 0.40-0.85 range depending on flood depth, building
#   type, and contents. The central 0.65 is a typical mid-range value for
#   moderate flood depth (1-2m). Reference: Huizinga et al. (2017) JRC
#   Industry-sector depth-damage curve. Koks et al. (2019) is NOT a source for
#   this class; see the module docstring.
#
# Corridor (road infrastructure): road damage factors range 0.20-0.65 for
#   flood depths above 0.5m, with paved highways at the lower end and rural
#   roads at the upper end. Central 0.45 reflects mixed corridor composition.
#   Reference: Koks et al. (2019); Pant et al. (2018) Journal of Flood Risk
#   Management.
#
# Port: maritime port disruption factors range 0.65-0.95 under coastal flood
#   and storm events because of high asset density and operational
#   sensitivity. Central 0.85 reflects modern container/automotive port.
#   Reference: Verschuur et al. (2022) Nature Climate Change; Aerts et al.
#   (2014) Science.

VULNERABILITY = {
    "plant": 0.65,
    "corridor": 0.45,
    "port": 0.85,
}

VULNERABILITY_RANGE = {
    "plant": (0.40, 0.85),
    "corridor": (0.20, 0.65),
    "port": (0.65, 0.95),
}


VULNERABILITY_CITATION_KEYS = {
    "plant": "huizinga2017global",
    "corridor": "koks2019global",
    "port": "verschuur2022ports",
}

# Corridor node weights reflect the share of export value chain impact at
# each node. The weighting follows a value-chain logic:
#   - Plant nodes: combined 50% weight, split between KIIC and MM2100
#     proportional to estimated production capacity share. KIIC hosts more
#     major OEM lines (Toyota, Daihatsu) so receives 0.30; MM2100 hosts
#     mid-size OEMs (Suzuki, Isuzu) at 0.20.
#   - Corridor node: 10% weight, representing the logistics link as a
#     "thin" pass-through with limited stored value at any moment.
#   - Port node: 40% weight, reflecting that port is the bottleneck for
#     all export value and concentrates throughput risk.
#
# These weights are a transparent allocation rule, not derived from public
# value-chain accounting data (which is not available for this corridor at
# this granularity). Sensitivity to weight choice is analyzed in Table S3
# by varying plant-port split between 40/60 and 60/40.

CORRIDORS = {
    "Karawang_to_Priok": {
        "nodes": ["plant_kiic", "plant_mm2100", "corridor_priok",
                  "port_tanjung_priok"],
        "weights": [0.30, 0.20, 0.10, 0.40],
    },
    "Karawang_to_Patimban": {
        "nodes": ["plant_kiic", "plant_mm2100", "corridor_patimban",
                  "port_patimban"],
        "weights": [0.30, 0.20, 0.10, 0.40],
    },
}


def load_inputs():
    p = get_paths()
    hz = pd.read_csv(p.data_processed / "hazard_scores.csv")
    nd = p.data_raw / "ndgain" / "ndgain_buyer_countries.csv"
    nd_df = pd.read_csv(nd) if nd.exists() else pd.DataFrame()
    graph = json.loads((p.data_processed / "corridor_graph.json").read_text())
    return hz, nd_df, graph


# Hazards excluded from the worst-of aggregation, with the reason, so an
# exclusion travels with the results. Empty: R95p was held out while its
# rasters carried single-year sampling and an all-day percentile, and it
# rejoined the index once they were regenerated over a ten-year window with
# the ETCCDI wet-day percentile.
EXCLUDED_HAZARDS: dict[str, str] = {}


def aggregate_hazard_per_node(hz: pd.DataFrame) -> pd.DataFrame:
    """Worst-of hazard score per (node, scenario, horizon).

    Worst-of aggregation across hazard types follows the IPCC compound
    risk convention (IPCC, 2022 WGII Ch 16). Future work may use a copula
    based dependence structure.

    Hazards listed in EXCLUDED_HAZARDS are dropped before aggregation.
    """
    kept = hz[~hz["hazard"].isin(EXCLUDED_HAZARDS)]
    for h, why in EXCLUDED_HAZARDS.items():
        if h in set(hz["hazard"]):
            log.warning(f"excluding `{h}` from MN-CRI aggregation: {why}")
    agg = kept.groupby(["node", "scenario", "horizon"], as_index=False)["score"].max()
    agg.rename(columns={"score": "H_node"}, inplace=True)
    return agg


def buyer_vulnerability_latest(nd_df: pd.DataFrame) -> dict:
    if nd_df.empty:
        return {}
    latest = nd_df.sort_values("year").groupby("iso3").tail(1)
    return dict(zip(latest["iso3"], latest["vulnerability"].astype(float)))


def mncri_vulnerability_monte_carlo(H: pd.DataFrame, node_type: dict,
                                    n_iterations: int = 10000,
                                    random_seed: int = 2026) -> pd.DataFrame:
    """Propagate the vulnerability-factor ranges into the MN-CRI.

    One draw per asset class per iteration, applied to every node of that class,
    because the ranges represent uncertainty about the class-level damage factor
    rather than independent noise at each node. Drawing per node instead would
    average the uncertainty away across nodes and understate the spread.
    """
    rng = np.random.default_rng(random_seed)
    draws = {
        cls: rng.uniform(lo, hi, size=n_iterations)
        for cls, (lo, hi) in VULNERABILITY_RANGE.items()
    }

    rows = []
    for corr_name, spec in CORRIDORS.items():
        nodes, weights = spec["nodes"], dict(zip(spec["nodes"], spec["weights"]))
        sub = H[H["node"].isin(nodes)]
        for (scenario, horizon), grp in sub.groupby(["scenario", "horizon"]):
            total = np.zeros(n_iterations)
            central = 0.0
            for _, r in grp.iterrows():
                cls = node_type.get(r["node"], "")
                w = weights.get(r["node"], 0.0)
                total += w * r["H_node"] * draws.get(cls, np.full(n_iterations, 0.5))
                central += w * r["H_node"] * VULNERABILITY.get(cls, 0.5)
            rows.append({
                "corridor": corr_name,
                "scenario": scenario,
                "horizon": int(horizon),
                "mn_cri_central": float(central),
                "mn_cri_median": float(np.median(total)),
                "mn_cri_mean": float(total.mean()),
                "mn_cri_p05": float(np.percentile(total, 5)),
                "mn_cri_p95": float(np.percentile(total, 95)),
                "n_iterations": n_iterations,
                "random_seed": random_seed,
            })
    return pd.DataFrame(rows).sort_values(["corridor", "scenario", "horizon"])


def main() -> int:
    p = get_paths()
    hz, nd_df, graph = load_inputs()
    H = aggregate_hazard_per_node(hz)
    node_type = {n["id"]: n["type"] for n in graph["nodes"]}

    rows = []
    for corr_name, spec in CORRIDORS.items():
        nodes = spec["nodes"]
        weights = dict(zip(nodes, spec["weights"]))
        sub = H[H["node"].isin(nodes)].copy()
        sub["V_node"] = sub["node"].map(
            lambda n: VULNERABILITY.get(node_type.get(n, ""), 0.5)
        )
        sub["E_node"] = 1.0
        sub["w_node"] = sub["node"].map(weights).fillna(0.0)
        sub["contribution"] = sub["w_node"] * sub["H_node"] * sub["V_node"] * sub["E_node"]
        grouped = sub.groupby(["scenario", "horizon"], as_index=False).agg(
            mn_cri=("contribution", "sum"),
        )
        grouped["corridor"] = corr_name
        rows.append(grouped)
        sub["corridor"] = corr_name
        sub.to_csv(
            p.data_processed / f"mncri_decomposition_{corr_name}.csv",
            index=False, encoding="utf-8",
        )

    out = pd.concat(rows, ignore_index=True)
    # Baseline MN-CRI is reported but must not be differenced against the
    # horizons; see auto_export_climate.scenarios.baseline.
    out["comparable_to_future"] = out["scenario"].ne("baseline") | BASELINE_COMPARABLE
    out["scenario_label"] = out["scenario"].map(
        lambda s: SCENARIOS[s].pretty if s in SCENARIOS else "baseline (historical)"
    )
    out = out[["corridor", "scenario", "scenario_label", "horizon", "mn_cri",
               "comparable_to_future"]]
    out = out.sort_values(["corridor", "scenario", "horizon"])
    out_path = p.data_processed / "mncri_by_corridor.csv"
    out.to_csv(out_path, index=False, encoding="utf-8")
    log.info(f"MN-CRI: {len(out)} corridor-scenario-horizon combos written")
    if not BASELINE_COMPARABLE:
        log.warning(BASELINE_NOTE)

    # also write the parameter values used, for reproducibility
    params_df = pd.DataFrame([
        {"parameter": "vulnerability_plant", "value": VULNERABILITY["plant"],
         "source": "Huizinga et al. 2017 JRC EUR 28552 EN, Industry-sector "
                   "depth-damage curve"},
        {"parameter": "vulnerability_corridor", "value": VULNERABILITY["corridor"],
         "source": "Koks et al. 2019 Nat Commun Table 2 road"},
        {"parameter": "vulnerability_port", "value": VULNERABILITY["port"],
         "source": "Verschuur et al. 2022 Nat Clim Change port disruption"},
        *[
            {"parameter": f"excluded_hazard_{h}", "value": float("nan"), "source": why}
            for h, why in EXCLUDED_HAZARDS.items()
        ],
    ])
    params_df.to_csv(
        p.data_processed / "mncri_parameters.csv", index=False, encoding="utf-8"
    )

    # Monte Carlo over the vulnerability ranges. Table 2 of the manuscript
    # labels the VULNERABILITY_RANGE bounds "Monte Carlo low" and "Monte Carlo
    # high" and section 3.3.2 states that the ranges are used in sensitivity
    # analysis. In the first release VULNERABILITY_RANGE was defined and never
    # referenced anywhere in the codebase, so no such analysis existed. It does
    # now.
    mc = mncri_vulnerability_monte_carlo(H, node_type)
    mc.to_csv(p.data_processed / "mncri_vulnerability_monte_carlo.csv",
              index=False, encoding="utf-8")
    log.info(f"MN-CRI vulnerability Monte Carlo: {len(mc)} rows")
    for _, r in mc[(mc["scenario"] == "rcp85") & (mc["horizon"] == 2050)].iterrows():
        log.info(
            f"  {r['corridor']} rcp85 2050: central={r['mn_cri_central']:.3f} "
            f"median={r['mn_cri_median']:.3f} "
            f"p05-p95=[{r['mn_cri_p05']:.3f}, {r['mn_cri_p95']:.3f}]"
        )

    # buyer side
    buy_vuln = buyer_vulnerability_latest(nd_df)
    if buy_vuln:
        bdf = pd.DataFrame(
            [{"buyer_iso3": k, "vulnerability_latest": v} for k, v in buy_vuln.items()]
        )
        bdf.to_csv(p.data_processed / "buyer_vulnerability_latest.csv",
                   index=False, encoding="utf-8")
        log.info(f"buyer vulnerability written for {len(bdf)} countries")
    return 0


if __name__ == "__main__":
    sys.exit(main())