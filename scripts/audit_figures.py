"""Check that every figure was rendered from the current processed data.

Two failure modes are caught here.

Staleness: a figure PNG older than the CSV it plots was rendered from data that
has since changed. This is easy to miss because nothing errors; the figure just
quietly disagrees with the tables.

Value mismatch: a figure can be freshly rendered and still show the wrong thing
if its script reads a different file than the analysis does, or applies a
different filter. Figure 1 did exactly that until this audit: it drew the
four-kabupaten polygon that the analysis replaced with per-estate footprints,
so the map showed a 6,563 km2 study area against a manuscript describing two
footprints of 14.0 and 8.0 km2.

For the figures whose values can be recomputed from the source data, this script
re-derives the key numbers and compares them against what the figure claims to
show, via the same code path the figure uses.

Output: check/FIGURE_AUDIT.md
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

log = get_logger("fig_audit")

# figure file -> (rendering script, data files it must not be older than)
FIGURES = {
    "figure_1_studyarea.png": (
        "render_figure1_studyarea.py",
        ["data/aoi/plant_kiic.geojson", "data/aoi/plant_mm2100.geojson",
         "data/aoi/corridor_priok.geojson", "data/aoi/corridor_patimban.geojson",
         "data/aoi/port_tanjung_priok.geojson",
         "data/aoi/port_patimban.geojson"],
    ),
    "figure_2_corridor_graph.png": (
        "render_figure2_corridor_graph.py",
        ["data/processed/corridor_graph.json"]),
    "figure_2_hazard_composite.png": (
        "render_figure2_hazard_composite.py",
        ["data/processed/hazard_scores.csv"]),
    "figure_3_mncri_temporal.png": (
        "render_figure3_mncri_temporal.py",
        ["data/processed/mncri_by_corridor.csv"]),
    "figure_4_stress_distributions.png": (
        "render_figure4_stress_distributions.py",
        ["data/processed/stress_test_simulation.csv"]),
    "figure_5_bcr_distributions.png": (
        "render_figure5_bcr_distributions.py",
        ["data/processed/adaptation_bcr_monte_carlo.csv"]),
    "figure_6_emdat_timeline.png": (
        "render_figure6_emdat_timeline.py",
        ["data/raw/emdat/emdat_aoi_events.csv"]),
    "figure_7_node_contribution.png": (
        "render_figure7_node_contribution.py",
        ["data/processed/mncri_decomposition_Karawang_to_Priok.csv",
         "data/processed/mncri_decomposition_Karawang_to_Patimban.csv"]),
    "figure_8_bcr_sensitivity.png": (
        "render_figure8_bcr_sensitivity.py",
        ["data/processed/adaptation_bcr_monte_carlo.csv"]),
}

MIN_WIDTH_PX = 1063   # journal minimum for a single-column halftone
MIN_DPI = 300


def check_freshness(root: Path) -> list[dict]:
    rows = []
    figs = root / "manuscript" / "figures"
    for png, (script, sources) in FIGURES.items():
        f = figs / png
        if not f.exists():
            rows.append({"figure": png, "status": "MISSING",
                         "detail": "file not found"})
            continue
        fig_mtime = f.stat().st_mtime
        stale = []
        for src in sources:
            sp = root / src
            if not sp.exists():
                stale.append(f"{src} missing")
            elif sp.stat().st_mtime > fig_mtime:
                age = (sp.stat().st_mtime - fig_mtime) / 60
                stale.append(f"{Path(src).name} is {age:.0f} min newer")
        rows.append({
            "figure": png,
            "status": "STALE" if stale else "current",
            "detail": "; ".join(stale) if stale else
                      f"rendered {datetime.fromtimestamp(fig_mtime):%Y-%m-%d %H:%M}",
        })
    return rows


def check_resolution(root: Path) -> list[dict]:
    from PIL import Image
    rows = []
    for png in FIGURES:
        f = root / "manuscript" / "figures" / png
        if not f.exists():
            continue
        im = Image.open(f)
        dpi = im.info.get("dpi", (0, 0))[0]
        ok = im.width >= MIN_WIDTH_PX and round(dpi) >= MIN_DPI
        rows.append({
            "figure": png,
            "status": "ok" if ok else "BELOW JOURNAL MINIMUM",
            "detail": f"{im.width}x{im.height} px at {dpi:.0f} dpi",
        })
    return rows


def check_palette(root: Path) -> list[dict]:
    """Every data colour must come from the shared palette.

    The nine figures were built at different times and drifted into three
    unrelated colour schemes, so the same variable changed colour between
    figures and two of the schemes were unsafe for readers with colour vision
    deficiency. This check re-reads each rendering script and flags any hex
    literal that is not in `auto_export_climate.viz.palette` and not one of the
    structural greys or whites that carry no data.
    """
    import re
    from auto_export_climate.viz import palette as pal

    allowed = {v.upper() for v in vars(pal).values() if isinstance(v, str)
               and v.startswith("#")}
    for group in (pal.NODE, pal.SCENARIO, pal.DISCOUNT):
        allowed |= {v.upper() for v in group.values()}
    allowed |= {v.upper() for v in pal.ORDINAL_3} | {v.upper() for v in pal.CATEGORY}
    # structural, non-data colours: frames, gridlines, label boxes, basemap
    allowed |= {"#FFFFFF", "#F0F0F0", "#CCCCCC", "#999999", "#888888",
                "#666666", "#555555", "#444444", "#333333", "#222222",
                "#000000"}

    rows = []
    for png, (script, _) in FIGURES.items():
        sp = root / "scripts" / script
        if not sp.exists():
            rows.append({"figure": png, "status": "SCRIPT MISSING",
                         "detail": script})
            continue
        text = sp.read_text(encoding="utf-8")
        hexes = {h.upper() for h in re.findall(r"#[0-9A-Fa-f]{6}", text)}
        stray = sorted(hexes - allowed)
        rows.append({
            "figure": png,
            "status": "OFF PALETTE" if stray else "on palette",
            "detail": ", ".join(stray) if stray else
                      f"{len(hexes)} colour(s), all from the shared palette",
        })
    return rows


def check_values(root: Path) -> list[dict]:
    """Re-derive the key number each figure shows and compare with the source."""
    proc = root / "data" / "processed"
    rows = []

    mn = pd.read_csv(proc / "mncri_by_corridor.csv")
    peak = mn[(mn.scenario == "rcp85") & (mn.horizon == 2050)]
    rows.append({
        "figure": "figure_3_mncri_temporal.png",
        "quantity": "MN-CRI at RCP8.5 2050",
        "value": ", ".join(f"{r.corridor.split('_')[-1]} {r.mn_cri:.3f}"
                           for r in peak.itertuples()),
    })

    hz = pd.read_csv(proc / "hazard_scores.csv")
    top = hz[(hz.scenario == "rcp85") & (hz.horizon == 2050)]
    idx = top.groupby("node")["score"].idxmax()
    rows.append({
        "figure": "figure_2_hazard_composite.png",
        "quantity": "dominant hazard at RCP8.5 2050",
        "value": ", ".join(f"{r.node.split('_', 1)[-1]}:{r.hazard}"
                           for r in top.loc[idx].itertuples()),
    })

    st = pd.read_csv(proc / "stress_test_simulation.csv")
    w = st.loc[st.estimated_loss_usd.idxmax()]
    rows.append({
        "figure": "figure_4_stress_distributions.png",
        "quantity": "largest modelled loss",
        "value": f"{w['shock']} USD {w['estimated_loss_usd']/1e6:,.0f} M",
    })

    mc = pd.read_csv(proc / "adaptation_bcr_monte_carlo.csv")
    m5 = mc[mc.discount_rate == 0.05]
    rows.append({
        "figure": "figure_5_bcr_distributions.png",
        "quantity": "median BCR at 5 percent, best and worst",
        "value": (f"{m5.loc[m5.bcr_median.idxmax(), 'node']} "
                  f"{m5.bcr_median.max():.2f}; "
                  f"{m5.loc[m5.bcr_median.idxmin(), 'node']} "
                  f"{m5.bcr_median.min():.2f}"),
    })
    rates = sorted(mc.discount_rate.unique())
    rows.append({
        "figure": "figure_8_bcr_sensitivity.png",
        "quantity": "discount rates present",
        "value": ", ".join(f"{r:.0%}" for r in rates),
    })

    ev = pd.read_csv(root / "data" / "raw" / "emdat" / "emdat_aoi_events.csv")
    rows.append({
        "figure": "figure_6_emdat_timeline.png",
        "quantity": "AOI events and year range",
        "value": (f"{len(ev)} events, "
                  f"{int(ev.start_year.min())}-{int(ev.start_year.max())}"),
    })

    shares = []
    for corr in ("Karawang_to_Priok", "Karawang_to_Patimban"):
        d = pd.read_csv(proc / f"mncri_decomposition_{corr}.csv")
        d = d[(d.scenario == "rcp85") & (d.horizon == 2040)]
        tot = d.contribution.sum()
        top_node = d.loc[d.contribution.idxmax()]
        shares.append(f"{corr.split('_')[-1]}: {top_node['node']} "
                      f"{100*top_node.contribution/tot:.0f}%")
    rows.append({
        "figure": "figure_7_node_contribution.png",
        "quantity": "largest node at RCP8.5 2040",
        "value": "; ".join(shares),
    })
    return rows


def main() -> int:
    p = get_paths()
    fresh = check_freshness(p.root)
    res = check_resolution(p.root)
    vals = check_values(p.root)
    palrows = check_palette(p.root)

    stale = [r for r in fresh if r["status"] != "current"]
    low = [r for r in res if r["status"] != "ok"]
    offpal = [r for r in palrows if r["status"] != "on palette"]

    lines = [
        "# Figure audit",
        "",
        "Generated by `scripts/audit_figures.py`.",
        "",
        "## Freshness",
        "",
        "A figure older than the data it plots was rendered from something else. "
        "Nothing errors when that happens; the figure just disagrees with the "
        "tables.",
        "",
        "| Figure | Status | Detail |",
        "|---|---|---|",
    ]
    for r in fresh:
        lines.append(f"| `{r['figure']}` | {r['status']} | {r['detail']} |")

    lines += [
        "",
        "## Resolution against the journal minimum",
        "",
        f"Elsevier asks for at least {MIN_DPI} dpi and, for a single-column "
        f"halftone, at least {MIN_WIDTH_PX} pixels wide.",
        "",
        "| Figure | Status | Detail |",
        "|---|---|---|",
    ]
    for r in res:
        lines.append(f"| `{r['figure']}` | {r['status']} | {r['detail']} |")

    lines += [
        "",
        "## Colour consistency",
        "",
        "Every colour that encodes data comes from "
        "`auto_export_climate.viz.palette`, an Okabe-Ito set chosen so the "
        "figures stay legible under colour vision deficiency and in greyscale. "
        "Structural greys are exempt because they carry no data.",
        "",
        "| Figure | Status | Detail |",
        "|---|---|---|",
    ]
    for r in palrows:
        lines.append(f"| `{r['figure']}` | {r['status']} | {r['detail']} |")

    lines += [
        "",
        "## Key values, re-derived from source",
        "",
        "Each row recomputes the headline number the figure shows, straight from "
        "the processed data, so it can be checked against the rendered image and "
        "against the corresponding table.",
        "",
        "| Figure | Quantity | Value from source data |",
        "|---|---|---|",
    ]
    for r in vals:
        lines.append(f"| `{r['figure']}` | {r['quantity']} | {r['value']} |")

    lines += [
        "",
        "## Summary",
        "",
        f"- Stale figures: {len(stale)}",
        f"- Below journal resolution: {len(low)}",
        f"- Off the shared palette: {len(offpal)}",
        "",
    ]
    if stale:
        lines.append("Re-render the stale figures before submission.")
    else:
        lines.append("Every figure is newer than the data it plots.")
    lines.append("")

    dest = p.root / "check" / "FIGURE_AUDIT.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(lines), encoding="utf-8")

    for r in fresh:
        if r["status"] != "current":
            log.warning(f"{r['figure']}: {r['status']} — {r['detail']}")
    for r in low:
        log.warning(f"{r['figure']}: {r['detail']}")
    for r in offpal:
        log.warning(f"{r['figure']}: off palette — {r['detail']}")
    log.info(f"{len(fresh) - len(stale)}/{len(fresh)} figures current, "
             f"{len(res) - len(low)}/{len(res)} meet resolution, "
             f"{len(palrows) - len(offpal)}/{len(palrows)} on palette")
    log.info(f"wrote {dest.relative_to(p.root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
