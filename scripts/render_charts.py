from __future__ import annotations

import sys

import matplotlib.pyplot as plt
import pandas as pd

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.viz.charts import (
    bcr_heatmap, coef_plot, fan_chart_export_at_risk, tornado_node_contribution,
)

log = get_logger("charts")


def derive_export_at_risk(mn_cri_df: pd.DataFrame) -> pd.DataFrame:
    """Translate MN-CRI to export-at-risk percentage.

    Heuristic mapping: at MN-CRI=0 -> 0% at risk, at MN-CRI=1 -> 50% at risk
    (cap chosen so that interpretation stays conservative). The full mapping is
    documented in methodology.md as a transparent assumption.
    """
    if mn_cri_df.empty:
        return pd.DataFrame()
    df = mn_cri_df.copy()
    df["value_at_risk_pct"] = df["mn_cri"].clip(0, 1) * 50.0
    df["year"] = df["horizon"].replace({0: 2025})
    rolled = df.groupby(["scenario", "year"], as_index=False)["value_at_risk_pct"].mean()
    return rolled


def chart_fan() -> None:
    p = get_paths()
    mn = pd.read_csv(p.data_processed / "mncri_by_corridor.csv")
    df = derive_export_at_risk(mn)
    if df.empty:
        log.warning("fan chart skipped, no MN-CRI data")
        return
    fig, ax = plt.subplots(figsize=(8, 5), dpi=300)
    fan_chart_export_at_risk(df, ax=ax)
    ax.set_title("Export-at-Risk Trajectory by Scenario", loc="left", fontweight="bold")
    ax.set_xlim(2025, 2050)
    fig.tight_layout()
    out = p.figures / "fan_export_at_risk.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    log.info(f"saved {out.name}")


def chart_tornado() -> None:
    p = get_paths()
    files = list(p.data_processed.glob("mncri_decomposition_*.csv"))
    if not files:
        log.warning("no MN-CRI decomposition files")
        return
    frames = []
    for f in files:
        d = pd.read_csv(f)
        d = d[(d["scenario"] == "rcp85") & (d["horizon"] == 2050)]
        frames.append(d)
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if df.empty:
        log.warning("tornado skipped, no rcp85 2050 rows")
        return
    grouped = df.groupby("node", as_index=False)["contribution"].sum()
    fig, ax = plt.subplots(figsize=(8, 5), dpi=300)
    tornado_node_contribution(grouped, ax=ax)
    ax.set_title("Node Contribution to MN-CRI (RCP 8.5, 2050)",
                 loc="left", fontweight="bold")
    fig.tight_layout()
    out = p.figures / "tornado_node_contribution.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    log.info(f"saved {out.name}")


def chart_panel_coef() -> None:
    p = get_paths()
    f = p.data_processed / "panel_regression_results.csv"
    if not f.exists():
        log.warning("panel results missing")
        return
    df = pd.read_csv(f)
    # The results file now holds three specifications. Plot the primary one,
    # the aggregate time series with year and month-of-year effects, so the
    # figure and the headline finding refer to the same estimate.
    if "specification" in df.columns:
        primary = df[df["specification"] == "A_aggregate_timeseries"]
        df = primary if not primary.empty else df
    fig, ax = plt.subplots(figsize=(7, 4), dpi=300)
    coef_plot(df, ax=ax)
    ax.set_title(
        "Hazard exposure and monthly export value\n"
        "aggregate series, year and month-of-year effects, HAC standard errors",
        loc="left", fontweight="bold",
    )
    fig.tight_layout()
    out = p.figures / "panel_coefficients.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    log.info(f"saved {out.name}")


def chart_bcr_heat() -> None:
    p = get_paths()
    f = p.data_processed / "adaptation_bcr_by_node.csv"
    if not f.exists():
        log.warning("bcr file missing")
        return
    df = pd.read_csv(f)
    fig, ax = plt.subplots(figsize=(7, 5), dpi=300)
    bcr_heatmap(df, ax=ax)
    ax.set_title("BCR Sensitivity to Discount Rate", loc="left", fontweight="bold")
    fig.tight_layout()
    out = p.figures / "bcr_sensitivity_heatmap.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    log.info(f"saved {out.name}")


def main() -> int:
    p = get_paths()
    p.figures.mkdir(parents=True, exist_ok=True)
    chart_fan()
    chart_tornado()
    chart_panel_coef()
    chart_bcr_heat()
    return 0


if __name__ == "__main__":
    sys.exit(main())
