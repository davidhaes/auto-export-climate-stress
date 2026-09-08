"""Render Figure 5: BCR probability distributions for adaptation options."""
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.viz import palette as pal

pal.use_manuscript_style()

p = get_paths()
df = pd.read_csv(p.data_processed / "adaptation_bcr_monte_carlo.csv")
df = df[df["discount_rate"] == 0.05].copy()

node_labels = {
    "port_tanjung_priok": "Tanjung Priok\n(elevation)",
    "port_patimban": "Patimban\n(elevation)",
    "plant_kiic": "KIIC\n(drainage)",
    "plant_mm2100": "MM2100\n(drainage)",
    "corridor_priok": "Corridor Priok\n(redundancy)",
    "corridor_patimban": "Corridor Patimban\n(redundancy)",
}
df["label"] = df["node"].map(node_labels)
df = df.sort_values("bcr_median", ascending=True)

fig, ax = plt.subplots(figsize=(10, 6), dpi=300)

y_pos = np.arange(len(df))

# Build box-and-whisker manually from the percentile fields
for i, (_, row) in enumerate(df.iterrows()):
    p05 = row["bcr_p05"]
    p95 = row["bcr_p95"]
    median = row["bcr_median"]

    # Color based on P(BCR>1)
    prob = row["prob_bcr_above_1"]
    # P(BCR>1) is ordered, so it takes the ordered orange-to-blue scale
    # rather than a red-green traffic light, which is the least accessible
    # pair for readers with colour vision deficiency.
    if prob > 0.5:
        color = pal.ORDINAL_3[2]
    elif prob > 0.2:
        color = pal.ORDINAL_3[1]
    else:
        color = pal.ORDINAL_3[0]

    # Whisker box: p5 to p95 range
    ax.barh(i, p95 - p05, left=p05, height=0.5,
            color=color, edgecolor=pal.INK, linewidth=0.8, alpha=0.75)
    # Median marker
    ax.plot([median, median], [i - 0.28, i + 0.28],
            color="#222222", lw=2.5, zorder=10)

    # Probability label on right
    ax.text(p95 + 0.08, i, f"P>1: {prob:.2f}",
            va="center", fontsize=8, fontweight="bold", color="#333333")

# Vertical reference line at BCR = 1
ax.axvline(1.0, color="#444444", linestyle="--", linewidth=1.2, alpha=0.8,
           label="Cost-benefit threshold (BCR = 1)")

ax.set_yticks(y_pos)
ax.set_yticklabels(df["label"], fontsize=9)
ax.set_xlabel("Benefit-Cost Ratio (BCR) at 5% discount rate", fontsize=10)
ax.set_xlim(0, df["bcr_p95"].max() * 1.30)
ax.grid(axis="x", linestyle=":", alpha=0.5)
ax.set_axisbelow(True)
ax.legend(loc="lower right", fontsize=9, frameon=True, edgecolor="#666666")

# Color legend
from matplotlib.patches import Patch

color_legend = [
    Patch(facecolor=pal.ORDINAL_3[2], edgecolor=pal.INK, alpha=0.75,
          label="Likely cost-effective (P > 0.5)"),
    Patch(facecolor=pal.ORDINAL_3[1], edgecolor=pal.INK, alpha=0.75,
          label="Borderline (0.2 ≤ P ≤ 0.5)"),
    Patch(facecolor=pal.ORDINAL_3[0], edgecolor=pal.INK, alpha=0.75,
          label="Unlikely (P < 0.2)"),
]
ax.legend(handles=color_legend + [
    plt.Line2D([0], [0], color="#444444", linestyle="--", lw=1.2,
               label="BCR = 1 threshold")
], loc="lower right", fontsize=8, frameon=True, edgecolor="#666666")

plt.tight_layout()
# Anchor on the project root rather than the working directory. A bare
# relative path silently writes into scripts/manuscript/figures when the
# script is run from the scripts folder, which is how two stale figures
# ended up there in July.
out = p.root / "manuscript" / "figures" / "figure_5_bcr_distributions.png"
plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
plt.close()
print(f"Saved: {out}")
