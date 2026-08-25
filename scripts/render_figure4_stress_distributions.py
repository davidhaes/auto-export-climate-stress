"""Render Figure 4: Stress test loss distributions across scenarios."""
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.viz import palette as pal

p = get_paths()
df = pd.read_csv(p.data_processed / "stress_test_simulation.csv")

# Sort by central estimate descending
df = df.sort_values("estimated_loss_usd", ascending=True)

# Pretty labels
shock_labels = {
    "port_priok_close_7d": "Port Priok closure (7d)",
    "port_priok_close_14d": "Port Priok closure (14d)",
    "port_priok_close_30d": "Port Priok closure (30d)",
    "port_patimban_close_14d": "Port Patimban closure (14d)",
    "plant_flood_kiic": "Plant flood KIIC (14d)",
    "plant_flood_mm2100": "Plant flood MM2100 (14d)",
    "compound_buyer_phl_vnm": "Buyer demand drop PHL+VNM",
    "compound_priok_plus_phl": "Compound: Priok + PHL demand",
    "corridor_priok_disrupt_7d": "Corridor Priok disruption (7d)",
    "corridor_patimban_disrupt_7d": "Corridor Patimban disruption (7d)",
}

# Color by type
type_colors = {
    "port_closure": pal.CATEGORY[0],
    "plant_flood": pal.CATEGORY[1],
    "demand_shock": pal.CATEGORY[4],
    "compound_event": pal.CATEGORY[3],
    "corridor_disruption": pal.CATEGORY[2],
}

df["label"] = df["shock"].map(shock_labels)
df["color"] = df["shock_type"].map(type_colors)

# Convert to millions
df["central_M"] = df["estimated_loss_usd"] / 1e6
df["p05_M"] = df["estimated_loss_p05"] / 1e6
df["p95_M"] = df["estimated_loss_p95"] / 1e6

fig, ax = plt.subplots(figsize=(10, 6), dpi=300)

y_pos = np.arange(len(df))
err_low = df["central_M"] - df["p05_M"]
err_high = df["p95_M"] - df["central_M"]

ax.barh(y_pos, df["central_M"],
        xerr=[err_low, err_high],
        color=df["color"], edgecolor=pal.INK, linewidth=0.8,
        error_kw={"capsize": 5, "elinewidth": 1.2, "ecolor": "#333333"},
        alpha=0.85)

# Value labels
for i, (c, p95) in enumerate(zip(df["central_M"], df["p95_M"])):
    ax.text(p95 + 15, i, f"{c:.0f}", va="center", fontsize=9, fontweight="bold")

ax.set_yticks(y_pos)
ax.set_yticklabels(df["label"], fontsize=9)
ax.set_xlabel("Estimated total loss (USD million)\nError bars: 5th to 95th percentile from Monte Carlo over cascading multiplier range",
              fontsize=9)
ax.set_xlim(0, df["p95_M"].max() * 1.18)
ax.grid(axis="x", linestyle=":", alpha=0.5)
ax.set_axisbelow(True)

# Legend for shock types
from matplotlib.patches import Patch
legend_items = [Patch(facecolor=c, edgecolor=pal.INK, label=t.replace("_", " ").title())
                for t, c in type_colors.items()]
ax.legend(handles=legend_items, loc="lower right",
          fontsize=8, frameon=True, edgecolor=pal.FRAME, title="Shock type")

plt.tight_layout()
# Anchor on the project root rather than the working directory. A bare
# relative path silently writes into scripts/manuscript/figures when the
# script is run from the scripts folder, which is how two stale figures
# ended up there in July.
out = p.root / "manuscript" / "figures" / "figure_4_stress_distributions.png"
plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
plt.close()
print(f"Saved: {out}")
