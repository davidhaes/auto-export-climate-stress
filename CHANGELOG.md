# Changelog

> Entries below reference `notes/`, a working folder kept out of version control
> because it records intermediate states of the audit rather than the current
> one. See `notes/README.md` in a working copy, or `check/` for the reports that
> regenerate from the present state.

## 2026-08-25 — repository cleanup and submission packaging

Figures
- One shared palette in `src/auto_export_climate/viz/palette.py`. The nine
  figures had drifted into three unrelated colour schemes; two of them, a
  red-green benefit-cost traffic light and a red-purple-blue event-type set,
  were not safe under colour vision deficiency. Everything now comes from the
  Okabe-Ito set, with a single-hue blue ramp for discount rate because that
  variable is ordinal rather than categorical.
- Legend handles now match the marks they stand for. Figures 1 and 2 drew plant
  nodes as circles and described them in the legend with square swatches.
- Figure titles removed from the artwork. Elsevier puts the title in the
  caption; three of nine figures carried one and six did not.
- Explanatory notes removed from inside the images and moved into the captions,
  where the typesetter can edit them and where they stay legible at print size.
- `scripts/audit_figures.py` now checks every hex literal in every rendering
  script against the shared palette, and knows the correct script for the
  network diagram, which it had recorded as `render_maps.py`.

Pipeline
- Five stages were missing from `run_pipeline.py` and therefore not reproducible
  end to end: the network diagram, the figure audit, the parameter register, the
  deposit manifest and the manuscript build. Now 41 stages.
- `build_manuscript_docx.py` writes into `submission/` and assembles the nine
  figure files itself, renaming them into citation order from the same list that
  generates the captions.
- `audit_citations.py` reads the submitted manuscript rather than the original
  draft, and falls back to `docs/references.bib` while the reference list is
  still a placeholder.

References
- Ten verified entries added to `docs/references.bib`. Outstanding citations
  fell from nineteen to twelve; the remainder come from the carried-over
  literature review and need the author's own sources.

Repository hygiene
- `credentials.env.example` was a byte-identical copy of the real
  `credentials.env`, and was not ignored. It is now a template with placeholder
  values.
- A service-account address and a personal key path were hardcoded in
  `io_utils/gee_client.py`, a project id defaulted in `config.py`, and both
  appeared in `outputs/run_log.md`. The messages are generic and the run log is
  ignored.
- Superseded drafts, one-off scripts and scaffolding moved to `trash/`, which is
  ignored and documented in `trash/README.md`.
- README rewritten; it previously ended mid-code-block.

## 0.7.0 — 2026-08-25

Citations, thresholds, and generated documentation. See
`notes/STAGE6_RESULTS.md`.

### Fixed
- The TXx threshold range 35-40 degrees C was attributed to Sherwood and Huber
  (2010) and Im et al. (2017). **Both are wet-bulb studies; TXx is a dry-bulb
  index.** Neither supports these values. Attributions removed; the thresholds
  are now labelled uncalibrated placeholders in code and in every generated
  document, exposed via `normalize.calibration_status()`.
- `compute_regional_thresholds()` was referenced by name in the first release's
  docstrings and did not exist. Implemented, using the ETCCDI percentile
  convention (local historical p50/p99, Zhang et al. 2011). Runs as soon as the
  CMIP6 historical rasters exist.
- Plant vulnerability was attributed to "Koks et al. (2019) Table 2 mean damage
  factor for manufacturing assets". That study covers road and railway assets
  only. Re-anchored to Huizinga et al. (2017) JRC Industry-sector curve.
- Flood layers are CMIP5-RCP and climate indices are CMIP6-SSP; both were
  labelled "RCP". A `scenario_label` column now carries the dual label
  ("RCP 4.5 / SSP2-4.5") through every output.
- `docs/references.bib`: removed a duplicate `hirabayashi2013global` key, which
  silently overrides the earlier entry in most BibTeX processors. Added Cameron
  et al. (2008), Webb (2014), Roodman et al. (2019) and Zhang et al. (2011).
- `run_pipeline.py` defined 19 stages and omitted EM-DAT parsing, validation,
  hazard QC, the table builders and all eight figure scripts. Now 36 stages
  covering every script.
- Table 1 rewritten: adds OpenStreetMap/Nominatim, corrects ND-GAIN coverage
  from 2015-2024 to the actual 2015-2019, records the retired Aqueduct archive
  and the unused ERA5-Land temperature files.
- Removed a zero-byte file named `1.5)']`, two Word lock files and two duplicate
  copies of `combined_scripts.txt`. Deduplicated `cdsapi` in requirements.

### Added
- `scripts/threshold_sensitivity.py` — quantifies what rests on the uncalibrated
  thresholds. **Shifting the TXx window by two degrees moves the corridor MN-CRI
  by 86-111% of its central value and flips the largest-contributing node on the
  Patimban corridor.** The Priok corridor result is robust; the Patimban one is
  not.
- `scripts/audit_citations.py` — cross-checks body citations against the
  manuscript reference list and the bib file. **51 citations detected, 26 absent
  from the reference list**, including Ward et al. (2020) and Thrasher et al.
  (2022), the two primary hazard dataset papers. Output `check/citation_audit.md`.
- `scripts/build_docs.py` — regenerates `docs/methodology.md` and
  `reports/*.md` from pipeline outputs. These had drifted to the point of
  carrying `[N/A]` coefficients, an MN-CRI of 0.760 that exists nowhere, and
  "Sample n_obs = 3.514 (representative)" against an actual 792.
- `scripts/build_deposit_manifest.py` — inventories the 160 files (6.3 MB) that
  must be deposited, with checksums and a draft data availability statement.
  Required because the Aqueduct source archive is retired and `.gitignore`
  excludes all data from the repository.

## 0.6.0 — 2026-08-25

Economics rebuilt. Every loss and every benefit-cost ratio changes; four of six
adaptation options now pass the threshold rather than one. See
`notes/STAGE5_RESULTS.md`.

### Fixed
- Plant-to-corridor edges carried a hardcoded `1e8` USD/month placeholder that
  was the binding constraint in the max-flow problem, so baseline throughput and
  every downstream loss and BCR was a function of an arbitrary round number,
  while §3.4.1 claimed capacities came from UN Comtrade. Plant capacity is now
  derived from the 95th percentile of observed monthly national exports
  (USD 958M) split by published gross estate area, and enforced as a node
  constraint via node splitting in `flow_propagation.to_flow_graph`. Baseline
  throughput USD 396M -> **USD 958M** per month. A 30-day Tanjung Priok closure
  moves from USD 500M to **USD 1,905M**.
- Expected annual loss summed `loss / RP` over scenarios that are points on one
  severity distribution, double counting the severe events. Replaced by
  `cost_benefit.expected_annual_loss`, which integrates the loss-exceedance
  curve. Tanjung Priok EAL is 12% lower than the naive sum over the same points.
  The compound scenario is excluded from node attribution with the reason
  recorded: its supply component duplicates the 14-day closure and its demand
  component is not avoidable by port adaptation.
- `RETURN_PERIOD_RANGES` was defined and never referenced. It is now sampled in
  the Monte Carlo and included in Table 10. **The return period is the dominant
  source of BCR uncertainty at Tanjung Priok**, the node carrying the paper's
  headline recommendation, ahead of capex.
- `VULNERABILITY_RANGE` was defined and never referenced, while Table 2 labels
  its bounds "Monte Carlo low/high". Implemented in
  `compute_mncri.mncri_vulnerability_monte_carlo`, one draw per asset class per
  iteration, written to `mncri_vulnerability_monte_carlo.csv`.
- Cascading-multiplier uncertainty was computed in `simulate_stress.py` and then
  ignored by the cost-benefit module, despite the docstring saying it was
  propagated. Now sampled. The Monte Carlo covers five parameters, not three.
- Benefits were flat across the 25-year horizon while the paper argues hazard
  intensifies to 2050. `cost_benefit.hazard_growth_path` scales avoided loss
  along the node's modelled hazard trajectory; both static and rising variants
  are reported.
- `bcr_monte_carlo` used `random_seed=42` for every option and discount rate, so
  all options shared one random path. Distinct seeds per option and rate,
  recorded in the output. Iterations 1,000 -> 10,000.
- `generate_table10_sensitivity.py` no longer carries hardcoded avoided-loss
  values copied from `findings.json`; it reads
  `expected_annual_loss_by_node.csv`.

### Added
- `data/processed/expected_annual_loss_by_node.csv`
- `data/processed/mncri_vulnerability_monte_carlo.csv`

## 0.5.0 — 2026-08-24

Historical-exposure regression rebuilt. The published significant negative
hazard coefficient does not survive. See `notes/STAGE4_RESULTS.md`.

### Fixed
- The manuscript states a two-way fixed-effects model; the code ran
  `time_effects=False` because `hazard_exposure` is a single Indonesia-wide
  series and is perfectly collinear with time effects. The published equation is
  not estimable and the estimated equation was not the published one. Replaced
  by three specifications matched to what the data identifies:
  - A, aggregate monthly time series with year and month-of-year effects and
    Newey-West HAC standard errors. Primary for the hazard effect. Cumulative
    response over 0 and 1 month lag: -0.088 (SE 0.156, p = 0.575). No detectable
    association. Minimum detectable effect at 80% power is 55% in monthly export
    value, reported so the null is bounded rather than open-ended.
  - B, two-way fixed effects on (exposure x buyer vulnerability), both centred.
    Primary for the buyer-vulnerability claim, and estimable where the published
    equation is not. Coefficient -0.226, p = 0.794.
  - C, the published one-way specification, retained for comparison with its
    p value recomputed.
- Six-cluster sandwich inference replaced by the restricted wild cluster
  bootstrap with Webb (2014) six-point weights, 9,999 replications, in a new
  module `econ/inference.py`. Recomputed p values: `hazard_exposure` in the
  published specification 0.016 -> **0.096**; `buyer_vuln` 0.133 -> 0.419.
- `findings.json`: `historical_hazard_signal` no longer reports
  `significant_at_5pct: true` from the six-cluster estimator. It now reports
  specification A with its power statement, and the other specifications under
  `historical_hazard_alternatives`.
- ERA5-Land precipitation conversion used a fixed 30-day month, overstating
  February by ~7% and understating 31-day months by ~3%. Corrected to actual
  days in month. The z-score is computed within calendar month so the hazard
  variable is unchanged; the reported `precip_mm_month` range moves from
  9.53-541.49 to 9.53-551.58.
- `render_charts.py` panel figure now plots specification A, so the figure and
  the headline finding refer to the same estimate.

## 0.4.0 — 2026-08-24

EM-DAT AOI filter corrected. Every EM-DAT figure in the manuscript changes; see
`notes/STAGE3_RESULTS.md` for the before/after table.

### Fixed
- `parse_emdat.py` matched a bare `"Java"` substring against the free-text
  Location field, admitting 33 of 78 events (42%) from Central Java, East Java,
  Bali, Sulawesi, Kalimantan, Papua and Sumatra. Replaced with a tiered rule
  recorded in a new `aoi_tier` column: `corridor` (kabupaten or city on the
  route), `province` (Jawa Barat / DKI Jakarta / Banten), `island` (Java at
  island level only — recorded but not counted, since it cannot be verified to
  include the corridor). AOI events 78 -> 47, of which 6 are corridor-tier. No
  rejected event names any AOI province or kabupaten.
- `validate_with_emdat.py::correlation_test` imported `scipy.stats` and computed
  no statistic, while manuscript §3.6 stated that a Spearman rank correlation
  was computed. Implemented: rho = 0.426 (p = 0.399) against event count and
  rho = 0.319 (p = 0.538) against affected persons, n = 6 nodes, reported with
  its power stated.
- `coastal_vs_inland_consistency` renamed to `coastal_vs_inland_descriptive` and
  now returns `inferential: False` with a caveat. The report no longer concludes
  that four aggregate counts establish a relationship supporting the model's
  risk attribution; that conclusion had one observation per side and pointed the
  opposite way from the numbers.
- `filter_aoi_specific_mentions` dropped Bogor and Bandung, neither of which is
  on the corridor route and which together supplied 19 of the 26 events in
  Table 12; added the missing Purwakarta; and now reports zero-count areas
  instead of omitting them, which had hidden that Subang, containing Patimban
  port, has no named event in eleven years.
- `compute_node_modeled_score` now honours `compute_mncri.EXCLUDED_HAZARDS`, so
  the score validated against EM-DAT matches the score the MN-CRI is built from.
- Catastrophic-event table no longer truncates the location field at 60
  characters, which had made a multi-province event including Jakarta and Bekasi
  read as purely Sumatran.

## 0.3.0 — 2026-08-24

Baseline-to-future comparisons removed. See `notes/STAGE2_RESULTS.md`.

### Fixed
- Baseline hazard scores were being differenced against the projection horizons
  and the result reported as a projected change. Three asymmetries sit between
  the two sides: riverine baseline is WATCH-forced while futures are NorESM1-M
  forced, coastal baseline is the `nosub` product while futures are `wtsub`, and
  heat and extreme precipitation are unscored at baseline. New module
  `scenarios/baseline.py` documents all three, exports
  `BASELINE_COMPARABLE = False`, and the constraint is now logged, written as a
  `comparable_to_future` column in `hazard_scores.csv` and
  `mncri_by_corridor.csv`, and embedded in `findings.json`.
- `findings.json`: `delta_rcp85_2050_vs_baseline` removed. Replaced by
  `scenario_spread_2050` (RCP 8.5 versus RCP 4.5 at the same horizon) and
  `horizon_growth_2030_to_2050` (same scenario on both sides).
- `validate_hazard_quality.py`: the baseline-versus-future consistency test was
  measuring the forcing and subsidence mismatch rather than a physical
  expectation. Replaced with `check_future_consistency`, testing horizon and
  scenario ordering among future layers only. Zero violations.
- Removed the claim, in `validate_hazard_quality.py` and the generated QC
  report, that a declining riverine component is consistent with Hirabayashi et
  al. (2013). That study reports a large *increase* in flood frequency for
  Southeast Asia with small uncertainty in direction. The same claim still
  stands in manuscript §5.1 and must be deleted there.
- `evaluate_adaptation.py`: shock return periods were attributed to Verschuur et
  al. (2023) "Table S3" and to Hirabayashi et al. (2013) while the same file
  described them as placeholders pending validation via a script that does not
  exist. Attributions removed; the numbers are now labelled as author-set
  assumptions. Values unchanged — recalibration is Stage 5.

### Documented
- The WRI Aqueduct v2 public S3 archive has been retired: every object under
  `AqueductFloodTool/download/` returns 404 and the prefix lists zero keys, as
  of 2026-08-24. `fetch_aqueduct.py` can no longer acquire its inputs, so the
  rasters in `data/raw/aqueduct/` must be deposited with the paper rather than
  cited by URL.

## 0.2.0 — 2026-08-24

Corrected hazard sampling. Node-level hazard scores from this release are not
comparable with 0.1.0; see `notes/STAGE1_RESULTS.md` for the before/after table
and for the manuscript sections that need rewriting.

### Fixed
- Zonal statistics returned false zeros for every node smaller than one raster
  cell. `rasterio.mask.mask` was called with the default `all_touched=False`,
  which keeps only cells whose centre lies inside the polygon; all port and
  corridor footprints are smaller than a 25 km NEX-GDDP-CMIP6 cell, so they
  selected no cells and scored 0.0. Every heat score at every port and corridor
  node in 0.1.0 was a false zero.
- R95p scored 0.0 at every node. The R95p rasters declare no nodata, so masking
  with a fill value wrote zeros outside the footprint, and the validity test
  against a `-9999` sentinel accepted them as observations.
- Both fixed by a new shared helper, `hazards/zonal.py`, which masks by geometry
  (`filled=False`) and includes every intersecting cell (`all_touched=True`).
- `plant_kiic` and `plant_mm2100` shared one 6,563 km² four-kabupaten polygon,
  making them geometrically identical and giving both the deepest flood cell in
  the region. Replaced with per-estate area-equivalent footprints built by
  `scripts/prepare_plant_footprints.py`.
- `compute_r95p_memory_optimized` evaluated a single future year per horizon and
  took the 95th percentile over all days rather than wet days. Corrected to the
  10-year climatological window already used by TXx and to the ETCCDI wet-day
  (>= 1 mm) percentile. Requires an Earth Engine re-run to take effect.
- Removed `manuscript/tables/table_7a_parameter_sensitivity.csv`, which
  disagreed with `table_10_parameter_sensitivity.csv` on every row.

### Added
- `scripts/prepare_plant_footprints.py` — per-estate hazard footprints.
- `scripts/build_manuscript_tables.py` — regenerates result tables from
  `data/processed/`, replacing hand-assembled copies.
- `EXCLUDED_HAZARDS` in `compute_mncri.py` — records, in code and in
  `mncri_parameters.csv`, that R95p is held out of the index until its rasters
  are regenerated.
- `notes/AUDIT_SCOPUS_SUBMISSION.md`, `notes/STAGE1_RESULTS.md`.

## 0.1.0 — 2026-06
- Initial public release.
- End-to-end pipeline: AOI to findings.json.
- Four core static maps, four core charts, single-file interactive HTML.
- Reports: conclusions, recommendations, executive summary, how-to-read.
- Methodology and data dictionary documented.
