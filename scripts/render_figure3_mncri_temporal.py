"""MN-CRI trajectories per corridor and scenario.

Three corrections against the earlier version of this figure.

The baseline was drawn on the same axes at a notional year 2020, which invites
precisely the comparison the study forbids: the baseline flood layers differ from
the projections in forcing and in subsidence convention, so a baseline-to-future
difference is not a climate signal. It is now shown as a reference band with its
own label rather than as a point on the trajectory.

The y limit was hardcoded at 0.55, which clipped the RCP 8.5 2050 point once
threshold calibration raised it to 0.558. The limit now follows the data.

Scenario labels carry the dual pathway naming, because the flood layers are
CMIP5-RCP and the climate indices are CMIP6-SSP.

Output: manuscript/figures/figure_3_mncri_temporal.png at 300 dpi
"""
from __future__ import annotations

import sys

import matplotlib.pyplot as plt
import pandas as pd

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.viz import palette as pal

log = get_logger("fig_mncri")

CORRIDORS = [("Karawang_to_Priok", "Karawang to Tanjung Priok"),
             ("Karawang_to_Patimban", "Karawang to Patimban")]
SERIES = [
    ("rcp45", "RCP 4.5 / SSP2-4.5", pal.SCENARIO["rcp45"], "s", "--"),
    ("rcp85", "RCP 8.5 / SSP5-8.5", pal.SCENARIO["rcp85"], "^", "-"),
]


def main() -> int:
    p = get_paths()
    df = pd.read_csv(p.data_processed / "mncri_by_corridor.csv")
    future = df[df["scenario"] != "baseline"]
    baseline = df[df["scenario"] == "baseline"].set_index("corridor")["mn_cri"]

    ymax = max(future["mn_cri"].max(), baseline.max()) * 1.18

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8), dpi=300, sharey=True)

    for ax, (key, label) in zip(axes, CORRIDORS):
        sub = future[future["corridor"] == key]
        for scn, scn_label, color, marker, ls in SERIES:
            d = sub[sub["scenario"] == scn].sort_values("horizon")
            ax.plot(d["horizon"], d["mn_cri"], color=color, marker=marker,
                    markersize=9, linewidth=2.0, linestyle=ls, label=scn_label,
                    markeredgecolor=pal.INK, markeredgewidth=0.8)

        b = float(baseline.loc[key])
        ax.axhline(b, color=pal.GRID, linewidth=1.2, linestyle=(0, (4, 3)),
                   zorder=1)
        ax.text(2050, b, f" baseline {b:.3f}", color="#555555", fontsize=8,
                va="bottom", ha="right")

        ax.set_title(label, fontsize=11, fontweight="bold")
        ax.set_xlabel("Horizon (year)", fontsize=10)
        ax.set_xticks([2030, 2040, 2050])
        ax.set_ylim(0, ymax)
        ax.grid(linestyle=":", alpha=0.5)
        ax.set_axisbelow(True)
        ax.legend(loc="upper left", fontsize=9, frameon=True,
                  edgecolor=pal.FRAME)

    axes[0].set_ylabel("Multi-Node Climate Risk Index", fontsize=10)
    # Explanatory text lives in the manuscript caption, not burned into
    # the image. The journal asks authors to keep text in artwork to a
    # minimum, and caption text stays editable at proof stage.

    plt.tight_layout()
    out = p.root / "manuscript" / "figures" / "figure_3_mncri_temporal.png"
    plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close()
    log.info(f"saved {out.name}, y limit {ymax:.3f}, "
             f"max plotted {future['mn_cri'].max():.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
