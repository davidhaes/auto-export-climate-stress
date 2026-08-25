"""Re-derive every numeric cell in the manuscript tables from the source data.

Figures were already checked against source by `audit_figures.py`, but the
tables were not. A table is easier to get wrong than a figure and harder to
notice: a plot with a wrong value looks odd, a table with a wrong value looks
like a table. The tables are generated, so drift should be impossible, but
"should be impossible" is what an audit exists to test.

Each table below is matched back to the processed file that produces it, cell by
cell. A tolerance is applied where the manuscript rounds, and a mismatch is
reported with both values so it can be traced rather than merely flagged.

Output: check/TABLE_AUDIT.md
"""
from __future__ import annotations

import sys

from pathlib import Path

import docx
import pandas as pd

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_manuscript_docx import T  # noqa: E402

log = get_logger("table_audit")

CORRIDOR = {
    "Karawang to Tanjung Priok": "Karawang_to_Priok",
    "Karawang to Patimban": "Karawang_to_Patimban",
}
NODE = {
    "Patimban corridor": "corridor_patimban",
    "Priok corridor": "corridor_priok",
    "KIIC plant": "plant_kiic",
    "MM2100 plant": "plant_mm2100",
    "Patimban port": "port_patimban",
    "Tanjung Priok port": "port_tanjung_priok",
}
SCENARIO_COLS = [("rcp45", 2030), ("rcp45", 2040), ("rcp45", 2050),
                 ("rcp85", 2030), ("rcp85", 2040), ("rcp85", 2050)]


class Check:
    def __init__(self):
        self.rows: list[dict] = []

    def num(self, table, cell, claimed, actual, tol=0.006, atol=0.0):
        """Compare one cell. `atol` is an absolute allowance, for cells the
        manuscript rounds to a whole number: a share of 9.55% prints as 10%,
        which a relative tolerance would flag as a mismatch."""
        try:
            c = float(str(claimed).replace(",", "").replace("%", ""))
            a = float(actual)
            good = abs(c - a) <= max(atol, tol * max(1.0, abs(a)))
            detail = f"{c:g} against {a:g}"
        except (TypeError, ValueError):
            good, detail = False, f"could not parse {claimed!r}"
        self.rows.append({"table": table, "cell": cell,
                          "status": "match" if good else "MISMATCH",
                          "detail": detail})

    def text(self, table, cell, claimed, actual):
        good = str(claimed).replace(" ", "_") == str(actual)
        self.rows.append({"table": table, "cell": cell,
                          "status": "match" if good else "MISMATCH",
                          "detail": f"{claimed!r} against {actual!r}"})


def cells(doc, key):
    """Rows of the named table.

    Indexed through the manuscript's own registry rather than by a literal
    position, so removing a table renumbers the audit with it. The MN-CRI
    table was removed after Figure 4 gained a label at every point, and a
    hardcoded index here would have silently audited the wrong table.
    """
    return [[c.text.strip() for c in r.cells] for r in doc.tables[T(key) - 1].rows]


def main() -> int:
    p = get_paths()
    src = p.root / "submission" / "CRM_manuscript.docx"
    if not src.exists():
        log.error("submission/CRM_manuscript.docx not found; "
                  "run scripts/build_manuscript_docx.py first")
        return 1
    doc = docx.Document(src)
    proc = p.data_processed
    k = Check()

    # The MN-CRI table was removed; Figure 4 carries those twelve values and is
    # checked by audit_figures.py. What sits at this position now is the node
    # decomposition, which the table alone reports because the figure it
    # duplicated was dropped.
    dec = {}
    for corr in ("Karawang_to_Priok", "Karawang_to_Patimban"):
        df = pd.read_csv(proc / f"mncri_decomposition_{corr}.csv")
        df = df[(df.scenario == "rcp85") & (df.horizon == 2040)]
        total = df.contribution.sum()
        dec[corr] = ({r.node: r.contribution for r in df.itertuples()}, total)
    for row in cells(doc, "decomposition")[1:]:
        n = NODE[row[0]]
        for corr, col in (("Karawang_to_Priok", 1), ("Karawang_to_Patimban", 3)):
            contrib, total = dec[corr]
            if row[col] in ("-", ""):
                if n in contrib:
                    k.rows.append({
                        "table": f"Table {T('decomposition')}",
                        "cell": f"{row[0]} {corr}",
                        "status": "MISMATCH",
                        "detail": "blank in table but present in data"})
                continue
            k.num(f"Table {T('decomposition')}", f"{row[0]} {corr} contribution",
                  row[col], contrib[n])
            k.num(f"Table {T('decomposition')}", f"{row[0]} {corr} share",
                  row[col + 1], 100 * contrib[n] / total, atol=0.5)

    hz = pd.read_csv(proc / "hazard_scores.csv")
    top = hz[(hz.scenario == "rcp85") & (hz.horizon == 2050)]
    best = {r.node: (r.hazard, r.score)
            for r in top.loc[top.groupby("node")["score"].idxmax()].itertuples()}
    for row in cells(doc, "hazard")[1:]:
        n = NODE[row[0]]
        k.text(f"Table {T('hazard')}", f"{row[0]} hazard", row[1], best[n][0])
        k.num(f"Table {T('hazard')}", f"{row[0]} score", row[2], best[n][1])

    st = pd.read_csv(proc / "stress_test_simulation.csv").set_index("shock")
    for row in cells(doc, "stress")[1:]:
        key = row[0].replace(" ", "_")
        if key not in st.index:
            k.rows.append({"table": f"Table {T('stress')}", "cell": key,
                           "status": "MISMATCH", "detail": "shock not in data"})
            continue
        k.num(f"Table {T('stress')}", f"{key} central", row[4],
              st.loc[key, "estimated_loss_usd"] / 1e6, tol=0.02)
        k.num(f"Table {T('stress')}", f"{key} p05", row[5],
              st.loc[key, "estimated_loss_p05"] / 1e6, tol=0.02)
        k.num(f"Table {T('stress')}", f"{key} p95", row[6],
              st.loc[key, "estimated_loss_p95"] / 1e6, tol=0.02)

    m5 = pd.read_csv(proc / "adaptation_bcr_monte_carlo.csv")
    m5 = m5[m5.discount_rate == 0.05].set_index("node")
    for row in cells(doc, "bcr")[1:]:
        n = NODE[row[0]]
        k.num(f"Table {T('bcr')}", f"{row[0]} median", row[1], m5.loc[n, "bcr_median"])
        k.num(f"Table {T('bcr')}", f"{row[0]} p05", row[2], m5.loc[n, "bcr_p05"])
        k.num(f"Table {T('bcr')}", f"{row[0]} p95", row[3], m5.loc[n, "bcr_p95"])
        k.num(f"Table {T('bcr')}", f"{row[0]} P(BCR>1)", row[4],
              m5.loc[n, "prob_bcr_above_1"])

    rp = pd.read_csv(proc / "empirical_return_periods.csv").set_index("tier")
    for row in cells(doc, "returnperiods")[1:]:
        key = row[0].replace(" ", "_")
        if key not in rp.index:
            k.rows.append({"table": f"Table {T('returnperiods')}", "cell": key,
                           "status": "MISMATCH", "detail": "tier not in data"})
            continue
        k.num(f"Table {T('returnperiods')}", f"{key} events", row[1], rp.loc[key, "n_events"], tol=0)
        k.num(f"Table {T('returnperiods')}", f"{key} return period", row[2],
              rp.loc[key, "empirical_rp_yr"], tol=0.02)

    ts = pd.read_csv(proc / "threshold_sensitivity.csv")
    ts = ts[(ts.scenario == "rcp85") & (ts.horizon == 2050)]
    piv = ts.pivot(index="txx_variant", columns="corridor", values="mn_cri")
    for row in cells(doc, "sensitivity")[1:]:
        k.num(f"Table {T('sensitivity')}", f"{row[0]} Priok", row[1],
              piv.loc[row[0], "Karawang_to_Priok"])
        k.num(f"Table {T('sensitivity')}", f"{row[0]} Patimban", row[3],
              piv.loc[row[0], "Karawang_to_Patimban"])

    bad = [r for r in k.rows if r["status"] != "match"]
    lines = [
        "# Table audit",
        "",
        "Generated by `scripts/audit_tables.py`. Every numeric cell in the "
        "manuscript tables is re-derived from the file in `data/processed/` "
        "that produces it and compared against what the table prints.",
        "",
        "Tolerance is 0.6% of the value, widened to 2% where the manuscript "
        "rounds to millions, and zero for integer counts.",
        "",
        f"- Cells checked: **{len(k.rows)}**",
        f"- Matching: **{len(k.rows) - len(bad)}**",
        f"- **Mismatched: {len(bad)}**",
        "",
    ]
    if bad:
        lines += ["## Mismatches", "", "| Table | Cell | Detail |", "|---|---|---|"]
        lines += [f"| {r['table']} | {r['cell']} | {r['detail']} |" for r in bad]
    else:
        lines.append("Every checked cell matches its source.")
    lines += ["", "## Coverage", "",
              f"Tables {T('sources')}, {T('thresholds')} and {T('panel')} are "
              f"not checked here. The first two hold provenance and parameter "
              f"values rather than results, and Table {T('thresholds')} now "
              f"reads its thresholds from the scoring module directly. Table "
              f"{T('panel')} is written from the same frames the checked "
              "tables use, and their inputs appear in the checks above.", ""]

    dest = p.root / "check" / "TABLE_AUDIT.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(lines), encoding="utf-8")

    for r in bad:
        log.warning(f"{r['table']} {r['cell']}: {r['detail']}")
    log.info(f"{len(k.rows) - len(bad)}/{len(k.rows)} table cells match source")
    log.info(f"wrote {dest.relative_to(p.root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
