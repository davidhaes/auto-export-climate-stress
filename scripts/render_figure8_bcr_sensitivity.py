# Save as: scripts/render_figure8_bcr_sensitivity.py
"""Render Figure 8: BCR sensitivity to discount rate."""
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.viz import palette as pal

pal.use_manuscript_style()

p = get_paths()
df = pd.read_csv(p.data_processed / "adaptation_bcr_monte_carlo.csv")

node_labels = {
    "port_tanjung_priok": "Tanjung Priok\n(elevation)",
    "port_patimban": "Patimban\n(elevation)",
    "plant_kiic": "KIIC\n(drainage)",
    "plant_mm2100": "MM2100\n(drainage)",
    "corridor_priok": "Corridor Priok",
    "corridor_patimban": "Corridor Patimban",
}
df["label"] = df["node"].map(node_labels)

# Order nodes by median BCR at 5% rate
order_df = df[df["discount_rate"] == 0.05].sort_values("bcr_median", ascending=True)
node_order = order_df["node"].tolist()

fig, ax = plt.subplots(figsize=(10, 6.5), dpi=300)

rate_colors = pal.DISCOUNT
rate_offsets = {0.03: -0.25, 0.05: 0, 0.08: 0.25}
rate_labels = {0.03: "3% discount rate", 0.05: "5% discount rate", 0.08: "8% discount rate"}

for rate in [0.03, 0.05, 0.08]:
    sub = df[df["discount_rate"] == rate].set_index("node").reindex(node_order)
    y_pos = np.arange(len(node_order)) + rate_offsets[rate]

    err_low = sub["bcr_median"] - sub["bcr_p05"]
    err_high = sub["bcr_p95"] - sub["bcr_median"]

    ax.errorbar(sub["bcr_median"], y_pos,
                xerr=[err_low, err_high],
                fmt="o", color=rate_colors[rate], ecolor=rate_colors[rate],
                elinewidth=1.4, capsize=4, markersize=8,
                markeredgecolor=pal.INK, markeredgewidth=0.6,
                label=rate_labels[rate], alpha=0.85)

ax.axvline(1.0, color="#444444", linestyle="--", linewidth=1.3,
           label="Cost-benefit threshold")

ax.set_yticks(np.arange(len(node_order)))
ax.set_yticklabels([node_labels[n] for n in node_order], fontsize=9)
ax.set_xlabel("Benefit-Cost Ratio (BCR)\nPoint: median; whiskers: 5th to 95th percentile from Monte Carlo",
              fontsize=9)
ax.set_xlim(0, max(df["bcr_p95"].max(), 3.0) * 1.05)
ax.grid(axis="x", linestyle=":", alpha=0.5)
ax.set_axisbelow(True)
ax.legend(loc="lower right", fontsize=9, frameon=True, edgecolor=pal.FRAME)

plt.tight_layout()
# Anchor on the project root rather than the working directory. A bare
# relative path silently writes into scripts/manuscript/figures when the
# script is run from the scripts folder, which is how two stale figures
# ended up there in July.
out = p.root / "manuscript" / "figures" / "figure_8_bcr_sensitivity.png"
plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
plt.close()
print(f"Saved: {out}")
