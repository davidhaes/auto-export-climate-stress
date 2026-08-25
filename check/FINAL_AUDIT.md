# Final audit

Four things were checked: every reported number against its source, every
parameter against its provenance, the prose against the marks of machine
writing, and the method against the standards a reusable framework has to meet.

---

## 1. Numbers

Twenty-two headline values were extracted from `CRM_manuscript.docx` and
compared against the files that produce them. All twenty-two match.

| Quantity | Source file | Value | Match |
|---|---|---|---|
| MN-CRI Priok, RCP8.5 2050 | `mncri_by_corridor.csv` | 0.481 | yes |
| MN-CRI Patimban, RCP8.5 2050 | `mncri_by_corridor.csv` | 0.383 | yes |
| MN-CRI Priok, RCP4.5 2030 | `mncri_by_corridor.csv` | 0.346 | yes |
| 30-day Priok closure, central | `stress_test_simulation.csv` | 1,905 M | yes |
| 30-day closure, 5th percentile | `stress_test_simulation.csv` | 1,215 M | yes |
| 30-day closure, 95th percentile | `stress_test_simulation.csv` | 2,590 M | yes |
| Baseline throughput | `stress_test_simulation.csv` | 958 M/month | yes |
| P(BCR>1) Tanjung Priok | `adaptation_bcr_monte_carlo.csv` | 99.5 % | yes |
| Median BCR Tanjung Priok | `adaptation_bcr_monte_carlo.csv` | 3.72 | yes |
| Expected annual loss, Priok | `expected_annual_loss_by_node.csv` | 113.3 M | yes |
| EM-DAT AOI events | `emdat_aoi_events.csv` | 47 | yes |
| EM-DAT flood events | `emdat_aoi_events.csv` | 43 | yes |
| EM-DAT corridor-tier events | `emdat_aoi_events.csv` | 6 | yes |
| Panel cumulative p value | `panel_regression_full.json` | 0.575 | yes |
| Minimum detectable effect | `panel_regression_full.json` | 55 % | yes |
| Panel months | `panel_regression_full.json` | 131 | yes |
| Months with non-zero exposure | `panel_regression_full.json` | 19 | yes |
| Scenario spread 2050, Priok | `findings.json` | 13.1 % | yes |
| Scenario spread 2050, Patimban | `findings.json` | 15.5 % | yes |
| Spearman rho, event count | `validation_report.md` | 0.426 | yes |
| Spearman p value | `validation_report.md` | 0.399 | yes |
| Philippines export share | `exports_id_to_buyers_monthly.csv` | 38.9 % | yes |

The manuscript is generated from these files rather than typed, so a value
cannot drift from its source without the build failing. Re-run
`python scripts/build_manuscript_docx.py` after any pipeline change.

---

## 2. Parameters: which numbers are yours, and are they defensible

You asked directly which numbers are assumptions. `check/PARAMETER_REGISTER.md`
answers it in full, generated from the live code objects. The headline:

**Of 57 parameters, 26 are author assumptions, 23 are literature-based, and 8
are convention or standards-derived.**

That ratio is not disqualifying. A scenario-based stress test is entitled to
posit scenarios, and this one does so transparently. What matters is that the
paper labels them as assumptions rather than findings, and shows what rests on
them.

### The four that would change a conclusion if wrong

**Heat normalization window (35, 40 degrees C).** No valid citation exists.
Shifting it by two degrees moves the corridor index by 86 to 111 percent of its
central value and reverses which node dominates the Patimban corridor. The paper
now reports this rather than hiding it, and declines to draw the Patimban
node-level conclusion. Fixed by running the CMIP6 historical experiment and
calibrating to local percentiles per Zhang et al. (2011).

**Shock return periods (10 to 50 years).** Expected annual loss is inversely
proportional to them, making them the dominant uncertainty at Tanjung Priok, the
node carrying the strongest recommendation. Earlier drafts attributed them to
Verschuur et al. (2023) and Hirabayashi et al. (2013); neither source supports
the values, and both attributions have been removed. Fixed by calibrating
against observed corridor disruption history, which is the single most valuable
piece of missing data in the whole study.

**MN-CRI node weights (0.30 / 0.20 / 0.10 / 0.40).** These set the node
contribution shares the paper reports. The 30/20 split between the two plants
has no empirical basis. A weight sensitivity was promised in the submitted draft
as Table S3 and was never run. It should be.

**Plant capacity split by estate area.** Land area is a weak proxy for assembly
capacity, which depends on line count and shift pattern. Every plant-side loss
and benefit-cost ratio inherits it. GAIKINDO per-plant production data would
replace it.

### Assumptions that are fine as they stand

Shock durations of 7, 14 and 30 days are scenario definitions, and a stress test
may define scenarios. Discount rates of 3, 5 and 8 percent span social and
commercial time preference and are reported as a sensitivity rather than a
single value. The 25-year appraisal horizon, the 95th-percentile capacity
convention, the 10,000 Monte Carlo iterations and the 9,999 bootstrap
replications are all standard practice.

### Assumptions that need one more sentence in the paper

The capacity reduction factors, plant at 0.4 and corridor at 0.5 under
disruption, are physical claims about impairment rather than scenario labels, so
they need either an engineering basis or an explicit flag. The port throughput
split of 70/30 is described in the code as informed by GAIKINDO operational
reports but no specific table is cited; either cite it precisely or reclassify
it as an assumption. The 30 percent buyer demand reduction is already labelled
as stylised in the text, which is the right treatment.

---

## 3. Prose

The manuscript was scanned against the patterns catalogued in Wikipedia's *Signs
of AI writing*. Current state:

| Pattern | Count |
|---|---|
| Em dashes and en dashes | 0 |
| Curly quotation marks | 0 |
| Sales language (vibrant, showcase, testament, tapestry) | 0 |
| delve, foster, underscore, highlight as verb | 0 |
| "This matters", "worth noting", "We stress that" | 0 |
| Repeated sentence openings above threshold | 2, both contrastive |

Seven passages were rewritten. The signposting was removed ("This matters:"
became the claim itself), the hedge-announcements were cut ("We stress that",
"we make this explicit because", "One asymmetry is worth noting"), and four
sentences opening "We report" were varied.

The two remaining repeated openings are "On the Karawang to Tanjung Priok
corridor" and "On the Karawang to Patimban corridor", used in parallel to
contrast the two routes. That is deliberate parallelism, not a machine tic, and
it was left alone.

One note on what was not changed. The Conclusion uses "First, Second, Third,
Fourth" to enumerate four findings. That reads as formulaic in general prose but
is standard in a research conclusion, and the four items are genuinely distinct
rather than padded to reach a round number.

---

## 4. Standards and regulatory conformance

You want this method usable at scale. That means it has to sit inside the
frameworks that already govern climate risk assessment, not beside them. Where
it does and does not:

### Conforms

**ISO 14091:2021, Adaptation to climate change: guidelines on vulnerability,
impacts and risk assessment.** This is the governing standard for what the paper
does, and the paper aligns with it on the essentials: it uses IPCC-consistent
definitions of hazard, exposure, vulnerability and risk; it assesses both
present and future scenarios; and it is structured for adaptation planning at
the asset and corridor level, which the standard names as an intended use for
infrastructure and supply chain applications. Cite it in Section 3 and the
methodology gains a recognised frame instead of appearing bespoke.

**ETCCDI index definitions** (Zhang et al., 2011) for TXx and R95p, including
the wet-day threshold of 1 mm and the percentile convention that
`compute_regional_thresholds` implements.

**IPCC AR5 risk framing and AR6 WGII Chapter 16 compound risk convention** for
aggregation.

**Elsevier and CRM author requirements**, verified automatically on every build.

### Does not yet conform, and this matters for the financial-sector audience

**The paper targets bank stress testing but does not use the scenarios
supervisors expect.** Sections 5.4 and the Introduction position the work
against Bank Indonesia guidance, the OJK Climate Risk Management and Scenario
Analysis framework, and IFRS S2. Supervisory climate scenario analysis in that
setting is conventionally built on the NGFS scenario set, Orderly, Disorderly
and Hot House World, not on raw RCP or SSP pathways. A reviewer from that
community will ask why. Two options: map the RCP/SSP results onto the
corresponding NGFS narratives in a short subsection, or state plainly that the
study reports physical-risk pathways and leaves the NGFS translation to
implementers. The first is more useful; the second is at least honest.

**Transition risk is absent.** ISO 14091 distinguishes physical from transition
risk, and IFRS S2 requires both. This study covers physical risk only. That is a
legitimate scope choice for one paper, but it should be stated as a scope
boundary in Section 1 rather than left for the reader to notice.

**No formal uncertainty language.** The IPCC calibrated-likelihood vocabulary
(*likely*, *very likely*, *high confidence*) is the shared convention in this
literature. The paper currently uses ordinary English for confidence claims.
Adopting the IPCC terms where the evidence supports them would make the
confidence statements comparable with the rest of the field.

### For reuse beyond this corridor

Three things would have to be generalised before the method transfers cleanly.
The node weights are currently hardcoded for a four-node corridor and would need
a documented derivation rule. The capacity model assumes a single commodity
flowing plant to port to buyer, which does not hold for corridors with
intermediate processing. And the return periods are corridor-specific by
construction, so any new application inherits the same calibration problem
identified above rather than a transferable value.

---

## 5. What still blocks submission

Unchanged from the previous audit, and none of it is prose:

1. Two Earth Engine runs. They close the R95p exclusion, the baseline gap for
   heat and precipitation, and the threshold calibration that currently
   qualifies one of the main findings.
2. Roughly 24 missing reference-list entries, including Ward et al. (2020) and
   Thrasher et al. (2022).
3. Data deposit and DOI. Required by the journal under research data Option C,
   and made necessary in any case by the retired Aqueduct archive.
4. Title page fields, figure export at 300 dpi, and the map note on Figure 1.

Everything in sections 1 to 3 above is now verified and reproducible. Sections 4
and 5 are decisions and data collection, not corrections.
