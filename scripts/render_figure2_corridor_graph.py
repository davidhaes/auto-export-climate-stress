"""Render the corridor network diagram from the current graph.

The previous version of this figure had no generating script. It was produced by
hand in June, before the network model was corrected, and it therefore showed the
1e8 USD per month placeholder on the plant edges: the value that bound the whole
max-flow solution and that Section 3.5 no longer describes. A figure with no
script cannot be checked against the data, so it is replaced by this one.

Capacities are read from `data/processed/corridor_graph.json`, the same file the
stress test consumes. Plant capacity is a node attribute enforced by node
splitting, so it is drawn on the node rather than on its outbound edges.

Output: manuscript/figures/figure_2_corridor_graph.png at 300 dpi
"""
from __future__ import annotations

import json
import sys

import matplotlib.lines as mlines
import matplotlib.pyplot as plt

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

log = get_logger("fig2")

from auto_export_climate.viz import palette as pal

pal.use_manuscript_style()

COLOR = dict(pal.NODE)

LABEL = {
    "plant_kiic": "KIIC", "plant_mm2100": "MM2100",
    "corridor_priok": "Priok corridor",
    "corridor_patimban": "Patimban corridor",
    "port_tanjung_priok": "Tanjung Priok", "port_patimban": "Patimban",
}

# Explicit vertical order per column, Priok chain on top, so the two routes
# read left to right without their edges crossing.
ORDER = {
    "plant": ["plant_kiic", "plant_mm2100"],
    "corridor": ["corridor_priok", "corridor_patimban"],
    "port": ["port_tanjung_priok", "port_patimban"],
    "buyer": ["buyer_PHL", "buyer_VNM", "buyer_SAU", "buyer_THA",
              "buyer_MEX", "buyer_AUS"],
}

# left to right by node type, vertical position set per column
COLUMN = {"plant": 0.0, "corridor": 1.0, "port": 2.0, "buyer": 3.0}


def usd(x: float) -> str:
    return f"{x/1e6:,.0f}"


def main() -> int:
    p = get_paths()
    g = json.loads((p.data_processed / "corridor_graph.json").read_text("utf-8"))
    nodes = {n["id"]: n for n in g["nodes"]}
    edges = g["edges"]

    by_type: dict[str, list[str]] = {}
    for nid, n in nodes.items():
        by_type.setdefault(n["type"], []).append(nid)

    pos = {}
    for ntype, ids in by_type.items():
        ordered = [n for n in ORDER.get(ntype, []) if n in ids]
        ordered += [n for n in sorted(ids) if n not in ordered]
        n = len(ordered)
        for i, nid in enumerate(ordered):
            y = 0.5 if n == 1 else 0.92 - 0.84 * i / (n - 1)
            pos[nid] = (COLUMN[ntype], y)

    fig, ax = plt.subplots(figsize=(11.5, 7.0), dpi=300)

    max_cap = max(e["capacity_usd_month"] for e in edges) or 1.0
    for e in edges:
        if e["src"] not in pos or e["dst"] not in pos:
            continue
        x1, y1 = pos[e["src"]]
        x2, y2 = pos[e["dst"]]
        cap = e["capacity_usd_month"]
        lw = 0.8 + 5.0 * (cap / max_cap) ** 0.6
        ax.plot([x1, x2], [y1, y2], color=pal.GRID, lw=lw,
                alpha=0.55, zorder=1, solid_capstyle="round")

    # capacity labels on the corridor-to-port edges, which are the ones the
    # stress test binds against after plant capacity
    for e in edges:
        if nodes[e["src"]]["type"] == "corridor" and nodes[e["dst"]]["type"] == "port":
            x1, y1 = pos[e["src"]]
            x2, y2 = pos[e["dst"]]
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 - 0.05,
                    f"{usd(e['capacity_usd_month'])} M/mo",
                    ha="center", va="top", fontsize=8, color="#333333",
                    bbox=dict(boxstyle="round,pad=0.22", facecolor="white",
                              edgecolor="#CCCCCC", linewidth=0.5, alpha=0.92),
                    zorder=6)

    for nid, (x, y) in pos.items():
        ntype = nodes[nid]["type"]
        if ntype == "buyer":
            ax.scatter([x], [y], s=210, c=COLOR[ntype], edgecolors=pal.INK,
                       linewidths=0.8, zorder=4)
            ax.text(x + 0.09, y, nodes[nid]["iso3"], ha="left", va="center",
                    fontsize=9, zorder=5)
            continue
        ax.scatter([x], [y], s=430, c=COLOR[ntype], edgecolors=pal.INK,
                   linewidths=1.0, zorder=4, alpha=0.95)
        cap = nodes[nid].get("capacity_usd_month")
        text = LABEL.get(nid, nid)
        if cap:
            text = text + chr(10) + f'{usd(cap)} M/mo'
        ax.text(x, y + 0.055, text, ha="center", va="bottom",
                fontsize=8.5, color="#222222", zorder=6,
                bbox=dict(boxstyle="round,pad=0.24", facecolor="white",
                          edgecolor="#CCCCCC", linewidth=0.5, alpha=0.94))

    for ntype, x in COLUMN.items():
        ax.text(x, 1.13, ntype.capitalize(), ha="center", va="bottom",
                fontsize=10.5, fontweight="bold", color="#333333")

    # Circular handles, because every node on the diagram is drawn as a
    # circle. Square swatches would describe a mark that is not there.
    ax.legend(handles=[mlines.Line2D([], [], linestyle="none", marker="o",
                                     markersize=9, markerfacecolor=c,
                                     markeredgecolor=pal.INK,
                                     markeredgewidth=0.8,
                                     label=t.capitalize())
                       for t, c in COLOR.items()],
              loc="upper center", frameon=True, fontsize=9, ncol=4,
              bbox_to_anchor=(0.5, 0.03), borderaxespad=0.0)

    ax.set_xlim(-0.42, 3.42)
    ax.set_ylim(-0.12, 1.20)
    ax.axis("off")
    # Elsevier puts the figure title in the caption, not in the artwork, so
# every figure in this manuscript carries axis and panel labels only.
    # Explanatory text lives in the manuscript caption, not burned into
    # the image. The journal asks authors to keep text in artwork to a
    # minimum, and caption text stays editable at proof stage.

    out = p.root / "manuscript" / "figures" / "figure_2_corridor_graph.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    log.info(f"saved {out.name}")
    for nid, n in nodes.items():
        if n.get("capacity_usd_month"):
            log.info(f"  {nid}: capacity {usd(n['capacity_usd_month'])} M/month")
    return 0


if __name__ == "__main__":
    sys.exit(main())
