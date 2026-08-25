"""Table 10: which parameter dominates benefit-cost ratio uncertainty.

Rewritten in two respects.

First, the avoided-loss figures are read from
`data/processed/expected_annual_loss_by_node.csv` rather than copied by hand
from `findings.json`. The previous version carried six hardcoded numbers under a
comment instructing the reader not to duplicate the source of truth, and it fell
out of date the moment the pipeline changed.

Second, the return period is included as a sensitivity dimension. Omitting it is
why the previous table concluded that capex dominates: capex spans roughly a
factor of three across its literature range, while the assumed return periods
span a factor of 15 in `RETURN_PERIOD_RANGES`, and avoided loss is inversely
proportional to the return period. The cascading multiplier is included for the
same reason.

Each row varies one parameter across its range while holding the others at their
central values, and reports the resulting spread in BCR.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from auto_export_climate.econ.cost_benefit import DEFAULT_OPTIONS, npv
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_adaptation import (  # noqa: E402
    DISCOUNT_RATES, HORIZON_YEARS, multiplier_scale_range,
    return_period_scale_range,
)

log = get_logger("table10")

NODE_LABEL = {
    "port_tanjung_priok": "Tanjung Priok port",
    "port_patimban": "Patimban port",
    "plant_kiic": "KIIC plant",
    "plant_mm2100": "MM2100 plant",
    "corridor_priok": "Corridor Priok",
    "corridor_patimban": "Corridor Patimban",
}

CENTRAL_DISCOUNT_RATE = 0.05


def bcr_at(capex: float, opex_pct: float, rr: float, annual_loss: float,
           horizon: int = HORIZON_YEARS,
           discount_rate: float = CENTRAL_DISCOUNT_RATE) -> float:
    benefits = [annual_loss * rr] * horizon
    costs = [capex] + [capex * opex_pct] * (horizon - 1)
    pv_c = npv(costs, discount_rate)
    return npv(benefits, discount_rate) / pv_c if pv_c > 0 else float("nan")


def main() -> int:
    p = get_paths()
    eal_path = p.data_processed / "expected_annual_loss_by_node.csv"
    stress_path = p.data_processed / "stress_test_simulation.csv"
    if not eal_path.exists():
        log.error("expected_annual_loss_by_node.csv missing, run evaluate_adaptation.py")
        return 1
    eal = pd.read_csv(eal_path).set_index("node")["expected_annual_loss_usd"].to_dict()
    stress = pd.read_csv(stress_path) if stress_path.exists() else pd.DataFrame()

    rows = []
    for opt in DEFAULT_OPTIONS:
        annual_loss = float(eal.get(opt.node, 0.0))
        if annual_loss <= 0:
            continue
        opex_pct_central = opt.opex_usd_year / opt.capex_usd
        central = bcr_at(opt.capex_usd, opex_pct_central, opt.risk_reduction,
                         annual_loss)

        spreads = {}
        lo = bcr_at(opt.capex_usd_range[0], opex_pct_central,
                    opt.risk_reduction, annual_loss)
        hi = bcr_at(opt.capex_usd_range[1], opex_pct_central,
                    opt.risk_reduction, annual_loss)
        spreads["capex"] = abs(lo - hi)

        lo = bcr_at(opt.capex_usd, opex_pct_central,
                    opt.risk_reduction_range[0], annual_loss)
        hi = bcr_at(opt.capex_usd, opex_pct_central,
                    opt.risk_reduction_range[1], annual_loss)
        spreads["risk reduction"] = abs(lo - hi)

        lo = bcr_at(opt.capex_usd, opt.opex_pct_capex_range[0],
                    opt.risk_reduction, annual_loss)
        hi = bcr_at(opt.capex_usd, opt.opex_pct_capex_range[1],
                    opt.risk_reduction, annual_loss)
        spreads["opex"] = abs(lo - hi)

        rp_rng = return_period_scale_range(opt.node)
        if rp_rng:
            # avoided loss is inversely proportional to the return period
            lo = bcr_at(opt.capex_usd, opex_pct_central, opt.risk_reduction,
                        annual_loss / rp_rng[1])
            hi = bcr_at(opt.capex_usd, opex_pct_central, opt.risk_reduction,
                        annual_loss / rp_rng[0])
            spreads["return period"] = abs(hi - lo)

        mult_rng = multiplier_scale_range(stress, opt.node) if not stress.empty else None
        if mult_rng:
            lo = bcr_at(opt.capex_usd, opex_pct_central, opt.risk_reduction,
                        annual_loss * mult_rng[0])
            hi = bcr_at(opt.capex_usd, opex_pct_central, opt.risk_reduction,
                        annual_loss * mult_rng[1])
            spreads["cascading multiplier"] = abs(hi - lo)

        dominant = max(spreads, key=spreads.get)
        row = {
            "Node": NODE_LABEL.get(opt.node, opt.node),
            "BCR (central)": round(central, 2),
            "Annual avoided loss (USD M)": round(annual_loss / 1e6, 1),
        }
        for k in ("capex", "risk reduction", "opex", "return period",
                  "cascading multiplier"):
            row[f"BCR spread, {k}"] = round(spreads[k], 2) if k in spreads else None
        row["Dominant parameter"] = dominant
        rows.append(row)

    out = pd.DataFrame(rows)
    dest = p.root / "manuscript" / "tables" / "table_10_parameter_sensitivity.csv"
    dest.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(dest, index=False, encoding="utf-8")
    log.info(f"wrote {dest.name} at a {CENTRAL_DISCOUNT_RATE:.0%} discount rate")
    log.info("\n" + out.to_string(index=False))
    log.info(f"discount rates available in the BCR outputs: {DISCOUNT_RATES}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
