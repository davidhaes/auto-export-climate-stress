from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .palette import DIVERGING_DELTA, SEQUENTIAL_HAZARD


def fan_chart_export_at_risk(df: pd.DataFrame, ax=None):
    """df expected columns: year, scenario, value_at_risk_pct."""
    if ax is None:
        _, ax = plt.subplots(figsize=(8, 5), dpi=300)
    pivot = df.pivot(index="year", columns="scenario", values="value_at_risk_pct").sort_index()
    if "rcp45" in pivot:
        ax.plot(pivot.index, pivot["rcp45"], label="RCP 4.5", linewidth=2.0, color="#1F77B4")
    if "rcp85" in pivot:
        ax.plot(pivot.index, pivot["rcp85"], label="RCP 8.5", linewidth=2.0, color="#B2182B")
    if {"rcp45", "rcp85"}.issubset(pivot.columns):
        ax.fill_between(pivot.index, pivot["rcp45"], pivot["rcp85"],
                        color="#B2182B", alpha=0.12, label="scenario spread")
    ax.set_xlabel("Year")
    ax.set_ylabel("Export-at-risk (%)")
    ax.grid(True, linestyle=":", linewidth=0.6, color="#999999")
    ax.legend(frameon=False, loc="upper left")
    return ax


def tornado_node_contribution(df: pd.DataFrame, ax=None):
    """df expected columns: node, contribution. Plots horizontal bars sorted desc."""
    if ax is None:
        _, ax = plt.subplots(figsize=(8, 5), dpi=300)
    df = df.sort_values("contribution", ascending=True)
    cmap = plt.get_cmap(SEQUENTIAL_HAZARD)
    norm = (df["contribution"] - df["contribution"].min())
    rng = df["contribution"].max() - df["contribution"].min()
    colors = cmap(0.3 + 0.6 * (norm / rng if rng > 0 else 0))
    ax.barh(df["node"], df["contribution"], color=colors, edgecolor="#333333", linewidth=0.4)
    ax.set_xlabel("Contribution to MN-CRI")
    ax.grid(True, axis="x", linestyle=":", linewidth=0.5)
    return ax


def coef_plot(df: pd.DataFrame, ax=None):
    """df from panel_regression_results.csv: variable, estimate, ci_lower, ci_upper, p_value."""
    if ax is None:
        _, ax = plt.subplots(figsize=(7, 4), dpi=300)
    df = df[df["variable"] != "const"].copy()
    df = df.sort_values("estimate")
    y = np.arange(len(df))
    err_low = df["estimate"] - df["ci_lower"]
    err_high = df["ci_upper"] - df["estimate"]
    colors = ["#B2182B" if p < 0.05 else "#888888" for p in df["p_value"]]
    ax.errorbar(df["estimate"], y, xerr=[err_low, err_high], fmt="o",
                ecolor="#444444", elinewidth=1.2, capsize=3, color="black")
    for yi, c in zip(y, colors):
        ax.scatter(df["estimate"].iloc[int(yi)], yi, color=c, s=40, zorder=3)
    ax.axvline(0.0, color="#999999", linewidth=0.8, linestyle="--")
    ax.set_yticks(y)
    ax.set_yticklabels(df["variable"])
    ax.set_xlabel("Coefficient (95% CI)")
    return ax


def bcr_heatmap(df: pd.DataFrame, ax=None):
    """df from adaptation_bcr_by_node.csv. Pivot to node x discount_rate."""
    if ax is None:
        _, ax = plt.subplots(figsize=(7, 5), dpi=300)
    pv = df.pivot_table(index="node", columns="discount_rate", values="bcr")
    im = ax.imshow(pv.values, cmap=DIVERGING_DELTA, vmin=0, vmax=max(2.0, np.nanmax(pv.values)))
    ax.set_xticks(range(len(pv.columns)))
    ax.set_xticklabels([f"{c*100:.0f}%" for c in pv.columns])
    ax.set_yticks(range(len(pv.index)))
    ax.set_yticklabels(pv.index)
    for i in range(pv.shape[0]):
        for j in range(pv.shape[1]):
            v = pv.values[i, j]
            if np.isfinite(v):
                ax.text(j, i, f"{v:.2f}", ha="center", va="center",
                        fontsize=8, color="black")
    ax.set_xlabel("Discount rate")
    ax.figure.colorbar(im, ax=ax, label="BCR")
    return ax
