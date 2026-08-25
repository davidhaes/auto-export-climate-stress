# Conclusions

<!-- GENERATED FILE. Edit scripts/build_docs.py, not this file. Every number below is read from data/processed/ at build time. -->

## Corridor risk

Highest modelled MN-CRI: **Karawang to Priok** under rcp85 at 2050, **0.558**.

No comparison against baseline is reported. Baseline hazard scores are reported for documentation of the historical layers used. They are NOT comparable with the projection horizons: the riverine layers differ in forcing between the two sides, and the coastal layers differ in subsidence convention. Heat and extreme precipitation are now scored at baseline from the CMIP6 historical experiment, but the two flood asymmetries cannot be resolved from the retired Aqueduct archive. Change statements in this study are restricted to comparisons among future scenarios and horizons, which share forcing, convention, and hazard set.

### Scenario spread at 2050

- Karawang to Patimban: RCP 8.5 exceeds RCP 4.5 by 25.6 percent (0.326 to 0.409).
- Karawang to Priok: RCP 8.5 exceeds RCP 4.5 by 31.3 percent (0.425 to 0.558).

### Growth from 2030 to 2050

- Karawang to Patimban, rcp45: 0.200 to 0.326, +63.0 percent.
- Karawang to Priok, rcp45: 0.290 to 0.425, +46.2 percent.
- Karawang to Patimban, rcp85: 0.272 to 0.409, +50.7 percent.
- Karawang to Priok, rcp85: 0.362 to 0.558, +53.9 percent.

## Historical exposure

Specification: A_aggregate_timeseries, cumulative response over 0 and 1 month lag.

- Estimate: -0.088 log points (SE 0.156), p = 0.575.
- Significant at 5 percent: **False**.
- Months in sample: 131, of which 19 carry non-zero exposure.
- Minimum detectable effect at 80 percent power: 55 percent.

No detectable association between Indonesian extreme-wet anomalies and monthly automotive export value over 2015-2025, once year and month-of-year effects are absorbed. The design can only detect effects larger than the stated minimum detectable effect, so this is a bounded null, not evidence of no effect.

## Stress test

| Shock | Duration (days) | Central loss (USD M) | p05 | p95 |
|---|---|---|---|---|
| port priok close 30d | 30 | 1,905 | 1,215 | 2,590 |
| compound priok plus phl | 14 | 1,223 | 853 | 1,595 |
| port priok close 14d | 14 | 889 | 576 | 1,213 |
| port priok close 7d | 7 | 444 | 284 | 604 |
| plant flood kiic | 14 | 307 | 216 | 410 |
| compound buyer phl vnm | 30 | 243 | 185 | 317 |
| port patimban close 14d | 14 | 198 | 127 | 269 |
| plant flood mm2100 | 14 | 176 | 124 | 236 |
| corridor priok disrupt 7d | 7 | 137 | 107 | 185 |
| corridor patimban disrupt 7d | 7 | 27 | 21 | 36 |

## Adaptation, Monte Carlo at a 5 percent discount rate

| Node | Median BCR | p05 | p95 | P(BCR>1) |
|---|---|---|---|---|
| port_tanjung_priok | 3.67 | 1.51 | 9.22 | 0.995 |
| corridor_priok | 3.14 | 1.15 | 9.70 | 0.971 |
| plant_kiic | 2.60 | 0.98 | 10.01 | 0.946 |
| plant_mm2100 | 2.57 | 0.97 | 9.91 | 0.942 |
| corridor_patimban | 0.62 | 0.22 | 1.88 | 0.238 |
| port_patimban | 0.43 | 0.17 | 1.30 | 0.106 |

Options passing the threshold in a majority of draws: port_tanjung_priok, plant_kiic, plant_mm2100, corridor_priok.

Options failing: port_patimban, corridor_patimban.

## Standing caveats

- The TXx and R95p normalization thresholds are uncalibrated
  placeholders. Shifting the TXx window by two degrees moves the
  corridor MN-CRI by more than 80 percent of its central value and
  changes which node contributes most on the Patimban corridor. See
  `data/processed/threshold_sensitivity.csv`.
- R95p is excluded from the index pending regeneration of its rasters.
- Baseline is not comparable with the horizons.
- The return period is the dominant source of BCR uncertainty at Tanjung
  Priok, and it is an author-set assumption.
- Five of six nodes have a single modelled severity point, so their
  expected annual loss is a single-point estimate rather than an
  integrated curve.
