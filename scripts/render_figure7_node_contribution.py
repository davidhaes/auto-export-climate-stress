# Save as: scripts/render_figure7_node_contribution.py
"""Render Figure 7: Node level contribution to corridor MN-CRI."""
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.viz import palette as pal

p = get_paths()
priok = pd.read_csv(p.data_processed / "mncri_decomposition_Karawang_to_Priok.csv")
patimban = pd.read_csv(p.data_processed / "mncri_decomposition_Karawang_to_Patimban.csv")

# Filter to RCP 8.5 2040 (peak)
priok_peak = priok[(priok["scenario"] == "rcp85") & (priok["horizon"] == 2040)]
patimban_peak = patimban[(patimban["scenario"] == "rcp85") & (patimban["horizon"] == 2040)]

# Node labels
node_labels = {
    "plant_kiic": "KIIC plant",
    "plant_mm2100": "MM2100 plant",
    "corridor_priok": "Corridor (route)",
    "corridor_patimban": "Corridor (route)",
    "port_tanjung_priok": "Tanjung Priok port",
    "port_patimban": "Patimban port",
}

fig, axes = plt.subplots(1, 2, figsize=(12, 5.5), dpi=300, sharey=True)

for ax, df, corridor_name in zip(
        axes,
        [priok_peak, patimban_peak],
        ["Karawang to Tanjung Priok", "Karawang to Patimban"]
):
    df = df.copy().sort_values("contribution", ascending=True)
    df["label"] = df["node"].map(node_labels)

    # Node type colors
    node_type_colors = {
        "plant_kiic": pal.NODE["plant"],
        "plant_mm2100": pal.NODE["plant"],
        "corridor_priok": pal.NODE["corridor"],
        "corridor_patimban": pal.NODE["corridor"],
        "port_tanjung_priok": pal.NODE["port"],
        "port_patimban": pal.NODE["port"],
    }
    colors = [node_type_colors[n] for n in df["node"]]

    bars = ax.barh(df["label"], df["contribution"], color=colors,
                   edgecolor=pal.INK, linewidth=0.7, alpha=0.85)

    # Value labels
    for bar, val in zip(bars, df["contribution"]):
        ax.text(val + 0.003, bar.get_y() + bar.get_height() / 2,
                f"{val:.3f}", va="center", fontsize=9, fontweight="bold")

    total = df["contribution"].sum()
    ax.set_title(f"{corridor_name}\nTotal MN-CRI = {total:.3f}",
                 fontsize=11, fontweight="bold")
    ax.set_xlabel("Contribution to MN-CRI", fontsize=10)
    ax.set_xlim(0, max(priok_peak["contribution"].max(),
                       patimban_peak["contribution"].max()) * 1.20)
    ax.grid(axis="x", linestyle=":", alpha=0.5)
    ax.set_axisbelow(True)

# Shared legend
from matplotlib.patches import Patch

legend_elems = [
    Patch(facecolor=pal.NODE["plant"], edgecolor=pal.INK, alpha=0.85, label="Plant node"),
    Patch(facecolor=pal.NODE["corridor"], edgecolor=pal.INK, alpha=0.85, label="Corridor node"),
    Patch(facecolor=pal.NODE["port"], edgecolor=pal.INK, alpha=0.85, label="Port node"),
]
fig.legend(handles=legend_elems, loc="lower center", ncol=3,
           fontsize=10, frameon=True, edgecolor=pal.FRAME,
           bbox_to_anchor=(0.5, 0.01))

# Elsevier puts the figure title in the caption, not in the artwork, so
# every figure in this manuscript carries axis and panel labels only.

plt.tight_layout(rect=[0, 0.06, 1, 1.0])
# Anchor on the project root rather than the working directory. A bare
# relative path silently writes into scripts/manuscript/figures when the
# script is run from the scripts folder, which is how two stale figures
# ended up there in July.
out = p.root / "manuscript" / "figures" / "figure_7_node_contribution.png"
plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
plt.close()
print(f"Saved: {out}")
