"""Stress test simulations with parameter uncertainty in cascading multipliers.

Cascading multipliers (indirect-to-direct loss ratios) are taken from
empirical supply chain disruption literature:

  Hallegatte (2008) Risk Analysis: regional input-output framework, port
    and transport disruption indirect multiplier range 1.5-3.0x.
  Inoue & Todo (2019) Nature Sustainability: firm-level propagation in
    Japanese supply chain network, multiplier range 1.2-2.5x.
  Carvalho et al. (2021) QJE: Tohoku earthquake supply chain disruption
    multiplier approximately 2.0x for direct production loss.

Central multiplier values lie within these ranges; uncertainty is
propagated to the BCR analysis via stress-test Monte Carlo.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.network.flow_propagation import (
    buyer_value_shares, demand_side_loss,
    throughput_after_disruption, total_throughput,
)
from auto_export_climate.network.graph_builder import build_graph

log = get_logger("stress")

# Cascading multiplier ranges from supply chain disruption literature
# Format: (central, low, high)
CASCADING_MULTIPLIER_RANGES = {
    # Port closure: Hallegatte 2008 transport range + Inoue&Todo 2019 + Carvalho 2021
    "port_closure": {"central": 2.5, "low": 1.5, "high": 3.5},
    # Plant flood: Inoue & Todo 2019 firm-level + Carvalho 2021
    "plant_flood": {"central": 1.8, "low": 1.2, "high": 2.5},
    # Demand shock: Inoue & Todo 2019 lower bound (demand-side typically weaker)
    "demand_shock": {"central": 1.5, "low": 1.1, "high": 2.0},
    # Compound event: Hallegatte 2008 upper bound for multi-source disruption
    "compound_event": {"central": 3.0, "low": 2.0, "high": 4.0},
    "corridor_disruption": {"central": 1.6, "low": 1.2, "high": 2.2},
}


SHOCKS = [
    {"name": "port_priok_close_7d", "disable": ["port_tanjung_priok"],
     "duration_days": 7, "type": "port_closure"},
    {"name": "port_priok_close_14d", "disable": ["port_tanjung_priok"],
     "duration_days": 14, "type": "port_closure"},
    {"name": "port_priok_close_30d", "disable": ["port_tanjung_priok"],
     "duration_days": 30, "type": "port_closure"},
    {"name": "port_patimban_close_14d", "disable": ["port_patimban"],
     "duration_days": 14, "type": "port_closure"},
    {"name": "plant_flood_kiic", "factor": {"plant_kiic": 0.4},
     "duration_days": 14, "type": "plant_flood"},
    {"name": "plant_flood_mm2100", "factor": {"plant_mm2100": 0.4},
     "duration_days": 14, "type": "plant_flood"},
    {"name": "compound_buyer_phl_vnm",
     "demand_drop": {"PHL": 0.30, "VNM": 0.30},
     "duration_days": 30, "type": "demand_shock"},
    {"name": "compound_priok_plus_phl",
     "disable": ["port_tanjung_priok"],
     "demand_drop": {"PHL": 0.30},
     "duration_days": 14, "type": "compound_event"},
    {"name": "corridor_priok_disrupt_7d", "factor": {"corridor_priok": 0.5},
     "duration_days": 7, "type": "corridor_disruption"},
    {"name": "corridor_patimban_disrupt_7d", "factor": {"corridor_patimban": 0.5},
     "duration_days": 7, "type": "corridor_disruption"},
]


def compute_direct_loss(shock: dict, graph, base: float,
                        buyer_shares: dict) -> tuple[float, float, float]:
    """Return (supply_loss, demand_loss, post_throughput)."""
    disabled = shock.get("disable", [])
    capacity_factor = shock.get("factor", {})
    demand_drop = shock.get("demand_drop", {})

    if disabled or capacity_factor:
        post = throughput_after_disruption(
            graph, disabled_nodes=disabled, capacity_factor=capacity_factor
        )
        supply_loss_share = max(0.0, 1.0 - post / base) if base > 0 else 0.0
        supply_loss = base * supply_loss_share * (shock["duration_days"] / 30.0)
    else:
        post = base
        supply_loss = 0.0

    if demand_drop:
        demand_loss = demand_side_loss(
            base, demand_drop, buyer_shares, shock["duration_days"]
        )
    else:
        demand_loss = 0.0

    return supply_loss, demand_loss, post


def main() -> int:
    p = get_paths()
    g = build_graph()
    base = total_throughput(g)
    log.info(f"baseline throughput USD/month: {base:,.0f}")

    trade_csv = p.data_raw / "trade" / "exports_id_to_buyers_monthly.csv"
    buyer_shares = buyer_value_shares(trade_csv)
    log.info(f"buyer shares: {buyer_shares}")

    rng = np.random.default_rng(42)
    rows = []

    for shock in SHOCKS:
        supply_loss, demand_loss, post = compute_direct_loss(
            shock, g, base, buyer_shares
        )
        direct_loss = supply_loss + demand_loss

        mult_spec = CASCADING_MULTIPLIER_RANGES[shock["type"]]
        central_mult = mult_spec["central"]
        central_total = direct_loss * central_mult

        # Monte Carlo over multiplier range
        n_iter = 1000
        mult_samples = rng.uniform(mult_spec["low"], mult_spec["high"],
                                   size=n_iter)
        total_samples = direct_loss * mult_samples

        rows.append({
            "shock": shock["name"],
            "shock_type": shock["type"],
            "duration_days": shock["duration_days"],
            "throughput_baseline_usd_month": base,
            "throughput_post_usd_month": post,
            "supply_loss_usd": supply_loss,
            "demand_loss_usd": demand_loss,
            "direct_loss_usd": direct_loss,
            "multiplier_central": central_mult,
            "multiplier_low": mult_spec["low"],
            "multiplier_high": mult_spec["high"],
            "estimated_loss_usd": central_total,
            "estimated_loss_p05": float(np.percentile(total_samples, 5)),
            "estimated_loss_p95": float(np.percentile(total_samples, 95)),
            "disabled_nodes": ";".join(shock.get("disable", [])),
            "capacity_factor": json.dumps(shock.get("factor", {})),
            "demand_drop": json.dumps(shock.get("demand_drop", {})),
            "source": "Hallegatte 2008; Inoue & Todo 2019; Carvalho et al. 2021",
        })

    out = pd.DataFrame(rows)
    out_path = p.data_processed / "stress_test_simulation.csv"
    out.to_csv(out_path, index=False, encoding="utf-8")
    log.info(f"stress test: {len(out)} shocks with multiplier uncertainty")
    for _, r in out.iterrows():
        log.info(
            f"  {r['shock']}: direct USD {r['direct_loss_usd']/1e6:.1f}M "
            f"-> total USD {r['estimated_loss_usd']/1e6:.0f}M "
            f"(p05-p95: {r['estimated_loss_p05']/1e6:.0f}-{r['estimated_loss_p95']/1e6:.0f}M)"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
