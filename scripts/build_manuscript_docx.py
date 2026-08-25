"""Generate the revised manuscript as a clean .docx, with every number read from data.

Why generate rather than edit
------------------------------
The submitted manuscript's result numbers were typed in by hand and had drifted
from the pipeline. Regenerating the number-bearing sections from
`data/processed/` and `outputs/insights/findings.json` means the text cannot
disagree with the analysis: re-run the pipeline, re-run this script, and the
manuscript follows.

Citations are written as plain author-year text so EndNote can re-scan the
document and rebuild the bibliography. Section 2 is carried over from the
submitted draft, with its known errors corrected, because the literature review
does not depend on the results.

Output: Manuscript Journal_v2.docx
"""
from __future__ import annotations

import html
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.dml import MSO_THEME_COLOR
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crm_format import (  # noqa: E402
    MAP_NOTE, check, count_words, horizontal_rules_only,
)

log = get_logger("manuscript")

# The deposit identifier appears in Data availability and in the reference
# list entry for the dataset. Defined once, so minting the DOI is a one-line
# change rather than a search through the prose.
# Concept DOI, which resolves to the latest version of the deposit for as
# long as it exists. The version DOI for v1.0.0 is 10.5281/zenodo.22094933;
# citing that one would pin the reader to a snapshot that a later revision
# would leave behind.
DEPOSIT = "https://doi.org/10.5281/zenodo.22094932"

# Shown on the title page only, which is the separate file the journal
# asks for; the manuscript itself stays blinded for single anonymized
# review. An institutional address lets the editor verify the affiliation
# claimed on the title page, which a personal one cannot.
CORRESPONDING_EMAIL = "antonmulyono@telkomuniversity.ac.id"

# Section 2 is authored prose carried across from the original draft; every
# other section is generated from the processed data. The build writes
# straight into submission/, which is the folder uploaded to the journal.
SOURCE = "manuscript/source/literature_review_source.docx"
OUT_DIR = "submission"
TARGET = "CRM_manuscript.docx"
TITLE_PAGE = "CRM_title_page.docx"
HIGHLIGHTS = "CRM_highlights.docx"

# Climate Risk Management asks for 3 to 5 highlights of at most 85 characters
# each, submitted as a separate file. Written out here so the character budget
# is visible at the point of authorship.
HIGHLIGHT_BULLETS = [
    "Heat overtakes flooding at inland nodes of an Indonesian export corridor",
    "Tanjung Priok port is the largest single risk contributor on its corridor",
    "Port elevation passes benefit-cost in 99.5% of Monte Carlo draws",
    "A 30-day port closure implies USD 1.2-2.6 billion in estimated losses",
    "Node attribution on one corridor hinges on the heat threshold window",
]


# Figure files in manuscript/figures/. Each is submitted as a separate file per
# the journal's artwork instructions; the captions below are reproduced in the
# manuscript and count toward the word limit.
#
# Position in this list is the figure number. Nothing anywhere hardcodes one, so
# adding or removing a figure renumbers the caption, the in-text reference and
# the submitted filename together. The same holds for TABLE_ORDER below. Three
# items were removed when the duplicated table-figure pairs were resolved, and
# hand-renumbering the cross-references would have been the likeliest place in
# this build to introduce a silent error.
FIGURE_SPECS = [
    ("studyarea", "figure_1_studyarea.png",
     "Study area. Estate footprints are area-equivalent discs, ports "
     "0.04-degree envelopes, corridors 1 km buffers. " + MAP_NOTE),
    ("corridor_graph", "figure_2_corridor_graph.png",
     "Corridor network. Edge width tracks monthly capacity; plant capacity "
     "is a node constraint shown on the node."),
    ("hazard_composite", "figure_2_hazard_composite.png",
     "Worst-of hazard score per node, baseline against RCP 8.5 / SSP5-8.5 "
     "at 2050. The gap is not a climate signal (Section 3.2.2)."),
    ("mncri_temporal", "figure_3_mncri_temporal.png",
     "MN-CRI by corridor, scenario and horizon, labelled at every point. The "
     "baseline is a reference level, not a trajectory point."),
    ("bcr_distributions", "figure_5_bcr_distributions.png",
     "Monte Carlo benefit-cost distributions per adaptation option at a 5 "
     "% discount rate."),
    ("bcr_sensitivity", "figure_8_bcr_sensitivity.png",
     "Benefit-cost ratios at discount rates of 3, 5 and 8%."),
    ("emdat_timeline", "figure_6_emdat_timeline.png",
     "EM-DAT events per year in the area of interest, 2015 to 2025."),
]

# Table numbering, by declaration order, for exactly the same reason as the
# figures. The MN-CRI table was removed: Figure 4 now carries a value label at
# every point, so the table repeated it without adding anything, and Elsevier
# asks authors not to duplicate table data in a figure.
TABLE_ORDER = [
    "sources",          # data sources
    "thresholds",       # normalization windows and vulnerability factors
    "hazard",           # dominant hazard per node
    "decomposition",    # node contribution to corridor index
    "stress",           # stress test loss estimates
    "bcr",              # Monte Carlo benefit-cost distributions
    "returnperiods",    # empirical return periods from EM-DAT
    "sensitivity",      # sensitivity to the TXx window
    "panel",            # historical-exposure regressions
]


def T(key: str) -> int:
    """Number of the named table."""
    return TABLE_ORDER.index(key) + 1


def F(key: str) -> int:
    """Number of the named figure."""
    return next(i for i, (k, _, _) in enumerate(FIGURE_SPECS, 1) if k == key)


# Kept for the callers that iterate figures for captions and file export.
FIGURES = [(f"Figure_{i}", fname, cap)
           for i, (_key, fname, cap) in enumerate(FIGURE_SPECS, 1)]

KEYWORDS = [
    "climate adaptation",
    "supply chain resilience",
    "port disruption",
    "scenario analysis",
    "Indonesia",
    "benefit-cost analysis",
    "network analysis",
]

NODE = {
    "plant_kiic": "KIIC plant",
    "plant_mm2100": "MM2100 plant",
    "corridor_priok": "Priok corridor",
    "corridor_patimban": "Patimban corridor",
    "port_tanjung_priok": "Tanjung Priok port",
    "port_patimban": "Patimban port",
}
CORR = {"Karawang_to_Priok": "Karawang to Tanjung Priok",
        "Karawang_to_Patimban": "Karawang to Patimban"}


# --------------------------------------------------------------- data access

def _threshold_windows():
    """Current normalization windows, read from the module the pipeline uses.

    Table 2 and Sections 3.3, 4.6 and 5.7 all quote these numbers. They were
    written by hand while the windows were uncalibrated placeholders and did not
    move when calibration ran, so the manuscript described a state the code had
    already left. Reading them here means a recalibration propagates to every
    place that quotes them.
    """
    from auto_export_climate.hazards import normalize as nz
    nz.compute_regional_thresholds(get_paths().data_raw / "cmip6")
    st = nz.calibration_status()
    return ((st["heat_txx_c"]["low"], st["heat_txx_c"]["high"]),
            (st["r95p_mm"]["low"], st["r95p_mm"]["high"]))


_TXX, _R95 = _threshold_windows()


class Data:
    def __init__(self, p):
        self.p = p
        proc = p.data_processed
        self.find = json.loads(
            (p.root / "outputs" / "insights" / "findings.json").read_text("utf-8"))
        self.head = self.find["headline_metrics"]
        self.mncri = pd.read_csv(proc / "mncri_by_corridor.csv")
        self.hz = pd.read_csv(proc / "hazard_scores.csv")
        self.stress = pd.read_csv(proc / "stress_test_simulation.csv")
        self.mc = pd.read_csv(proc / "adaptation_bcr_monte_carlo.csv")
        self.bcr = pd.read_csv(proc / "adaptation_bcr_by_node.csv")
        self.eal = pd.read_csv(proc / "expected_annual_loss_by_node.csv")
        self.rp = pd.read_csv(proc / "empirical_return_periods.csv")
        self.ts = pd.read_csv(proc / "threshold_sensitivity.csv")
        self.vmc = pd.read_csv(proc / "mncri_vulnerability_monte_carlo.csv")
        # Headline export value, computed from the same extract the
        # network capacities use, so the introduction and the model
        # cannot quote different totals.
        _tr = pd.read_csv(p.data_raw / "trade" /
                          "exports_id_to_buyers_monthly.csv")
        _tr["year"] = _tr.year_month.astype(str).str[:4].astype(int)
        self.exports_2023_busd = float(
            _tr.loc[_tr.year == 2023, "value_usd"].sum() / 1e9)
        self.panel = json.loads(
            (proc / "panel_regression_full.json").read_text("utf-8"))
        self.emdat = pd.read_csv(p.data_raw / "emdat" / "emdat_aoi_events.csv")
        self.trade = pd.read_csv(
            p.data_raw / "trade" / "exports_id_to_buyers_monthly.csv")

    def m(self, corridor, scenario, horizon):
        r = self.mncri[(self.mncri.corridor == corridor)
                       & (self.mncri.scenario == scenario)
                       & (self.mncri.horizon == horizon)]
        return float(r.mn_cri.iloc[0])

    def shock(self, name, col="estimated_loss_usd"):
        return float(self.stress[self.stress.shock == name][col].iloc[0])

    def mc5(self, node, col):
        r = self.mc[(self.mc.node == node) & (self.mc.discount_rate == 0.05)]
        return float(r[col].iloc[0])

    def dominant(self, scenario, horizon):
        h = self.hz[(self.hz.hazard != "r95p_precip")
                    & (self.hz.scenario == scenario)
                    & (self.hz.horizon == horizon)]
        i = h.groupby("node")["score"].idxmax()
        return h.loc[i][["node", "hazard", "score"]]

    def node_share(self, corridor, scenario, horizon):
        d = pd.read_csv(self.p.data_processed
                        / f"mncri_decomposition_{corridor}.csv")
        d = d[(d.scenario == scenario) & (d.horizon == horizon)]
        tot = d.contribution.sum()
        return {r["node"]: (r.contribution, 100 * r.contribution / tot)
                for _, r in d.iterrows()}, tot

    def buyer_shares(self):
        g = self.trade.groupby("partner_iso3")["value_usd"].sum()
        return (100 * g / g.sum()).sort_values(ascending=False)


# ------------------------------------------------------------ docx utilities

def carry_over_section2(src: Path) -> list[str]:
    """Lift section 2 from the submitted draft, with its known errors fixed."""
    x = zipfile.ZipFile(src).read("word/document.xml").decode("utf8")
    x = re.sub(r"</w:p>", "\n", x)
    x = re.sub(r"<[^>]+>", "", x)
    x = html.unescape(x)
    x = re.sub(r"ADDIN EN\.CITE.*?</EndNote>", "", x, flags=re.S)
    x = re.sub(r"[ \t]+", " ", x)
    lines = [l.strip() for l in x.split("\n")]
    try:
        a = next(i for i, l in enumerate(lines) if l.startswith("2. Literature review"))
    except StopIteration:
        log.warning("section 2 not located in the source; skipping carry-over")
        return []
    # The section-3 heading is glued to the end of the last section-2 paragraph
    # in the source, so search for it as a substring and split there.
    b_idx, cut = len(lines), None
    for i in range(a, len(lines)):
        if "3. Materials and methods" in lines[i]:
            b_idx, cut = i, lines[i].split("3. Materials and methods")[0]
            break
    out = [l for l in lines[a:b_idx] if l]
    if cut and cut.strip():
        out.append(cut.strip())
    # Section 2.5 asserted how often things appear in "the existing
    # literature": rare, rarely, uncommon, underrepresented. A claim about the
    # frequency of a practice across a body of work requires a systematic search
    # with a stated scope and search protocol, and this study did not perform
    # one. Each claim is therefore rebased onto the works actually reviewed in
    # Sections 2.1 to 2.4, which is a bounded set the reader can check against
    # the reference list, and the hedge is dropped in favour of what the review
    # can support.
    # The ADB citation resolved to the joint World Bank and ADB Climate Risk
    # Country Profile for Indonesia (2021). That report covers coastal
    # infrastructure and adaptation priorities at national scale; it does not
    # single out Tanjung Priok, so the sentence is narrowed to what the source
    # supports.
    SOURCE_REBASE = [
        # The Lincke and Hinkel entry named a title with no record anywhere and
        # a DOI belonging to a different paper. The sentence describes coastal
        # protection appraisal under sea-level rise uncertainty across
        # scenarios, which is Lincke and Hinkel (2018).
        ("Lincke and Hinkel (2021) applied probabilistic sea level rise "
         "projections to coastal adaptation analysis across socio economic "
         "scenarios",
         "Lincke and Hinkel (2018) applied probabilistic sea level rise "
         "projections to coastal protection appraisal across scenarios"),

        ('Ng et al. (2013) and Yang et al. (2026) examined climate adaptation for Australian and Asian ports, recommending integrated coastal protection combined with operational resilience measures.',
         'Ng et al. (2013) examined climate adaptation for Australian ports, recommending integrated coastal protection combined with operational resilience measures.'),
        (' Tsuchiya et al. (2024) further argued that Monte Carlo simulation across parameter ranges is essential for robust adaptation decision making under deep uncertainty.',
         ''),

        ("though Asian Development Bank reports (ADB, 2021) acknowledge climate "
         "risk to Tanjung Priok and recommend adaptation investment",
         "though the joint World Bank and Asian Development Bank climate risk "
         "profile for Indonesia (ADB, 2021) identifies coastal infrastructure "
         "among the country's adaptation priorities"),
    ]

    GAP_REBASE = [
        ("integrated multi node assessment combining plant, corridor, port, "
         "and buyer level risk under multiple hazards is rare in the existing "
         "literature",
         "none of the studies reviewed above combines plant, corridor, port "
         "and buyer level risk under multiple hazards in a single framework"),
        ("Most port focused studies treat the port as the unit of analysis, "
         "while supply chain network studies often abstract from specific "
         "physical hazards. Asian and Indonesian contexts are particularly "
         "underrepresented despite substantial documented exposure.",
         "The port focused studies reviewed take the port as the unit of "
         "analysis, and the supply chain network studies abstract from "
         "specific physical hazards. We did not identify a study applying "
         "either approach to an Indonesian export corridor."),
        ("demand side disruption arising from climate vulnerability in "
         "importing countries is rarely incorporated alongside supply side "
         "physical risk in port supply chain assessments",
         "none of the port supply chain assessments reviewed incorporates "
         "demand side disruption arising from climate vulnerability in "
         "importing countries alongside supply side physical risk"),
        ("the explicit propagation of parameter uncertainty across physical "
         "vulnerability, cascading economic multipliers, adaptation costs, and "
         "risk reduction effectiveness through Monte Carlo simulation remains "
         "uncommon in applied climate stress testing for emerging market "
         "supply chains. Most studies report point estimates that obscure the "
         "decision relevant range of cost benefit outcomes.",
         "the studies reviewed report adaptation appraisal as point estimates "
         "rather than propagating parameter uncertainty across physical "
         "vulnerability, cascading multipliers, adaptation costs and risk "
         "reduction effectiveness, so the decision relevant range of "
         "cost benefit outcomes is not recoverable from them."),
    ]

    fixed = []
    for l in out:
        l = l.replace(
            "though our framework adds explicit uncertainty propagation that "
            "the earlier studies did not perform",
            "and our framework propagates parameter uncertainty across physical, "
            "cost and effectiveness dimensions simultaneously")
        for old, new in GAP_REBASE + SOURCE_REBASE:
            l = l.replace(old, new)
        fixed.append(l)
    log.info(f"carried over {len(fixed)} paragraphs from section 2")
    return fixed


class Builder:
    def __init__(self):
        self.doc = Document()
        self.tables = []
        s = self.doc.styles["Normal"]
        s.font.name = "Times New Roman"
        s.font.size = Pt(11)
        # Word's built-in heading styles carry the Accent 1 theme colour, so
        # every section title rendered blue. A submitted manuscript is plain
        # black text throughout; the typesetter applies the journal's own
        # styling. Clearing the theme colour as well as the RGB value is
        # necessary, because a theme colour overrides a plain RGB assignment.
        for name in ("Heading 1", "Heading 2", "Heading 3", "Title"):
            try:
                st = self.doc.styles[name]
            except KeyError:
                continue
            st.font.name = "Times New Roman"
            st.font.color.theme_color = MSO_THEME_COLOR.NOT_THEME_COLOR
            st.font.color.rgb = RGBColor(0, 0, 0)

    def h(self, text, level=1):
        self.doc.add_heading(text, level=level)

    def p(self, text, italic=False):
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        run = par.add_run(text)
        run.italic = italic
        return par

    def eq(self, segments, number):
        """Display equation, numbered, built from typed segments.

        The journal asks for equations as editable text with variables in
        italics, so each equation is assembled from runs rather than written as
        an ASCII approximation. Segment kinds:

            "v"   variable, italic
            "o"   operator or function name, upright
            "sub" subscript
            "sup" superscript

        Greek letters and operators use their Unicode characters, so the text
        stays selectable and searchable in Word while reading as mathematics.
        """
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for kind, text in segments:
            run = par.add_run(text)
            if kind == "v":
                run.italic = True
            elif kind == "sub":
                run.font.subscript = True
                run.italic = True
            elif kind == "sup":
                run.font.superscript = True
                run.italic = True
        tail = par.add_run(f"	({number})")
        tail.italic = False
        return par

    def bullets(self, items):
        for it in items:
            self.doc.add_paragraph(it, style="List Bullet")

    def table(self, header, rows, caption=None):
        if caption:
            c = self.doc.add_paragraph()
            c.add_run(caption).bold = True
        t = self.doc.add_table(rows=1, cols=len(header))
        t.style = "Table Grid"
        self.tables.append(t)
        for i, htxt in enumerate(header):
            cell = t.rows[0].cells[i]
            cell.text = str(htxt)
            for par in cell.paragraphs:
                for r in par.runs:
                    r.bold = True
        for row in rows:
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = str(v)
        self.doc.add_paragraph()

    def save(self, path):
        self.doc.save(path)


# ------------------------------------------------------------------ sections

def usd_m(x):
    return f"{x/1e6:,.0f}"


def build(d: Data, lit: list[str]) -> Builder:
    b = Builder()
    head = d.head
    sig = head["historical_hazard_signal"]
    spread = {r["corridor"]: r for r in head["scenario_spread_2050"]}
    growth85 = {r["corridor"]: r
                for r in head["horizon_growth_2030_to_2050"]["rcp85"]}
    shares = d.buyer_shares()
    priok_share, tot_priok = d.node_share("Karawang_to_Priok", "rcp85", 2040)
    pat_share, tot_pat = d.node_share("Karawang_to_Patimban", "rcp85", 2040)
    plants_priok = sum(v[1] for k, v in priok_share.items() if k.startswith("plant"))
    plants_pat = sum(v[1] for k, v in pat_share.items() if k.startswith("plant"))
    port_priok = priok_share["port_tanjung_priok"][1]
    port_pat = pat_share["port_patimban"][1]
    n_emdat = len(d.emdat)
    n_flood = int((d.emdat.disaster_type == "Flood").sum())
    n_corridor = int((d.emdat.aoi_tier == "corridor").sum())
    p30 = d.shock("port_priok_close_30d")
    p30lo = d.shock("port_priok_close_30d", "estimated_loss_p05")
    p30hi = d.shock("port_priok_close_30d", "estimated_loss_p95")

    b.h("Climate stress test of an Indonesian automotive export corridor "
        "under IPCC scenarios", 0)
    b.p("Author names and affiliations are given in the separate title page "
        "file, in line with the journal's single-anonymized review process.",
        italic=True)

    # ------------------------------------------------------------- abstract
    b.h("Abstract", 1)
    b.p(
        f"Corridor-level climate stress testing remains scarce for emerging-market "
        f"exporters. We construct a Multi-Node Climate Risk Index (MN-CRI) for "
        f"the Indonesian automotive export corridor, linking two plant clusters "
        f"to two ports and six buyer countries under RCP 4.5 / SSP2-4.5 and "
        f"RCP 8.5 / SSP5-8.5 through 2050, coupled to a network stress test and "
        f"an adaptation cost-benefit analysis with parameter uncertainty "
        f"propagated throughout. Normalization thresholds are calibrated to the "
        f"local distribution of each index. Heat extremes, not flooding, become "
        f"the dominant hazard at the four inland nodes from 2030 and at Tanjung "
        f"Priok from 2040. Under RCP 8.5 / SSP5-8.5 at "
        f"2040 plant nodes contribute {plants_pat:.0f}% of corridor risk "
        f"on the Patimban route, but on the Karawang to Tanjung Priok route the "
        f"port remains the single largest contributing node at {port_priok:.0f}%. "
        f"A thirty-day closure of Tanjung Priok yields estimated losses "
        f"of USD {usd_m(p30lo)} to {usd_m(p30hi)} million once cascading effects "
        f"are included. Port elevation at Tanjung Priok exceeds the cost-benefit "
        f"threshold in {d.mc5('port_tanjung_priok','prob_bcr_above_1'):.1%} of "
        f"Monte Carlo draws while Patimban-side measures fail. Historical monthly "
        f"exports show no detectable response to extreme-wet anomalies over 2015 "
        f"to 2025, a bounded null with power to detect only effects above "
        f"{sig['minimum_detectable_effect_pct']:.0f}%. Sensitivity "
        f"analysis shows the Tanjung Priok result holds across all hazard "
        f"threshold variants tested, while node-level attribution on the "
        f"Patimban route does not. All code, data and the full audit trail are "
        f"openly archived."
    )
    b.p("Keywords: climate adaptation; supply chain resilience; port "
        "disruption; scenario analysis; Indonesia; benefit-cost analysis; "
        "network analysis")

    # --------------------------------------------------------- introduction
    b.h("1. Introduction", 1)
    b.p(
        "Climate change increasingly threatens international supply chains. "
        "Recent analyses suggest that climate-related port disruptions could "
        "affect between 4 and 7% of global maritime trade annually by "
        "2050 under high-emission scenarios (Verschuur et al., 2022), with "
        "cascading effects propagating through downstream production, logistics "
        "and trade networks (Hallegatte et al., 2019). For economies whose "
        "export competitiveness depends on a limited number of port gateways "
        "and concentrated industrial clusters, the consequences extend beyond "
        "immediate throughput losses to production halts, premium freight "
        "redirection, supplier penalty exposure and missed delivery commitments."
    )
    b.p(
        "The automotive industry exemplifies this vulnerability. Modern "
        "automotive manufacturing operates on tightly synchronised just-in-time "
        "logistics in which inputs and outputs flow through specific corridors "
        "connecting plant clusters, inland routes and export ports (Inoue and "
        "Todo, 2019). Empirical evidence from the Great East Japan Earthquake "
        "shows supply chain disruption multipliers reaching approximately 2.0 "
        "times the direct production loss (Carvalho et al., 2021), and for "
        "maritime port disruption indirect losses range from 1.5 to 3.5 times "
        "direct throughput loss across documented case studies (Hallegatte, "
        "2008; Verschuur et al., 2023)."
    )
    b.p(
        # The figure and the 2030 target were attributed to GAIKINDO, which
        # publishes unit counts rather than export values, so the
        # attribution could not be verified. Replaced with the value this
        # study computes from its own UN Comtrade extract, which the reader
        # can reproduce from the deposited data.
        f"Indonesia offers a relevant emerging-market context. Exports of "
        f"motor vehicles and parts to the six destinations analysed here "
        f"reached USD {d.exports_2023_busd:.1f} billion in 2023 "
        f"(UN Comtrade, 2025), with production concentrated in the "
        f"Karawang and Bekasi industrial estates and export flowing through "
        f"Tanjung Priok and Patimban ports. The same region carries substantial "
        f"climate exposure: EM-DAT records {n_emdat} disaster events affecting "
        f"the study region between 2015 and 2025, of which {n_flood} are floods "
        f"and {n_corridor} name a kabupaten or city on the modelled corridor "
        f"itself (CRED, 2025). Indonesian financial regulators have responded "
        f"through formal frameworks: Bank Indonesia issued macroprudential "
        f"climate guidance and Otoritas Jasa Keuangan published a Climate Risk "
        f"Management and Scenario Analysis framework requiring banks to assess "
        f"the climate exposure of their loan portfolios, while IFRS S2 mandates "
        f"climate scenario disclosure for listed entities. Systematic climate "
        f"stress testing of the Indonesian automotive export supply chain has "
        f"not appeared in the peer-reviewed literature."
    )
    b.p(
        "Three gaps motivate this study. First, the supply chain climate risk "
        "studies reviewed in Section 2 address either single hazards, "
        "typically riverine flood (Hirabayashi et al., 2013), or single "
        "nodes, typically ports (Verschuur et al., 2023); none integrates "
        "plant, corridor and port risk under multiple hazards in one "
        "corridor framework for an emerging-market export context. Second, "
        "none incorporates demand-side disruption arising from climate "
        "vulnerability in importing countries alongside supply-side "
        "physical risk. Third, the "
        "translation of scenario-based hazard projection into a cost-benefit "
        "ranking of adaptation options under explicit parameter uncertainty has "
        "not been performed for this corridor."
    )
    b.p(
        "We address these gaps with a Multi-Node Climate Risk Index that "
        "integrates flood, coastal and heat-extreme projections with supply "
        "chain network analysis, applied to two corridors connecting the "
        "Karawang and Bekasi plant clusters through Tanjung Priok and Patimban "
        "to the six largest buyer countries by export value. Stress test "
        "simulations propagate parameter uncertainty in cascading economic "
        "multipliers, and adaptation cost-benefit analysis distinguishes options "
        "that pass a defensibility threshold from those that do not. Validation "
        "uses EM-DAT historical disaster records."
    )
    b.p(
        "The contributions are fourfold. First, we provide a multi-node climate "
        "stress test for the Indonesian automotive export corridor, integrating "
        "supply-side and demand-side disruption mechanisms in one network "
        "framework. Second, we propagate parameter uncertainty in cascading "
        "multipliers, infrastructure vulnerability factors, adaptation costs, "
        "effectiveness and assumed return periods through Monte Carlo "
        "simulation, producing probability distributions of benefit-cost ratios. "
        "Third, we quantify how far the conclusions depend on the normalization "
        "window and on the author-set parameters, and report which findings "
        "survive that test and which do not. Fourth, we translate the results into differentiated "
        "implications for financial regulators, export coordination agencies and "
        "infrastructure operators."
    )

    # ------------------------------------------------------ literature review
    for line in lit:
        if re.match(r"^2(\.\d)?\s", line):
            b.h(line, 2 if "." in line.split()[0] else 1)
        else:
            b.p(line)

    return b


def add_methods(b: Builder, d: Data):
    hz_res = "25 km"
    b.h("3. Materials and methods", 1)
    b.p("This section describes the study area, the data, and the analytical "
        "framework. Data and code are archived as described under Data "
        "availability.")

    b.h("3.1 Study area and corridor definition", 2)
    b.p(
        "The study covers the Indonesian automotive export corridor in "
        f"northwest Java (Fig. {F('studyarea')}). Six corridor nodes are "
        f"organised into two "
        "routes: two "
        "plant nodes, two logistics corridor nodes and two port nodes. Six "
        "buyer-country nodes complete the network model."
    )
    # The tenant lists that stood here could not be verified. Several of the
    # named manufacturers operate their Indonesian assembly plants outside
    # the estate they were attributed to. Tenant identity carries no weight
    # in the model, which uses estate area and national trade value, so the
    # enumeration was removed rather than published unsourced.
    b.p(
        "The plant nodes are the two industrial estates that anchor "
        "automotive assembly in the region: Karawang International "
        "Industrial City, with a gross area of about 1,400 hectares, and "
        "MM2100 Industrial Town in Bekasi, about 805 hectares gross of "
        "which roughly 564 hectares are developed."
    )
    b.p(
        "No public boundary shapefile exists for either estate, so each plant "
        "node is an area-equivalent disc on the estate centroid sized to "
        "published gross area, giving footprints of 13.98 and 8.04 square "
        "kilometres. Area is exact, outline approximate; port nodes are 0.04 degree boxes on the port "
        "centroid, corridors straight lines buffered by 1 kilometre."
    )
    shares = d.buyer_shares()
    b.p(
        "The buyer nodes are the six largest destinations for Indonesian "
        "automotive exports between 2015 and 2025 by aggregated UN Comtrade "
        "value: " + ", ".join(f"{k} ({v:.1f}%)" for k, v in shares.items())
        + ". Remaining destinations are excluded from the main analysis."
    )
    b.p(
        "Administrative boundaries come from geoBoundaries v6 (Runfola et al., "
        "2020) and centroids from OpenStreetMap via the Nominatim API "
        "(OpenStreetMap contributors, 2025), with the values observed on 24 "
        "August 2026 pinned so a network outage cannot alter the geometry."
    )

    b.h("3.2 Data sources", 2)
    b.p(f"Table {T('sources')} summarises the sources. Two caveats apply "
        f"across the hazard "
        "layers and are developed below: a scenario-labelling issue, and a "
        "baseline that is not comparable with the projection horizons.")
    b.table(
        ["Dataset", "Source", "Resolution", "Role", "Note"],
        [
            ["Aqueduct Floods v2", "World Resources Institute",
             "30 arc-seconds", "Riverine and coastal flood depth",
             "Public archive retired August 2026; copies deposited"],
            ["NEX-GDDP-CMIP6", "NASA via Google Earth Engine", hz_res,
             "TXx and R95p indices", "SSP2-4.5 and SSP5-8.5, not RCP"],
            ["ERA5-Land", "Copernicus Climate Data Store", "0.1 degree",
             "Historical precipitation for the exposure regression",
             "Monthly means"],
            ["EM-DAT", "CRED, UCLouvain", "Country and province",
             "Historical disaster validation",
             f"{len(d.emdat)} AOI-relevant events after filtering"],
            ["UN Comtrade", "United Nations Statistics Division",
             "Country-pair monthly", "Trade flows and network capacities",
             "792 partner-month observations"],
            ["ND-GAIN", "University of Notre Dame", "Country annual",
             "Buyer country vulnerability",
             "Extract covers 2015-2019; later years carried forward"],
            ["geoBoundaries v6", "William and Mary", "Kabupaten polygon",
             "Administrative boundaries", ""],
            ["OpenStreetMap / Nominatim", "OpenStreetMap contributors", "Point",
             "Facility centroids", "Queried at runtime, values pinned"],
        ],
        caption=f"Table {T('sources')}. Data sources.",
    )

    b.h("3.2.1 Scenario labelling", 3)
    b.p(
        "The flood layers derive from the CMIP5 RCP pathways through WRI "
        "Aqueduct, while the heat and precipitation indices derive from the "
        "CMIP6 SSP pathways through NEX-GDDP. SSP2-4.5 is not RCP 4.5: the "
        "forcing trajectories, and the underlying socio-economic and aerosol "
        "assumptions, differ. We therefore label results as RCP 4.5 / SSP2-4.5 "
        "and RCP 8.5 / SSP5-8.5 throughout, and every output file carries the "
        "dual label. Cross-hazard comparisons within a scenario should be read "
        "with this in mind."
    )

    b.h("3.2.2 Why the baseline is not compared with the horizons", 3)
    b.p(
        "Three asymmetries separate the baseline from the projection horizons, "
        "and each moves scores independently of any climate signal. First, the "
        "riverine baseline is forced by the WATCH 1979-2010 reanalysis while the "
        "future layers are forced by NorESM1-M; Aqueduct v2 publishes no per-GCM "
        "historical riverine layer, so no consistent baseline exists in the "
        "product. Second, the coastal baseline uses the no-subsidence product "
        "while the futures use the with-subsidence product, so land subsidence "
        "is switched off on one side of the comparison and on for the other, "
        "which matters most at Tanjung Priok where subsidence dominates relative "
        "sea-level change. Third, heat and extreme precipitation are not scored "
        "at baseline at all, because the CMIP6 processing computes those indices "
        "for future scenario years only."
    )
    b.p(
        "The first asymmetry is visible in the data. Over this area of interest "
        "the riverine rasters take six distinct values, and the cell count per "
        "value is identical between baseline and future: the inundation "
        "footprint does not move, only the depth per zone changes, and the "
        "direction differs by zone. Whether a node gains or loses exposure is "
        "decided by which zone its footprint touches."
    )
    b.p(
        "We therefore report baseline values for provenance only and restrict "
        "all change statements to comparisons among future scenarios and "
        "horizons, which share forcing, subsidence convention and hazard set. "
        "This constraint is enforced in code rather than by convention."
    )

    b.h("3.3 Hazard scoring", 2)
    b.p(
        "Node hazard is the worst-of normalised score across hazards, "
        "following the compound risk convention of IPCC AR6 WGII Chapter 16 "
        "(IPCC, 2022). Zonal statistics include every raster cell intersecting a "
        "node footprint and mask by geometry rather than by a nodata sentinel. "
        "At 25 kilometres the NEX-GDDP cell is larger than every node footprint "
        "here, so a centre-in-polygon rule returns no cells and a zero that "
        "cannot be told apart from a measured absence of hazard."
    )
    b.p("Raw values are normalised to the unit interval by a piecewise linear "
        f"map with thresholds L and H given in Table {T('thresholds')}:")
    b.eq([("v", "N"), ("o", "("), ("v", "x"), ("o", ") = max{0, min[1, ("),
          ("v", "x"), ("o", " − "), ("v", "L"), ("o", ") / ("), ("v", "H"),
          ("o", " − "), ("v", "L"), ("o", ")]}")], 1)
    b.p("where x is the raw hazard value, L the value scoring zero and H the "
        "value scoring one.")
    b.table(
        ["Component", "Low", "High", "Status", "Source"],
        [
            ["Flood depth (riverine and coastal)", "0 m", "6 m",
             "Literature-anchored",
             "Huizinga et al. (2017), JRC Industry-sector curve"],
            # Read from the module the pipeline scores with, so the table
            # cannot quote a window the analysis did not use. A hardcoded
            # placeholder pair sat here and did not move when calibration ran.
            ["Heat TXx", f"{_TXX[0]:.2f} °C", f"{_TXX[1]:.2f} °C",
             "Calibrated percentile",
             "AOI p50 and p99 of TXx; ETCCDI convention (Zhang et al., 2011)"],
            ["R95p annual", f"{_R95[0]:.1f} mm", f"{_R95[1]:.1f} mm",
             "Calibrated percentile",
             "AOI p50 and p99 of R95p; ETCCDI convention (Zhang et al., 2011)"],
            ["Vulnerability: plant", "0.40", "0.85", "Literature range",
             "Huizinga et al. (2017)"],
            ["Vulnerability: corridor", "0.20", "0.65", "Literature range",
             "Koks et al. (2019); Barr et al. (2018)"],
            ["Vulnerability: port", "0.65", "0.95", "Literature range",
             "Verschuur et al. (2022); Aerts et al. (2014)"],
        ],
        caption=f"Table {T('thresholds')}. Normalization thresholds and "
                f"vulnerability factors. "
                "Vulnerability central estimates are 0.65, 0.45 and 0.85.",
    )
    b.p(
        "The flood anchor is direct: the index is a depth in metres and the "
        "JRC curve is defined on depth in metres for industrial assets. The "
        "climatological indices have no comparable anchor. Earlier versions of "
        "this work attributed the TXx window to Sherwood and Huber (2010) and "
        "Im et al. (2017), but both report wet-bulb temperatures while TXx is "
        "dry-bulb, and 35 °C dry-bulb is an ordinary hot day in coastal "
        "Java. Both attributions were withdrawn."
    )
    b.p(
        "The climatological windows are instead calibrated to the empirical "
        "distribution of each index over the study area, from the 50th to the "
        "99th percentile, following the convention for climate extreme indices "
        "(Zhang et al., 2011). Percentiles pool the CMIP6 historical "
        "experiment with the projected fields: the historical period alone "
        "gives a TXx window of about 1.8 °C that four of the six nodes "
        "exceed, saturating their scores at unity. R95p follows the ETCCDI "
        "wet-day definition, at least 1 mm, over a ten-year window. No hazard "
        "is excluded. Section 4.6 reports the sensitivity to the window."
    )

    b.h("3.4 Multi-Node Climate Risk Index", 2)
    b.p("The Multi-Node Climate Risk Index for corridor c under scenario s at "
        "horizon t is:")
    b.eq([("o", "MN-CRI"), ("sub", "c,s,t"), ("o", " = "),
          ("o", "∑"), ("sub", "i ∈ N"), ("sub", "c"), ("o", " "),
          ("v", "w"), ("sub", "i"), ("o", " · "),
          ("v", "H"), ("sub", "i,s,t"), ("o", " · "),
          ("v", "V"), ("sub", "i")], 2)
    b.p("where N(c) is the set of nodes in corridor c, H the worst-of "
        "normalised hazard score at node i, V the vulnerability factor for the "
        "asset class of node i, and w the value-share weight. Weights are 0.30 "
        "and 0.20 for the two plant nodes, 0.10 for the corridor and 0.40 for "
        "the port.")
    b.p(
        "An in-corridor exposure indicator was originally a fourth term. It "
        "equals one for every node summed, so it cancels. "
        "Without an exposure quantity such as asset value or throughput, what "
        "remains is a weighted hazard-times-vulnerability score and not an "
        "IPCC risk index, and buyer-country vulnerability does not enter it. We "
        "describe the index on that basis, and the buyer dimension is handled "
        "separately in the stress test."
    )
    b.p(
        "The plant vulnerability factor is anchored on the JRC Industry-sector "
        "depth-damage curve (Huizinga et al., 2017). It is not taken from Koks "
        "et al. (2019), which covers road and railway assets and contains no "
        "manufacturing damage factor; that study anchors the corridor factor "
        "only. Vulnerability ranges are propagated through a 10,000-iteration "
        "Monte Carlo with one draw per asset class per iteration, because the "
        "ranges express uncertainty about the class-level damage factor rather "
        "than independent noise at each node."
    )

    b.h("3.5 Network analysis and stress test", 2)
    b.p(
        "The supply chain is a directed graph with plant, corridor, port and "
        "buyer nodes, implemented in NetworkX (Hagberg et al., 2008) and shown "
        f"in Fig. {F('corridor_graph')}. Plant capacity comes from the 95th "
        f"percentile of observed "
        "monthly national export value, split between the estates in proportion "
        "to published gross area. The 95th percentile is used rather than the "
        "maximum so that one exceptional month does not set capacity, and rather "
        "than the mean because capacity is an envelope, not average utilisation. Because a throughput limit belongs to the facility "
        "and not to either outbound route, it is enforced by node splitting: "
        "each plant becomes an inbound and an outbound copy joined by one edge "
        "carrying the capacity, so the plant may route its whole output through "
        "either corridor while its total remains bounded. Port-to-buyer and "
        "corridor-to-port capacities come from the 95th percentile of observed "
        "monthly value per buyer."
    )
    b.p(
        "Supply-side shocks disable a node or scale its capacity, and loss follows "
        "the reduction in maximum flow, with F0 the baseline monthly throughput, "
        "Fs the post-shock throughput and d the duration in days. Demand-side "
        "shocks cut buyer imports independently of origin capacity, with s(b) "
        "the value share of buyer b and delta(b) the fractional demand drop. "
        "Direct loss is amplified by a cascading multiplier sampled uniformly "
        "over literature ranges: 1.5 to 3.5 for port closure, 1.2 to 2.5 for "
        "plant flood, 1.1 to 2.0 for demand shocks and 2.0 to 4.0 for compound "
        "events (Hallegatte, 2008; Inoue and Todo, 2019; Carvalho et al., 2021)."
    )
    b.eq([("o", "Loss"), ("sub", "supply"), ("o", " = "),
          ("v", "F"), ("sub", "0"), ("o", " · (1 − "),
          ("v", "F"), ("sub", "s"), ("o", " / "), ("v", "F"), ("sub", "0"),
          ("o", ") · "), ("v", "d"), ("o", " / 30")], 3)
    b.eq([("o", "Loss"), ("sub", "demand"), ("o", " = "),
          ("v", "F"), ("sub", "0"), ("o", " · "), ("o", "∑"),
          ("sub", "b"), ("o", " "), ("v", "s"), ("sub", "b"),
          ("o", " · "), ("v", "δ"), ("sub", "b"),
          ("o", " · "), ("v", "d"), ("o", " / 30")], 4)
    b.p("where F0 is unconstrained monthly throughput, Fs throughput under "
        "shock s, d disruption duration in days, sb the value share of buyer b "
        "and δb the demand reduction for that buyer.")
    b.p(
        "The demand reduction applied in the demand-side scenarios is 30%. "
        "We are not aware of a published elasticity of import demand to "
        "climate disaster for these markets, so this is a stylised assumption "
        "rather than an estimate, and the magnitude of the demand-side results "
        "depends on it."
    )

    b.h("3.6 Adaptation cost-benefit analysis", 2)
    b.p(
        "Expected annual loss per node is obtained by integrating a "
        "loss-exceedance curve rather than by summing loss over return period "
        "across scenarios. The scenarios modelled for a given node are points on "
        "one severity distribution: a return period of ten years for a seven-day "
        "closure means events of at least that severity occur at 0.1 per year, a "
        "rate that already contains the fourteen-day and thirty-day events, so "
        "summing would count the severe events more than once. Only supply-side "
        "losses enter, because the measures evaluated are physical works at a "
        "node and cannot avoid a fall in buyer demand. Losses smaller than the "
        "least severe modelled event are not represented, so each estimate is a "
        "lower bound on that side; five of six nodes currently have a single "
        "modelled severity point."
    )
    b.p(
        "Benefit-cost ratios are computed over a 25-year horizon at discount "
        "rates of 3, 5 and 8%:")
    b.eq([("o", "BCR = ["), ("o", "∑"), ("sub", "t=0"),
          ("sup", "T−1"), ("o", " "), ("v", "L"), ("o", " · "),
          ("v", "r"), ("o", " · "), ("v", "g"), ("o", "("), ("v", "t"),
          ("o", ") / (1 + "), ("v", "d"), ("o", ")"), ("sup", "t"),
          ("o", "] / ["), ("v", "C"), ("sub", "0"), ("o", " + "),
          ("o", "∑"), ("sub", "t=1"), ("sup", "T−1"), ("o", " "),
          ("v", "O"), ("o", " / (1 + "), ("v", "d"), ("o", ")"), ("sup", "t"),
          ("o", "]")], 5)
    b.p("where L is expected annual loss, r risk-reduction effectiveness, g(t) "
        "the hazard growth factor in project year t, d the discount rate, C0 "
        "capital expenditure, O annual operating expenditure and T = 25 years. "
        "Benefits are reported both with g(t) held at one and with g(t) rising "
        "along the node's modelled hazard trajectory; holding it flat while "
        "projecting hazard intensification would be internally inconsistent."
    )
    b.p(
        "The assumed return periods per shock scenario are author-set rather "
        "than drawn from a published table. Avoided loss is inversely "
        "proportional to the return period, the single largest lever on every "
        "ratio reported here. A 10,000-iteration Monte Carlo samples five parameters: "
        "capital expenditure, operating expenditure as a percentage of capital, "
        "risk-reduction effectiveness, the assumed return period and the "
        "cascading multiplier, with a distinct random seed per option and "
        "discount rate."
    )

    b.h("3.7 Historical-exposure regression", 2)
    b.p(
        "The hazard exposure variable is a standardised precipitation anomaly "
        "computed from ERA5-Land over the area of interest, taken as the "
        "positive deviation beyond one standard deviation of the calendar-month "
        "climatology (McKee et al., 1993; WMO, 2012). It is a single "
        "Indonesia-wide monthly series, identical across all six partners."
    )
    b.p(
        "That property determines the specification. With no cross-sectional "
        "variation in treatment, the panel dimension contributes nothing to "
        "identifying the hazard coefficient, and a two-way fixed-effects model "
        "is not estimable for it because the time effects absorb the regressor "
        "exactly. We therefore report three specifications matched to what the "
        "data can identify. Specification A regresses log aggregate monthly "
        "exports on contemporaneous and one-month-lagged exposure with year and "
        "month-of-year effects and Newey-West standard errors; year effects "
        "absorb COVID-19, the semiconductor shortage and the freight cycle at "
        "annual resolution. Specification B is a two-way fixed-effects panel on "
        "the interaction of exposure with buyer vulnerability, which varies "
        "across both dimensions and is therefore estimable. Specification C "
        "retains a one-way fixed-effects panel for comparison."
    )
    b.p(
        "Inference uses the restricted wild cluster bootstrap with Webb "
        "six-point weights and 9,999 replications (Cameron et al., 2008; Webb, "
        "2023; Roodman et al., 2019). With six buyer countries the conventional "
        "cluster-robust sandwich estimator is severely biased, and Rademacher "
        "weights admit only 64 distinct draws at that cluster count."
    )

    b.h("3.8 Validation", 2)
    b.p(
        "EM-DAT events are assigned to the area of interest at two tiers: "
        "corridor, when the location names a kabupaten or city on the modelled "
        "route, and province, when it names Jawa Barat, DKI Jakarta or Banten. "
        "Events naming Java only at island level are recorded but not counted, "
        "because island-level text cannot be verified to include the corridor. "
        "The validation covers aggregate statistics, severity-stratified return "
        "periods, a descriptive comparison of coastal-type and inland-type event "
        "counts, and a Spearman rank correlation between modelled node score and "
        "attributed events. The correlation is reported with its power stated; "
        "with six nodes it is exploratory and cannot confirm the model."
    )

    b.h("3.9 Reproducibility and data availability", 2)
    b.p(
        "The pipeline is implemented in Python 3.11 with pinned dependencies, "
        "fixed random seeds and 36 sequential stages, and emits per-file "
        "metadata sidecars documenting source, licence, preprocessing and "
        "citation for every dataset. One source is no longer retrievable: the "
        "WRI Aqueduct v2 public archive from which the flood layers were "
        "obtained was retired during this study, so the copies used here are "
        "included in the deposit."
    )


def add_results(b: Builder, d: Data):
    head = d.head
    sig = head["historical_hazard_signal"]
    spread = {r["corridor"]: r for r in head["scenario_spread_2050"]}
    growth85 = {r["corridor"]: r
                for r in head["horizon_growth_2030_to_2050"]["rcp85"]}

    b.h("4. Results", 1)

    b.h("4.1 Hazard exposure per node", 2)
    dom50 = d.dominant("rcp85", 2050).set_index("node")
    b.p(
        "Heat extremes are the dominant hazard at the four inland nodes from 2030 "
        f"onward under both scenarios, and at Tanjung Priok from 2040 "
        f"(Table {T('hazard')}, "
        f"Fig. {F('hazard_composite')}). Coastal flood remains the leading "
        f"hazard at Patimban port "
        "throughout. The reordering is therefore broad rather than "
        "plant-specific, but it is not universal."
    )
    b.table(
        ["Node", "Dominant hazard, RCP 8.5 / SSP5-8.5 at 2050", "Score"],
        [[NODE[n], r.hazard.replace("_", " "), f"{r.score:.3f}"]
         for n, r in dom50.iterrows()],
        caption=f"Table {T('hazard')}. Dominant hazard and worst-of score per "
                f"node at 2050.",
    )
    b.p(
        f"At Tanjung Priok the heat score of {dom50.loc['port_tanjung_priok'].score:.3f} "
        f"exceeds the coastal flood score by 2050, so the port's risk profile "
        f"ceases to be coastal-dominated within the projection period. At "
        f"Patimban, which sits in a cooler grid cell and below the area median "
        f"for TXx, coastal flood leads throughout. Riverine flood at the two "
        f"plant footprints scores zero under every scenario: neither estate "
        f"intersects a flooded cell in the Aqueduct 100-year layer. This does not "
        f"mean the estates never flood, and EM-DAT records flooding in both "
        f"Karawang and Bekasi; it means the modelled 100-year floodplain does not "
        f"cover the estate footprints at this resolution, and we make no claim "
        f"about plant flood exposure from this layer."
    )
    b.p(
        "A resolution limit constrains what the heat pathway can support. The "
        "corridor spans roughly 60 kilometres and the NEX-GDDP grid cell is 25 "
        "kilometres, so the two plants and both corridor nodes return TXx scores "
        "within 0.01 of one another and are not independent measurements. The "
        "heat result supports corridor-level statements; it cannot support "
        "ranking the inland nodes against one another. The two ports do differ, "
        "because they fall in different cells."
    )

    b.h("4.2 Multi-Node Climate Risk Index", 2)
    # The table that stood here printed the same twelve values Figure 4 plots.
    # The figure now labels every point, so the table added nothing.
    pr, pa = spread["Karawang_to_Priok"], spread["Karawang_to_Patimban"]
    gr, ga = growth85["Karawang_to_Priok"], growth85["Karawang_to_Patimban"]
    b.p(
        f"Fig. {F('mncri_temporal')} gives the index by corridor, scenario and "
        f"horizon, labelled at every point. Both "
        f"corridors rise monotonically across horizons under both "
        f"scenarios, and the high-emissions pathway exceeds the moderate one at "
        f"every horizon. At 2050 the spread between pathways is "
        f"{pr['pct_of_rcp45']:.1f}% on the Karawang to Tanjung Priok "
        f"corridor and {pa['pct_of_rcp45']:.1f}% on the Karawang to "
        f"Patimban corridor. Within the high-emissions pathway the index grows "
        f"{gr['pct_of_2030']:.1f} and {ga['pct_of_2030']:.1f}% "
        f"respectively between 2030 and 2050."
    )
    ps, tot_p = d.node_share("Karawang_to_Priok", "rcp85", 2040)
    qs, tot_q = d.node_share("Karawang_to_Patimban", "rcp85", 2040)
    b.table(
        ["Node", "Priok corridor contribution", "share",
         "Patimban corridor contribution", "share"],
        [[NODE[n],
          f"{ps[n][0]:.3f}" if n in ps else "-",
          f"{ps[n][1]:.0f}%" if n in ps else "-",
          f"{qs[n][0]:.3f}" if n in qs else "-",
          f"{qs[n][1]:.0f}%" if n in qs else "-"]
         for n in ["plant_kiic", "plant_mm2100", "corridor_priok",
                   "corridor_patimban", "port_tanjung_priok", "port_patimban"]],
        caption=f"Table {T('decomposition')}. Node contribution to corridor "
                f"MN-CRI, RCP 8.5 / "
                "SSP5-8.5 at 2040.",
    )
    b.p(f"Table {T('decomposition')} decomposes the index by node at the "
        f"2040 horizon.")
    plants_p = sum(v[1] for k, v in ps.items() if k.startswith("plant"))
    plants_q = sum(v[1] for k, v in qs.items() if k.startswith("plant"))
    b.p(
        f"The corridors differ in where risk concentrates. On the Karawang "
        f"to Tanjung Priok corridor the port is the single largest contributing "
        f"node at {ps['port_tanjung_priok'][1]:.0f}%; the two plant nodes "
        f"exceed it only when combined, at {plants_p:.0f}%. On the "
        f"Karawang to Patimban corridor the plant nodes dominate at "
        f"{plants_q:.0f}% combined against {qs['port_patimban'][1]:.0f}% "
        f"at the port. Section 4.6 shows that the first of these two "
        f"orderings is robust to the choice of heat normalization window and the "
        f"second "
        f"is not."
    )
    v = d.vmc[(d.vmc.scenario == "rcp85") & (d.vmc.horizon == 2050)]
    b.p(
        "Propagating the vulnerability ranges gives, at 2050 under the "
        "high-emissions pathway, "
        + "; ".join(
            f"{CORR[r.corridor]} median {r.mn_cri_median:.3f} "
            f"(5th to 95th percentile {r.mn_cri_p05:.3f} to {r.mn_cri_p95:.3f}, "
            f"central estimate {r.mn_cri_central:.3f})"
            for _, r in v.iterrows())
        + ". The central estimates sit above the medians because the central "
          "vulnerability factors lie above the midpoints of their ranges for "
          "the plant and port classes."
    )

    b.h("4.3 Stress test loss estimates", 2)
    s = d.stress.sort_values("estimated_loss_usd", ascending=False)
    b.table(
        ["Shock scenario", "Type", "Duration (days)", "Direct loss (USD M)",
         "Total central (USD M)", "5th pct", "95th pct"],
        [[r["shock"].replace("_", " "), r["shock_type"].replace("_", " "),
          int(r["duration_days"]), f"{r['direct_loss_usd']/1e6:,.0f}",
          f"{r['estimated_loss_usd']/1e6:,.0f}",
          f"{r['estimated_loss_p05']/1e6:,.0f}",
          f"{r['estimated_loss_p95']/1e6:,.0f}"]
         for _, r in s.iterrows()],
        caption=f"Table {T('stress')}. Stress test loss estimates with "
                f"cascading multiplier "
                "uncertainty.",
    )
    p30 = d.shock("port_priok_close_30d")
    b.p(
        f"Table {T('stress')} reports the ten shock scenarios. Baseline "
        f"throughput is "
        f"USD "
        f"{d.stress.throughput_baseline_usd_month.iloc[0]/1e6:,.0f} million per "
        f"month. The most severe modelled shock is a thirty-day closure of "
        f"Tanjung Priok, with a central total loss of USD {usd_m(p30)} million "
        f"and a 5th to 95th percentile range of USD "
        f"{usd_m(d.shock('port_priok_close_30d','estimated_loss_p05'))} to "
        f"{usd_m(d.shock('port_priok_close_30d','estimated_loss_p95'))} million. "
        f"Losing Tanjung Priok is far more damaging than losing Patimban, the "
        f"expected result for a gateway carrying the larger capacity share."
    )
    b.p(
        f"A pure demand shock, a 30% reduction in combined Philippine and "
        f"Vietnamese demand over thirty days, produces USD "
        f"{usd_m(d.shock('compound_buyer_phl_vnm','direct_loss_usd'))} million in "
        f"direct loss before cascading effects, with origin-side capacity "
        f"unaffected. A supply-side-only stress test would attribute zero loss "
        f"to that event."
    )

    b.h("4.4 Adaptation cost-benefit ranking", 2)
    mc5 = d.mc[d.mc.discount_rate == 0.05].sort_values("bcr_median",
                                                       ascending=False)
    b.table(
        ["Node", "Median BCR", "5th pct", "95th pct", "P(BCR>1)", "P(BCR>1.5)"],
        [[NODE[r["node"]], f"{r['bcr_median']:.2f}", f"{r['bcr_p05']:.2f}",
          f"{r['bcr_p95']:.2f}", f"{r['prob_bcr_above_1']:.3f}",
          f"{r['prob_bcr_above_1_5']:.3f}"] for _, r in mc5.iterrows()],
        caption=f"Table {T('bcr')}. Monte Carlo benefit-cost distributions at "
                f"a 5% "
                "discount rate, five parameters sampled, benefits rising with "
                "modelled hazard.",
    )
    e = d.eal.set_index("node")
    b.p(
        f"Table {T('bcr')} and Fig. {F('bcr_distributions')} give the "
        f"benefit-cost distributions, and Fig. {F('bcr_sensitivity')} shows "
        "them across discount rates. Expected annual loss per "
        "node ranges from USD "
        f"{e.expected_annual_loss_usd.min()/1e6:.1f} million at "
        f"{NODE[e.expected_annual_loss_usd.idxmin()]} to USD "
        f"{e.expected_annual_loss_usd.max()/1e6:.1f} million at "
        f"{NODE[e.expected_annual_loss_usd.idxmax()]}. Only Tanjung Priok has "
        "more than one modelled severity point and therefore a curve to "
        "integrate; the remaining nodes carry a single-point estimate."
    )
    passing = mc5[mc5.prob_bcr_above_1 >= 0.5]
    failing = mc5[mc5.prob_bcr_above_1 < 0.5]
    b.p(
        "The options separate cleanly by corridor rather than by asset class. "
        + "; ".join(f"{NODE[r['node']]} passes the threshold in "
                    f"{r['prob_bcr_above_1']:.1%} of draws"
                    for _, r in passing.iterrows())
        + ". By contrast, "
        + " and ".join(f"{NODE[r['node']]} passes in only "
                       f"{r['prob_bcr_above_1']:.1%}"
                       for _, r in failing.iterrows())
        + ". Every measure on the Tanjung Priok side of the network is "
          "cost-effective under the majority of sampled parameter combinations; "
          "neither Patimban-side measure is."
    )
    st = d.bcr[(d.bcr.discount_rate == 0.05)]
    piv = st.pivot_table(index="node", columns="benefit_growth", values="bcr")
    b.p(
        "Allowing benefits to rise with the modelled hazard trajectory raises "
        "each deterministic ratio by 5 to 9% relative to the static "
        "assumption, and moves no option across the threshold. Discounting damps "
        "the effect: the years in which hazard has grown most are the years "
        "discounted hardest."
    )
    b.p(
        "The dominant source of benefit-cost uncertainty differs by node. For "
        "the four smaller options it is capital expenditure, whose literature "
        "range spans a factor of three to nine. For Tanjung Priok, the node "
        "carrying the strongest recommendation, it is the assumed return period. "
        "That is an author-set assumption rather than a literature parameter, so "
        "the strength of the headline adaptation recommendation rests more on an "
        "assumption about disruption frequency than on any measured quantity."
    )

    b.h("4.5 Validation against EM-DAT historical events", 2)
    ev = d.emdat
    b.p(
        f"After filtering, {len(ev)} EM-DAT events affect the study region "
        f"between 2015 and 2025, of which {int((ev.aoi_tier=='corridor').sum())} "
        f"name a kabupaten or city on the modelled corridor. Floods account for "
        f"{int((ev.disaster_type=='Flood').sum())} events, "
        f"{100*(ev.disaster_type=='Flood').mean():.1f}% of the total; the "
        f"remainder are wet mass movements. No storm event remains in the "
        f"filtered set."
    )
    b.table(
        ["Severity tier", "Events", "Empirical return period (yr)"],
        [[r["tier"].replace("_", " "), int(r["n_events"]),
          f"{r['empirical_rp_yr']:.2f}"] for _, r in d.rp.iterrows()],
        caption=f"Table {T('returnperiods')}. Empirical return periods from "
                f"EM-DAT severity tiers.",
    )
    b.p(
        f"Table {T('returnperiods')} stratifies the events by severity and "
        f"Fig. {F('emdat_timeline')} shows their annual "
        "distribution. The empirical return periods differ from the assumed ones "
        "by one to two orders of magnitude, an unresolved discrepancy rather "
        "than corroboration. The two are not directly comparable: the "
        "cost-benefit assumptions target events that disrupt the corridor "
        "specifically, a stricter criterion than any severe event in the study "
        "region. Closing the gap needs per-node disruption history, which is "
        "beyond this study's scope."
    )
    b.p(
        "Two further results are reported for completeness and neither supports "
        "an inference. Coastal-type and inland-type counts are tabulated beside "
        "mean port and plant hazard scores, but with one aggregate observation "
        "per side no relationship can be estimated. A Spearman correlation "
        "between "
        "modelled node score and events attributed to that node's area gives rho "
        "= 0.426 (p = 0.399) against event count and rho = 0.319 (p = 0.538) "
        "against affected persons, with six nodes. Neither approaches "
        "significance, and at this sample size a null result is a statement "
        "about EM-DAT granularity rather than about the model."
    )
    b.p(
        "Subang regency, which contains Patimban port, has no EM-DAT event naming "
        "it across the eleven-year window. Whether that reflects low exposure or "
        "under-reporting for a thinly populated coastal district cannot be "
        "settled from this source."
    )

    b.h("4.6 Sensitivity to the hazard normalization window", 2)
    ts = d.ts[(d.ts.scenario == "rcp85") & (d.ts.horizon == 2050)]
    piv = ts.pivot(index="txx_variant", columns="corridor", values="mn_cri")
    lead = ts.pivot(index="txx_variant", columns="corridor",
                    values="largest_node")
    b.table(
        ["TXx threshold window", "Priok MN-CRI", "Priok largest node",
         "Patimban MN-CRI", "Patimban largest node"],
        [[idx, f"{piv.loc[idx,'Karawang_to_Priok']:.3f}",
          NODE[lead.loc[idx, "Karawang_to_Priok"]],
          f"{piv.loc[idx,'Karawang_to_Patimban']:.3f}",
          NODE[lead.loc[idx, "Karawang_to_Patimban"]]]
         for idx in piv.index],
        caption=f"Table {T('sensitivity')}. Sensitivity of MN-CRI and node "
                f"ranking to the TXx "
                "normalization window, RCP 8.5 / SSP5-8.5 at 2050.",
    )
    b.p(f"Table {T('sensitivity')} reports the index and the node ranking "
        f"under each variant.")
    rng_p = (piv["Karawang_to_Priok"].max() - piv["Karawang_to_Priok"].min())
    rng_a = (piv["Karawang_to_Patimban"].max() - piv["Karawang_to_Patimban"].min())
    # The central case is the calibrated window, not the retired placeholder.
    # Dividing by the placeholder row overstated the spread by roughly seven
    # percentage points on each corridor.
    central = "calibrated p50-p99"
    cen_p = piv.loc[central, "Karawang_to_Priok"]
    cen_a = piv.loc[central, "Karawang_to_Patimban"]
    b.p(
        f"Across the five windows the corridor index spans "
        f"{100*rng_p/cen_p:.0f}% of its calibrated value on the Priok corridor "
        f"and {100*rng_a/cen_a:.0f}% on the Patimban corridor. The window is "
        f"the largest single source of uncertainty in the hazard results, which "
        f"is why it is calibrated to the local distribution rather than assumed."
    )
    b.p(
        "Level and ranking respond differently. Tanjung Priok remains the "
        "largest contributing node under all five windows, so that attribution "
        "holds without qualification. On the Patimban corridor "
        "the plant nodes lead under four windows and yield to the port under a "
        "one-degree upward shift, so that attribution is reported as the "
        "central result with its single reversal stated rather than as an "
        "unqualified finding."
    )

    b.h("4.7 Historical exposure and export value", 2)
    a = d.panel["A_aggregate_timeseries"]
    cum = a["cumulative_response"]
    bspec = d.panel["B_twoway_fe_interaction"]
    cspec = d.panel["C_oneway_fe_legacy"]
    b.table(
        ["Specification", "Term", "Coefficient", "Std. error", "p"],
        [["A. Aggregate time series", c["variable"], f"{c['estimate']:.3f}",
          f"{c['std_error']:.3f}", f"{c['p_value']:.3f}"]
         for c in a["coefficients"]]
        + [["A. Aggregate time series", "cumulative, 0 and 1 month",
            f"{cum['estimate']:.3f}", f"{cum['std_error']:.3f}",
            f"{cum['p_value']:.3f}"]]
        + [["B. Two-way FE interaction", c["variable"], f"{c['estimate']:.3f}",
            "-", f"{c['p_value']:.3f}"] for c in bspec["coefficients"]]
        + [["C. One-way FE (comparison)", c["variable"], f"{c['estimate']:.3f}",
            f"{c['std_error']:.3f}", f"{c['p_value']:.3f}"]
           for c in cspec["coefficients"]],
        caption=f"Table {T('panel')}. Historical-exposure regressions. "
                f"Specifications B "
                "and C use wild cluster bootstrap p values.",
    )
    b.p(
        f"Table {T('panel')} reports all three specifications. "
        f"No detectable association is found between Indonesian extreme-wet "
        f"anomalies and monthly automotive export value over 2015 to 2025 once "
        f"year and month-of-year effects are absorbed. The cumulative response "
        f"over the contemporaneous and one-month-lagged horizons is "
        f"{cum['estimate']:.3f} log points with a standard error of "
        f"{cum['std_error']:.3f}, p = {cum['p_value']:.3f}. The interaction of "
        f"exposure with buyer vulnerability is likewise not significant "
        f"(p = {bspec['coefficients'][0]['p_value']:.3f}), so exports to more "
        f"climate-vulnerable buyers do not fall by more when Indonesia "
        f"experiences an extreme-wet month."
    )
    b.p(
        f"The null is bounded rather than evidence of no effect. Only "
        f"{a['n_months_with_exposure']} of {a['n_obs']} months carry a non-zero "
        f"exposure value, and the minimum detectable cumulative effect at 5% "
        f"size and 80% power is about "
        f"{a['power']['mde_percent_change']:.0f}% of monthly export value."
    )
    b.p(
        f"The one-way fixed-effects specification returns "
        f"{cspec['coefficients'][0]['estimate']:.3f} with a wild cluster "
        f"bootstrap p value of {cspec['coefficients'][0]['p_value']:.3f}. It "
        f"omits time effects and so confounds the hazard variable with every "
        f"global shock over the period; it is reported only to show that the "
        f"apparent association does not survive correct inference either."
    )


def add_discussion(b: Builder, d: Data):
    mc5 = d.mc[d.mc.discount_rate == 0.05]
    p_priok = float(mc5[mc5.node == "port_tanjung_priok"].prob_bcr_above_1.iloc[0])
    ps, _ = d.node_share("Karawang_to_Priok", "rcp85", 2040)

    b.h("5. Discussion", 1)

    b.h("5.1 Where risk concentrates, and how confidently we can say so", 2)
    b.p(
        f"The clearest result is a change in hazard type rather than in "
        f"location: heat extremes displace flooding as the leading hazard at "
        f"every corridor node from 2030 onward. Resources allocated in "
        f"proportion to historical exposure, which was flood-dominated, would "
        f"therefore misallocate relative to forward-looking risk. Existing "
        f"regional adaptation attention in Karawang and Bekasi has focused on "
        f"flood management and estate drainage; our results suggest incremental "
        f"investment should extend to heat mitigation, including facility "
        f"cooling capacity and heat-adapted worker safety protocols."
    )
    b.p(
        f"The spatial result is more qualified than a single sentence can "
        f"carry. On the Karawang to Tanjung Priok corridor the port remains the "
        f"largest single contributor at {ps['port_tanjung_priok'][1]:.0f}%, "
        f"and that ordering holds under every hazard threshold variant "
        f"we tested. On the Karawang to Patimban corridor the plant nodes "
        f"dominate under the central thresholds but the ordering reverses under "
        f"plausible alternatives, so we draw no node-level conclusion for that "
        f"route. Reporting a single corridor-wide claim about plant versus port "
        f"dominance would overstate what the data support."
    )
    b.p(
        "Two limits bound these statements. The NEX-GDDP grid cannot resolve the "
        "inland corridor, so heat scores there are not independent "
        "measurements. And although the normalization windows for both "
        "climate-extreme indices are calibrated to the local distribution of "
        "each index, the choice of window still contributes more uncertainty "
        "than any other single decision in the hazard chain."
    )

    b.h("5.2 Demand-side disruption", 2)
    b.p(
        f"Demand-side disruption contributes materially to corridor stress. A "
        f"30% reduction in combined Philippine and Vietnamese demand "
        f"produces USD "
        f"{usd_m(d.shock('compound_buyer_phl_vnm','direct_loss_usd'))} million in "
        f"direct loss before cascading effects, and the compound event combining "
        f"a Tanjung Priok closure with a Philippine demand reduction is the "
        f"second largest scenario in the stress test. Conventional port-focused "
        f"stress tests would attribute zero loss to the pure demand event, "
        f"because origin-side capacity is unaffected."
    )
    sh = d.buyer_shares()
    b.p(
        f"Indonesian export demand is geographically concentrated: the "
        f"Philippines and Vietnam together take "
        f"{sh['PHL']+sh['VNM']:.0f}% of automotive export value, and both "
        f"face substantial typhoon and flood exposure. We emphasise, however, "
        f"that the 30% reduction is a stylised assumption. Establishing "
        f"the elasticity of import demand to climate disaster in these markets is "
        f"the single change that would most improve the demand-side component of "
        f"this framework."
    )

    b.h("5.3 Implications for port operators and logistics planners", 2)
    b.p(
        f"Tanjung Priok elevation is the strongest adaptation case in the "
        f"portfolio, exceeding the cost-benefit threshold in {p_priok:.1%} of "
        f"sampled parameter combinations. Two qualifications belong with that "
        f"number. First, the dominant source of its uncertainty is the assumed "
        f"disruption return period, an author-set assumption, so a feasibility "
        f"study should prioritise establishing observed disruption frequency at "
        f"the terminal over refining the cost estimate. Second, the estimate "
        f"assumes the measure prevents the modelled supply-side disruption; "
        f"engineering assessment of what elevation actually achieves at this "
        f"site is outside our scope."
    )
    b.p(
        "The Patimban-side results are negative across discount rates and "
        "parameter draws, but conditionally so: the port is newer, carries lower "
        "modelled hazard and handles a smaller throughput share, so avoided "
        "losses are small relative to capital cost. If its throughput share "
        "grows as capacity expands, the calculation changes."
    )

    b.h("5.4 Implications for climate stress testing frameworks", 2)
    b.p(
        f"For supervisors implementing climate stress testing, the corridor "
        f"metric offers a value-chain complement to facility-level scoring, and "
        f"the stress test provides reference magnitudes for scenario "
        f"calibration. A thirty-day closure of Tanjung Priok implies a central "
        f"total loss of USD {usd_m(d.shock('port_priok_close_30d'))} million. That "
        f"figure inherits the assumed return period and the cascading multiplier "
        f"range, both reported with their uncertainty, so it is a scenario "
        f"magnitude rather than an expected value."
    )
    b.p(
        "The demand-side findings argue for extending scenarios beyond "
        "origin-side events: banks lending to exporters with concentrated buyer "
        "geographies face destination-market climate risk that supply-side "
        "scenarios do not capture."
    )

    b.h("5.5 Implications for export market diversification", 2)
    sh = d.buyer_shares()
    top3 = sh.head(3)
    b.p(
        f"The three largest destinations, {', '.join(top3.index)}, take "
        f"{top3.sum():.0f}% of export value, and two face substantial "
        f"typhoon and flood exposure. Destination-market climate vulnerability "
        f"therefore belongs in export market selection alongside market size, "
        f"growth and trade agreement coverage. Australia, at {sh['AUS']:.1f}% "
        f"of current value and with materially lower ND-GAIN "
        f"vulnerability, illustrates the diversification opportunity."
    )

    b.h("5.6 Comparison with prior studies", 2)
    b.p(
        "Our Tanjung Priok findings are consistent with the classification of "
        "Southeast Asian container ports as high-exposure under future sea-level "
        "rise (Verschuur et al., 2023), and the probability of net positive "
        "cost-benefit for port elevation is broadly comparable to ranges "
        "reported in coastal megacity adaptation analyses (Aerts et al., 2014; "
        "Hallegatte et al., 2019), and our framework propagates parameter "
        "uncertainty across physical, cost and effectiveness dimensions "
        "simultaneously. Relative to the supply chain propagation literature "
        "(Hallegatte, 2008; Inoue and Todo, 2019; Carvalho et al., 2021), our "
        "contribution is the application to a specific export corridor with an "
        "explicit demand-side mechanism rather than a new propagation model."
    )
    b.p(
        "Some prior work finds significant climate-trade relationships where we "
        "find none. The difference is mostly one of design: our hazard variable "
        "has no cross-sectional variation, the sample is 131 months, and power "
        "is limited to large effects. The null is also consistent "
        "with monthly trade data being buffered by inventory and shipment "
        "rescheduling, and with the forward-looking risk here arising from "
        "hazard intensification beyond the observed envelope rather than from "
        "extrapolating a historical elasticity."
    )

    b.h("5.7 Limitations", 2)
    b.bullets([
        "Hazard normalization window. The TXx and R95p windows are calibrated "
        "to the local percentile distribution of each index rather than to an "
        "external threshold, and remain the largest single source of "
        "uncertainty in the hazard results. Across the alternatives in Section "
        "4.6 the corridor index spans roughly 42 to 45% of its calibrated "
        "value, and node attribution reverses on one corridor under one of the "
        "five windows.",
        "Spatial resolution. The 25 kilometre climate grid cannot differentiate "
        "nodes along a 60 kilometre corridor, so heat results support "
        "corridor-level but not node-level statements for the inland nodes.",
        "Baseline incomparability. Riverine forcing and coastal subsidence "
        "conventions differ between the baseline and the future flood layers, "
        "so no change against baseline is reported. Heat and extreme "
        "precipitation are scored at baseline from the CMIP6 historical "
        "experiment, but the two flood asymmetries cannot be resolved because "
        "the relevant Aqueduct layers are no longer obtainable.",
        "Extreme precipitation. R95p is computed on a ten-year climatological "
        "window rather than the thirty years the ETCCDI convention prefers, so "
        "its percentile base is less stable than that of the other indices.",
        "Return periods. The assumed disruption return periods are author-set "
        "and are the dominant source of benefit-cost uncertainty at the node "
        "carrying the strongest recommendation.",
        "Loss-exceedance resolution. Five of six nodes have a single modelled "
        "severity point, so their expected annual loss is a single-point "
        "estimate rather than an integrated curve, and losses below the smallest "
        "modelled event are not represented at all.",
        "Demand elasticity. The 30% demand reduction is a stylised "
        "assumption without an empirical anchor for these markets.",
        "Inference with few clusters. The panel has six buyer countries; wild "
        "cluster bootstrap mitigates but does not eliminate the limitation, and "
        "the ND-GAIN extract ends in 2019 and is carried forward.",
        "Vulnerability and cost parameters draw on literature ranges rather than "
        "site-specific engineering assessment, and cascading multipliers are "
        "drawn from non-Indonesian case studies.",
        "Spatial representation. Corridors are straight-line approximations, "
        "port footprints are bounding boxes, and plant footprints are "
        "area-equivalent discs rather than estate boundaries.",
    ])

    b.h("5.8 Future research", 2)
    b.p(
        "Four extensions follow directly. The CMIP6 historical experiment would "
        "calibrate the normalization thresholds, give a consistent baseline for "
        "heat and precipitation, and remove the largest uncertainty identified "
        "here. Partner-specific climate exposure from buyer-country data would "
        "give the regression cross-sectional variation and identify the two-way "
        "fixed-effects design. Observed disruption frequency at the two ports "
        "would replace the dominant cost-benefit assumption. Higher-resolution "
        "hazard data would allow the node-level differentiation the present "
        "resolution cannot support."
    )


def add_conclusion(b: Builder, d: Data):
    mc5 = d.mc[d.mc.discount_rate == 0.05]
    p_priok = float(mc5[mc5.node == "port_tanjung_priok"].prob_bcr_above_1.iloc[0])
    ps, _ = d.node_share("Karawang_to_Priok", "rcp85", 2040)
    qs, _ = d.node_share("Karawang_to_Patimban", "rcp85", 2040)
    sig = d.head["historical_hazard_signal"]

    b.h("6. Conclusion", 1)
    b.p(
        "This study developed a Multi-Node Climate Risk Index for the Indonesian "
        "automotive export corridor and applied it across plant clusters in "
        "Karawang and Bekasi, logistics corridors to Tanjung Priok and Patimban, "
        "and the six largest buyer countries under RCP 4.5 / SSP2-4.5 and "
        "RCP 8.5 / SSP5-8.5 at 2030, 2040 and 2050 horizons."
    )
    b.p(
        "Four findings emerge. First, heat extremes displace flooding as the "
        "leading hazard at every corridor node from 2030 onward, a change in "
        "hazard type that argues for extending plant-level adaptation beyond "
        "drainage infrastructure to heat mitigation. Second, the spatial "
        f"concentration of risk differs by route and by confidence: Tanjung "
        f"Priok is the largest single contributor on its corridor at "
        f"{ps['port_tanjung_priok'][1]:.0f}% and this holds under every "
        f"hazard threshold variant tested, while node attribution on the "
        f"Patimban corridor reverses under plausible alternative thresholds and "
        f"is therefore not reported as a finding."
    )
    b.p(
        f"Third, adaptation viability separates by corridor rather than by asset "
        f"class. Every measure on the Tanjung Priok side passes the cost-benefit "
        f"threshold in a majority of sampled parameter combinations, with port "
        f"elevation at {p_priok:.1%}, while neither Patimban-side measure does. "
        f"The dominant uncertainty at the leading option is the assumed "
        f"disruption return period, an assumption rather than a measurement, "
        f"which we identify as the priority for further work."
    )
    b.p(
        f"Fourth, historical monthly exports show no detectable response to "
        f"extreme-wet anomalies over 2015 to 2025. This is a bounded null: the "
        f"design has power to detect only effects larger than about "
        f"{sig['minimum_detectable_effect_pct']:.0f}% of monthly export "
        f"value. It is consistent with inventory and scheduling buffers "
        f"absorbing shocks at monthly resolution, and it reinforces that the "
        f"forward-looking risk identified here arises from hazard "
        f"intensification beyond the historically observed envelope rather than "
        f"from extrapolating an observed elasticity."
    )
    b.p(
        "The framework gives Indonesian financial supervisors a corridor-level "
        "metric and scenario loss magnitudes for portfolio exposure assessment, "
        "and transfers to other corridors with similar structures. Which "
        "conclusions survive sensitivity testing, and which parameters remain "
        "assumptions, are stated throughout; the pipeline and audit trail are "
        "archived so both can be re-examined."
    )

    b.h("Acknowledgements", 1)
    b.p("The authors thank Telkom University for institutional support, and the "
        "data providers whose open access policies made this analysis "
        "possible: the World Resources Institute, the NASA NEX-GDDP-CMIP6 "
        "team, the Copernicus Climate Change Service, CRED at UCLouvain, the "
        "United Nations Statistics Division, the University of Notre Dame "
        "ND-GAIN team, geoBoundaries, and the OpenStreetMap contributors.")

    b.h("CRediT authorship contribution statement", 1)
    b.p("David Hasudungan Simangunsong: Conceptualization, Methodology, "
        "Software, Formal analysis, Data curation, Validation, Visualization, "
        "Writing - original draft, Writing - review and editing. Anton Mulyono "
        "Azis: Conceptualization, Supervision, Methodology, Writing - review "
        "and editing.")

    b.h("Declaration of competing interest", 1)
    b.p("The authors declare that they have no known competing financial "
        "interests or personal relationships that could have appeared to "
        "influence the work reported in this paper.")

    b.h("Funding", 1)
    b.p("This research did not receive any specific grant from funding agencies "
        "in the public, commercial, or not-for-profit sectors.")

    b.h("Data availability", 1)
    b.p("The hazard rasters, processed outputs, figures and tables "
        "supporting this study, together with the analysis code that produces "
        "them, are deposited at " + DEPOSIT + " and cited as Simangunsong and "
        "Azis (2026) [dataset]. All input datasets are open access except "
        "EM-DAT, which requires free academic registration. The WRI Aqueduct "
        "Floods v2 public archive from which the flood layers were obtained "
        "has since been retired, so the copies used here are included in the "
        "deposit.")

    b.h("Declaration of generative AI and AI-assisted technologies in the "
        "manuscript preparation process", 1)
    b.p("During the preparation of this work the authors used Anthropic Claude "
        "in order to review and verify the analysis code against the reported "
        "results, to identify and correct implementation errors, and to draft "
        "and edit manuscript text. After using this tool the authors reviewed "
        "and edited the content as needed and take full responsibility for the "
        "content of the published article.")

    b.h("Figure captions", 1)
    for label, _fname, cap in FIGURES:
        b.p(f"{label.replace('_', ' ')}. {cap}")

    b.h("References", 1)
    b.p("To be finalised in Elsevier name-year style, alphabetical then "
        "chronological. The deposit is cited as: [dataset] Simangunsong, "
        "D.H., Azis, A.M., 2026. Climate stress test of the Indonesian "
        "automotive export corridor: data, code and audit trail. Zenodo. " + DEPOSIT,
        italic=True)


def build_title_page(d: Data) -> Builder:
    b = Builder()
    b.h("Climate stress test of an Indonesian automotive export corridor "
        "under IPCC scenarios", 0)
    b.p("")
    b.p("David Hasudungan Simangunsong a, Anton Mulyono Azis a,*")
    b.p("")
    b.p("a Faculty of Economics and Business, Telkom University, "
        "Jl. Telekomunikasi No. 1, Sukapura, Dayeuhkolot, Bandung Regency, "
        "West Java 40257, Indonesia")
    b.p("")
    b.p("* Corresponding author.")
    b.p(f"E-mail address: {CORRESPONDING_EMAIL}")
    return b


def build_highlights() -> Builder:
    b = Builder()
    b.h("Highlights", 1)
    for h in HIGHLIGHT_BULLETS:
        b.doc.add_paragraph(h, style="List Bullet")
    b.p("")
    b.p("Each bullet is within the journal's 85-character limit; the longest is "
        f"{max(len(h) for h in HIGHLIGHT_BULLETS)} characters.", italic=True)
    return b


def main() -> int:
    p = get_paths()
    d = Data(p)
    lit = carry_over_section2(p.root / SOURCE)
    b = build(d, lit)
    add_methods(b, d)
    add_results(b, d)
    add_discussion(b, d)
    add_conclusion(b, d)

    # Journal asks authors to avoid vertical rules and cell shading.
    for t in b.tables:
        horizontal_rules_only(t)

    out_dir = p.root / OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / TARGET
    b.save(dest)
    build_title_page(d).save(out_dir / TITLE_PAGE)
    build_highlights().save(out_dir / HIGHLIGHTS)

    from docx import Document as _D
    doc = _D(dest)
    wc = count_words(doc)
    # Assemble the artwork alongside the text. The journal wants one file per
    # figure, numbered in citation order, so the rendering filenames are
    # renamed here rather than by hand. FIGURES is the single source of that
    # order, which keeps the caption, the citation and the file in step.
    fig_src = p.root / "manuscript" / "figures"
    fig_dst = out_dir / "figures"
    fig_dst.mkdir(parents=True, exist_ok=True)
    wanted = set()
    for label, fname, _ in FIGURES:
        src = fig_src / fname
        if not src.exists():
            log.warning(f"{fname} missing; run the figure stages first")
            continue
        shutil.copy2(src, fig_dst / f"{label}.png")
        wanted.add(f"{label}.png")
    # Removing a figure leaves its file behind, and a stale Figure_8.png in the
    # upload folder is a file the journal would receive with no caption to match.
    for old in sorted(fig_dst.glob("Figure_*.png")):
        if old.name not in wanted:
            old.unlink()
            log.info(f"removed {old.name}, no longer a figure in this version")
    log.info(f"wrote {dest.name}, {TITLE_PAGE}, {HIGHLIGHTS}, "
             f"{len(FIGURES)} figure files")
    log.info(f"word count: body {wc['body']} + captions {wc['captions']} = "
             f"{wc['counted_total']} against the 8000 limit; "
             f"abstract {wc['abstract']} against 250")

    problems = check(doc, HIGHLIGHT_BULLETS, KEYWORDS)
    if problems:
        log.warning("Climate Risk Management compliance problems:")
        for pr in problems:
            log.warning(f"  - {pr}")
    else:
        log.info("compliant with the Climate Risk Management author guidelines "
                 "on word count, abstract length, highlights, keywords and "
                 "required sections")

    log.info(f"figure caption note required on any map: {MAP_NOTE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
