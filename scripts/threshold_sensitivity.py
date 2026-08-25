"""How much do the results depend on the choice of TXx normalization window?

The thresholds are now calibrated to the AOI historical distribution of the same
index, the median and 99th percentile from the CMIP6 historical experiment,
following the ETCCDI convention (Zhang et al., 2011). Earlier versions used a
placeholder window of 35 to 40 degrees C attributed to Sherwood and Huber (2010)
and Im et al. (2017); both are wet-bulb studies and TXx is a dry-bulb index, so
neither supported those values and both attributions were removed.

Calibration removes the citation problem but not the question of how much rests
on the window. This script re-runs the hazard normalization and the MN-CRI
across alternatives around the calibrated window, and reports how far the
corridor index and the node ranking move. The retired placeholder is kept as one
variant so the effect of calibrating is visible.

The piecewise-linear map is monotone, so within a single hazard the *ordering*
of nodes cannot change. What does change is the level of the heat score relative
to the flood and coastal scores, and because node hazard is a worst-of maximum
across hazards, that can change which hazard wins at a node and therefore the
node ranking within a corridor.

Output: data/processed/threshold_sensitivity.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from auto_export_climate.hazards import normalize as nz
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compute_mncri import (  # noqa: E402
    CORRIDORS, EXCLUDED_HAZARDS, VULNERABILITY,
)

log = get_logger("threshold_sens")

# Alternative TXx windows. The central case is the placeholder currently in use.
# The alternatives shift the window up and down and widen and narrow it, which
# is the space a percentile calibration could plausibly land in for a tropical
# lowland site where TXx sits in the mid-to-high 30s.
TXX_VARIANTS = {
    # Central case is the calibrated window: the AOI historical median and 99th
    # percentile of TXx from the CMIP6 historical experiment, per the ETCCDI
    # convention. The alternatives widen and shift it to test how much the
    # results depend on that calibration choice rather than on the data.
    "calibrated p50-p99": None,          # filled at runtime from normalize
    "wider, p50 to p99 + 1 C": None,
    "narrower, p50 + 0.5 to p99": None,
    "shifted up 1 C": None,
    "placeholder (35, 40)": (35.0, 40.0),
}


def rescore_heat(raw_txx: pd.Series, low: float, high: float) -> pd.Series:
    return pd.Series(nz.piecewise_linear(raw_txx.to_numpy(float), low, high),
                     index=raw_txx.index)


def main() -> int:
    p = get_paths()
    hz_path = p.data_processed / "hazard_scores.csv"
    if not hz_path.exists():
        log.error("hazard_scores.csv missing, run assess_hazards.py first")
        return 1
    hz = pd.read_csv(hz_path)

    # Recover the raw TXx value implied by the score under the thresholds that
    # produced it. The scores are clipped to [0, 1], so any node sitting at
    # exactly 0 or 1 cannot be inverted and is reported as censored.
    # Calibrate first so the central case is the calibrated window.
    nz.compute_regional_thresholds(p.data_raw / "cmip6")
    lo_c, hi_c = nz.CLIMATOLOGICAL_THRESHOLDS["heat_txx_c"]
    TXX_VARIANTS["calibrated p50-p99"] = (lo_c, hi_c)
    TXX_VARIANTS["wider, p50 to p99 + 1 C"] = (lo_c, hi_c + 1.0)
    TXX_VARIANTS["narrower, p50 + 0.5 to p99"] = (lo_c + 0.5, hi_c)
    TXX_VARIANTS["shifted up 1 C"] = (lo_c + 1.0, hi_c + 1.0)
    log.info(f"calibrated TXx window: ({lo_c:.2f}, {hi_c:.2f})")

    low0, high0 = lo_c, hi_c
    heat = hz[hz["hazard"] == "heat_txx"].copy()
    heat["raw_txx_c"] = low0 + heat["score"] * (high0 - low0)
    censored = int(((heat["score"] <= 0.0) | (heat["score"] >= 1.0)).sum())
    if censored:
        log.warning(
            f"{censored} of {len(heat)} heat scores are at a clip bound and "
            f"cannot be inverted exactly; their implied raw values are bounds"
        )

    node_type = {}
    for spec in CORRIDORS.values():
        for n in spec["nodes"]:
            node_type[n] = (
                "plant" if n.startswith("plant_")
                else "port" if n.startswith("port_")
                else "corridor"
            )

    other = hz[(hz["hazard"] != "heat_txx") & (~hz["hazard"].isin(EXCLUDED_HAZARDS))]

    rows = []
    for label, (low, high) in TXX_VARIANTS.items():
        h = heat.copy()
        h["score"] = rescore_heat(h["raw_txx_c"], low, high)
        combined = pd.concat([other, h], ignore_index=True)
        H = combined.groupby(["node", "scenario", "horizon"])["score"].max()

        for corr, spec in CORRIDORS.items():
            weights = dict(zip(spec["nodes"], spec["weights"]))
            for scenario, horizon in [("rcp45", 2050), ("rcp85", 2050),
                                      ("rcp85", 2030)]:
                total, contribs = 0.0, {}
                for node, w in weights.items():
                    key = (node, scenario, horizon)
                    if key not in H.index:
                        continue
                    c = w * float(H[key]) * VULNERABILITY[node_type[node]]
                    contribs[node] = c
                    total += c
                if not contribs:
                    continue
                top = max(contribs, key=contribs.get)
                rows.append({
                    "txx_variant": label,
                    "txx_low": low,
                    "txx_high": high,
                    "corridor": corr,
                    "scenario": scenario,
                    "horizon": horizon,
                    "mn_cri": round(total, 4),
                    "largest_node": top,
                    "largest_node_share": round(contribs[top] / total, 3),
                })

    out = pd.DataFrame(rows)
    dest = p.data_processed / "threshold_sensitivity.csv"
    out.to_csv(dest, index=False, encoding="utf-8")
    log.info(f"wrote {dest.name}: {len(out)} rows")

    log.info("MN-CRI across TXx variants, RCP 8.5 at 2050:")
    sub = out[(out["scenario"] == "rcp85") & (out["horizon"] == 2050)]
    piv = sub.pivot(index="txx_variant", columns="corridor", values="mn_cri")
    log.info("\n" + piv.to_string())

    log.info("largest contributing node across TXx variants, RCP 8.5 at 2050:")
    piv2 = sub.pivot(index="txx_variant", columns="corridor", values="largest_node")
    log.info("\n" + piv2.to_string())

    spread = sub.groupby("corridor")["mn_cri"].agg(["min", "max"])
    spread["range_pct_of_central"] = 100 * (spread["max"] - spread["min"]) / (
        sub[sub["txx_variant"].str.startswith("calibrated")]
        .set_index("corridor")["mn_cri"]
    )
    log.info("\n" + spread.round(3).to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
