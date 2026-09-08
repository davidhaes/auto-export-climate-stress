"""Render Figure 6: EM-DAT disaster events per year in the AOI region."""
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.viz import palette as pal

pal.use_manuscript_style()

p = get_paths()
df = pd.read_csv(p.data_raw / "emdat" / "emdat_aoi_events.csv")

# Aggregate by year and disaster type
counts = df.groupby(["start_year", "disaster_type"]).size().unstack(fill_value=0)
counts.index = counts.index.astype(int)

# Event type is categorical with no order, so it takes the shared
# colourblind-safe categorical sequence rather than a red-purple-blue mix.
type_colors = {
    "Flood": pal.CATEGORY[0],
    "Mass movement (wet)": pal.CATEGORY[2],
    "Storm": pal.CATEGORY[3],
}

fig, ax = plt.subplots(figsize=(10, 5), dpi=300)

types_in_data = [t for t in ["Flood", "Mass movement (wet)", "Storm"] if t in counts.columns]
bottom = np.zeros(len(counts))

for dtype in types_in_data:
    values = counts[dtype].values
    ax.bar(counts.index, values, bottom=bottom,
           color=type_colors[dtype], edgecolor=pal.INK, linewidth=0.5,
           label=dtype, width=0.7)
    bottom += values

# Total count labels on top
totals = counts.sum(axis=1).values
for i, (year, total) in enumerate(zip(counts.index, totals)):
    if total > 0:
        ax.text(year, total + 0.3, str(total),
                ha="center", va="bottom", fontsize=9, fontweight="bold")

ax.set_xlabel("Year", fontsize=10)
ax.set_ylabel("Number of disaster events in AOI region", fontsize=10)
ax.set_xticks(counts.index)
ax.tick_params(axis="x", rotation=0)
ax.set_ylim(0, max(totals) * 1.18)
ax.grid(axis="y", linestyle=":", alpha=0.5)
ax.set_axisbelow(True)
ax.legend(loc="upper left", fontsize=9, frameon=True, edgecolor=pal.FRAME,
          title="Event type")


plt.tight_layout()
# Anchor on the project root rather than the working directory. A bare
# relative path silently writes into scripts/manuscript/figures when the
# script is run from the scripts folder, which is how two stale figures
# ended up there in July.
out = p.root / "manuscript" / "figures" / "figure_6_emdat_timeline.png"
plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
plt.close()
print(f"Saved: {out}")
