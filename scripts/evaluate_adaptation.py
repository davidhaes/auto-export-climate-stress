"""Adaptation cost-benefit evaluation with parameter uncertainty.

Expected annual loss per node is obtained by integrating a loss-exceedance
curve rather than by summing loss over return period across scenarios, which
double counted the severe events. Benefit-cost ratios are reported both under
the static-risk assumption used in the first release and under a benefit stream
that rises with the modelled hazard trajectory. The Monte Carlo now samples
return period and cascading multiplier alongside capex, opex and effectiveness,
which the manuscript claimed but the code did not do.

Return period assumptions per shock category are author-set assumptions, not
values taken from a published table. See the note above RETURN_PERIOD_YEARS.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from auto_export_climate.econ.cost_benefit import (
    DEFAULT_OPTIONS, bcr, bcr_monte_carlo, expected_annual_loss,
    hazard_growth_path,
)
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compute_mncri import EXCLUDED_HAZARDS  # noqa: E402

log = get_logger("adapt")

# Return period, in years between events, per shock scenario.
#
# PROVENANCE, stated honestly. These are author-set assumptions. They are not
# read from Verschuur et al. (2023), from Hirabayashi et al. (2013), or from any
# other published table, and earlier versions of this file claimed both of those
# attributions while simultaneously describing the same numbers as placeholders.
# Neither citation supports these specific values: Verschuur et al. (2023) is a
# global port-disruption study without corridor-level return periods for this
# route, and Hirabayashi et al. (2013) reports flood-frequency change ratios
# rather than disruption return periods, in the direction of increased frequency
# for Southeast Asia.
#
# This matters more than a normal parameter, because annual avoided loss is
# estimated_loss / return_period, which makes the return period the single
# largest lever on every BCR reported by this module. The stated ranges below
# span a factor of 15, which exceeds the capex range that the sensitivity table
# currently identifies as dominant.
#
# Two things remain open, and both are tracked as Stage 5 in
# notes/AUDIT_SCOPUS_SUBMISSION.md (working notes, not published):
#   1. calibrate these against observed corridor disruption history, and
#   2. include the return period in the sensitivity analysis, since
#      RETURN_PERIOD_RANGES below is currently defined and never used.
#
# Until then, the manuscript must present these as assumptions and must not
# attribute them to a source.

RETURN_PERIOD_YEARS = {
    "port_priok_close_7d": 10,
    "port_priok_close_14d": 20,
    "port_priok_close_30d": 50,
    "port_patimban_close_14d": 25,
    "plant_flood_kiic": 15,
    "plant_flood_mm2100": 15,
    "compound_buyer_phl_vnm": 30,
    "compound_priok_plus_phl": 50,
    "corridor_priok_disrupt_7d": 15,
    "corridor_patimban_disrupt_7d": 15,
}

RETURN_PERIOD_RANGES = {
    "port_priok_close_7d": (5, 15),
    "port_priok_close_14d": (10, 30),
    "port_priok_close_30d": (25, 75),
    "port_patimban_close_14d": (15, 40),
    "plant_flood_kiic": (10, 25),
    "plant_flood_mm2100": (10, 25),
    "compound_buyer_phl_vnm": (15, 45),
    "compound_priok_plus_phl": (25, 75),
    "corridor_priok_disrupt_7d": (10, 25),
    "corridor_patimban_disrupt_7d": (10, 25),
}


SHOCK_TO_NODE = {
    "port_priok_close_7d": "port_tanjung_priok",
    "port_priok_close_14d": "port_tanjung_priok",
    "port_priok_close_30d": "port_tanjung_priok",
    "port_patimban_close_14d": "port_patimban",
    "plant_flood_kiic": "plant_kiic",
    "plant_flood_mm2100": "plant_mm2100",
    "compound_buyer_phl_vnm": None,
    "compound_priok_plus_phl": "port_tanjung_priok",
    "corridor_priok_disrupt_7d": "corridor_priok",
    "corridor_patimban_disrupt_7d": "corridor_patimban",
}


# Shocks excluded from node-level expected annual loss, with the reason.
#
# compound_priok_plus_phl combines a 14-day Tanjung Priok closure with a
# Philippine demand reduction. Its supply-side component is the same mechanism
# already represented by port_priok_close_14d, so including it in the port's
# loss-exceedance curve would count that closure twice. Its demand-side
# component is a buyer-side loss that port elevation cannot avoid, so it is not
# an avoided loss for any adaptation option modelled here.
#
# compound_buyer_phl_vnm is pure demand-side, excluded for the same reason.
EXCLUDED_FROM_NODE_EAL = {
    "compound_priok_plus_phl": (
        "supply component duplicates port_priok_close_14d; demand component is "
        "not avoidable by port adaptation"
    ),
    "compound_buyer_phl_vnm": (
        "demand-side loss, not avoidable by any node-level physical measure"
    ),
}

# Project timing. Year one of the appraisal is 2026; the hazard trajectory is
# normalised to 2030, the first modelled horizon.
PROJECT_START_YEAR = 2026
HAZARD_REFERENCE_YEAR = 2030
HORIZON_YEARS = 25
DISCOUNT_RATES = (0.03, 0.05, 0.08)

# Scenario used for the central benefit trajectory. RCP 4.5 is the conservative
# choice: it produces the smaller hazard growth of the two and therefore the
# smaller benefit stream.
GROWTH_SCENARIO = "rcp45"


def node_hazard_anchors(hazard_csv: Path, scenario: str = GROWTH_SCENARIO) -> dict:
    """Worst-of hazard score per node at each modelled horizon.

    Hazards held out of the index by compute_mncri.EXCLUDED_HAZARDS are excluded
    here as well, so the benefit trajectory follows the same hazard definition
    as the MN-CRI.
    """
    if not hazard_csv.exists():
        return {}
    hz = pd.read_csv(hazard_csv)
    hz = hz[(hz["scenario"] == scenario) & (~hz["hazard"].isin(EXCLUDED_HAZARDS))]
    if hz.empty:
        return {}
    agg = hz.groupby(["node", "horizon"])["score"].max()
    out: dict[str, dict[int, float]] = {}
    for (node, horizon), score in agg.items():
        out.setdefault(node, {})[int(horizon)] = float(score)
    return out


def annualize_losses(stress_df: pd.DataFrame) -> tuple[dict, dict]:
    """Expected annual loss per node from the loss-exceedance curve.

    Returns (eal_by_node, detail_by_node). Only the supply-side component of
    each shock is used, because the adaptation options modelled here are
    physical measures at a node: they can prevent that node's own disruption,
    not a fall in buyer demand.
    """
    points: dict[str, list[tuple[float, float]]] = {}
    detail: dict[str, dict] = {}

    for _, row in stress_df.iterrows():
        shock = row["shock"]
        if shock in EXCLUDED_FROM_NODE_EAL:
            continue
        node = SHOCK_TO_NODE.get(shock)
        if not node:
            continue
        rp = RETURN_PERIOD_YEARS.get(shock)
        if not rp:
            continue
        # supply-side loss only, amplified by the cascading multiplier
        loss = float(row["supply_loss_usd"]) * float(row["multiplier_central"])
        if loss <= 0:
            continue
        points.setdefault(node, []).append((loss, float(rp)))

    eal = {}
    for node, pts in points.items():
        res = expected_annual_loss(pts)
        eal[node] = res["eal_usd"]
        detail[node] = {**res, "points": pts}
    return eal, detail


def return_period_scale_range(node: str) -> tuple[float, float] | None:
    """Multiplicative range on the return period for the shocks at a node.

    Expressed relative to the central value so it can be applied to the
    aggregated expected annual loss without re-integrating the curve inside the
    Monte Carlo loop. Taken from RETURN_PERIOD_RANGES, which was defined in the
    first release and never referenced.
    """
    ratios = []
    for shock, node_of in SHOCK_TO_NODE.items():
        if node_of != node or shock in EXCLUDED_FROM_NODE_EAL:
            continue
        central = RETURN_PERIOD_YEARS.get(shock)
        rng = RETURN_PERIOD_RANGES.get(shock)
        if not central or not rng:
            continue
        ratios.append((rng[0] / central, rng[1] / central))
    if not ratios:
        return None
    return (min(r[0] for r in ratios), max(r[1] for r in ratios))


def multiplier_scale_range(stress_df: pd.DataFrame,
                           node: str) -> tuple[float, float] | None:
    """Multiplicative range on the cascading multiplier for a node's shocks.

    The stress-test module samples this range and writes p05 and p95 loss
    columns; the first release of this module then read only the central loss,
    so that uncertainty never reached the benefit-cost results despite the
    manuscript saying it did.
    """
    rows = stress_df[stress_df["shock"].map(SHOCK_TO_NODE) == node]
    rows = rows[~rows["shock"].isin(EXCLUDED_FROM_NODE_EAL)]
    if rows.empty:
        return None
    lo = float((rows["multiplier_low"] / rows["multiplier_central"]).min())
    hi = float((rows["multiplier_high"] / rows["multiplier_central"]).max())
    return (lo, hi)


def main() -> int:
    p = get_paths()
    stress_path = p.data_processed / "stress_test_simulation.csv"
    if not stress_path.exists():
        log.error("stress test missing, run simulate_stress.py first")
        return 1
    stress = pd.read_csv(stress_path)

    annual_by_node, eal_detail = annualize_losses(stress)
    log.info("expected annual loss per node, from the loss-exceedance curve:")
    for node, v in sorted(annual_by_node.items()):
        d = eal_detail[node]
        log.info(
            f"  {node}: USD {v/1e6:.1f}M from {d['n_points']} severity points "
            f"(interpolated {d['eal_interpolated_usd']/1e6:.1f}M + tail "
            f"{d['eal_tail_usd']/1e6:.1f}M)"
        )

    anchors = node_hazard_anchors(p.data_processed / "hazard_scores.csv")
    growth = {
        node: hazard_growth_path(a, PROJECT_START_YEAR, HORIZON_YEARS,
                                 HAZARD_REFERENCE_YEAR)
        for node, a in anchors.items()
    }
    for node, path in sorted(growth.items()):
        log.info(f"  hazard growth {node}: year1={path[0]:.3f} year25={path[-1]:.3f}")

    rows, mc_rows = [], []
    for i, opt in enumerate(DEFAULT_OPTIONS):
        annual_loss = annual_by_node.get(opt.node, 0.0)
        path = growth.get(opt.node)
        rp_range = return_period_scale_range(opt.node)
        mult_range = multiplier_scale_range(stress, opt.node)

        for j, dr in enumerate(DISCOUNT_RATES):
            # static-risk variant, comparable with the first release
            rows.append(bcr(opt, annual_loss, horizon_years=HORIZON_YEARS,
                            discount_rate=dr))
            # rising-risk variant, consistent with the paper's own projections
            rows.append(bcr(opt, annual_loss, horizon_years=HORIZON_YEARS,
                            discount_rate=dr, growth_path=path))

            # A distinct seed per option and discount rate. Reusing one seed
            # gives every option the same parameter percentiles and makes
            # cross-option comparisons share a single random path.
            mc_rows.append(bcr_monte_carlo(
                opt, annual_loss, horizon_years=HORIZON_YEARS, discount_rate=dr,
                n_iterations=10000, random_seed=1000 + 10 * i + j,
                return_period_scale_range=rp_range,
                multiplier_range=mult_range,
                growth_path=path,
            ))

    out = pd.DataFrame(rows)
    out.to_csv(p.data_processed / "adaptation_bcr_by_node.csv",
               index=False, encoding="utf-8")
    mc_df = pd.DataFrame(mc_rows)
    mc_df.to_csv(p.data_processed / "adaptation_bcr_monte_carlo.csv",
                 index=False, encoding="utf-8")

    eal_rows = [
        {"node": node, "expected_annual_loss_usd": d["eal_usd"],
         "eal_interpolated_usd": d["eal_interpolated_usd"],
         "eal_tail_usd": d["eal_tail_usd"], "n_severity_points": d["n_points"],
         "smallest_modelled_loss_usd": d["smallest_modelled_loss_usd"],
         "method": d["method"]}
        for node, d in sorted(eal_detail.items())
    ]
    pd.DataFrame(eal_rows).to_csv(
        p.data_processed / "expected_annual_loss_by_node.csv",
        index=False, encoding="utf-8")

    log.info("BCR at 5 percent discount rate, static versus rising benefits:")
    for _, r in out[out["discount_rate"] == 0.05].iterrows():
        log.info(f"  {r['node']} [{r['benefit_growth']}]: BCR={r['bcr']:.2f} "
                 f"NPV=USD {r['npv_usd']/1e6:.1f}M")

    log.info("Monte Carlo at 5 percent, all parameters sampled:")
    for _, r in mc_df[mc_df["discount_rate"] == 0.05].iterrows():
        log.info(f"  {r['node']}: median={r['bcr_median']:.2f} "
                 f"P(BCR>1)={r['prob_bcr_above_1']:.2f} "
                 f"p05-p95=[{r['bcr_p05']:.2f}, {r['bcr_p95']:.2f}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
