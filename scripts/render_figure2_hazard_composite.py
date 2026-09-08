"""Render Figure 2: Hazard composite per node comparing baseline and RCP 8.5 2050."""
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.viz import palette as pal

pal.use_manuscript_style()

p = get_paths()
hz = pd.read_csv(p.data_processed / "hazard_scores.csv")

# Worst-of hazard score per node per scenario-horizon
agg = hz.groupby(["node", "scenario", "horizon"], as_index=False)["score"].max()

baseline = agg[agg["scenario"] == "baseline"].set_index("node")["score"]
rcp85_2050 = agg[(agg["scenario"] == "rcp85") & (agg["horizon"] == 2050)].set_index("node")["score"]

nodes_order = ["plant_kiic", "plant_mm2100", "corridor_priok",
               "corridor_patimban", "port_tanjung_priok", "port_patimban"]
node_labels = ["KIIC plant", "MM2100 plant", "Corridor Priok",
               "Corridor Patimban", "Tanjung Priok port", "Patimban port"]

base_vals = [baseline.get(n, 0) for n in nodes_order]
fut_vals = [rcp85_2050.get(n, 0) for n in nodes_order]

x = np.arange(len(nodes_order))
width = 0.38

fig, ax = plt.subplots(figsize=(9, 5.5), dpi=300)
# A legend entry reading "(see note)" points at a note that is no longer in
# the image, and a legend label should name the series, not instruct the
# reader. The caveat lives in the caption.
b1 = ax.bar(x - width/2, base_vals, width, label="Baseline",
            color=pal.SCENARIO["baseline"], edgecolor=pal.INK, linewidth=0.8)
b2 = ax.bar(x + width/2, fut_vals, width, label="RCP 8.5 / SSP5-8.5 at 2050",
            color=pal.SCENARIO["rcp85"], edgecolor=pal.INK, linewidth=0.8)

for bars in [b1, b2]:
    for bar in bars:
        h = bar.get_height()
        if h > 0.01:
            ax.text(bar.get_x() + bar.get_width()/2., h + 0.015,
                    f"{h:.2f}", ha="center", va="bottom", fontsize=8)

ax.set_ylabel("Worst-of normalized hazard score", fontsize=10)
ax.set_xticks(x)
ax.set_xticklabels(node_labels, rotation=20, ha="right", fontsize=9)
ax.set_ylim(0, 1.10)
ax.axhline(0.5, color=pal.GRID, linestyle=":", linewidth=0.8, alpha=0.7)
ax.text(len(nodes_order) - 0.5, 0.51, "Moderate hazard (0.5)",
        fontsize=8, color="#666666", ha="right")
ax.legend(loc="upper right", frameon=True, fontsize=9, edgecolor=pal.FRAME)
ax.grid(axis="y", linestyle=":", alpha=0.5)
ax.set_axisbelow(True)

plt.tight_layout()
# Anchor on the project root rather than the working directory. A bare
# relative path silently writes into scripts/manuscript/figures when the
# script is run from the scripts folder, which is how two stale figures
# ended up there in July.
out = p.root / "manuscript" / "figures" / "figure_2_hazard_composite.png"
out.parent.mkdir(parents=True, exist_ok=True)
# Explanatory text lives in the manuscript caption, not burned into
# the image. The journal asks authors to keep text in artwork to a
# minimum, and caption text stays editable at proof stage.

plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
plt.close()
print(f"Saved: {out}")
