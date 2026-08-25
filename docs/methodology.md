# Methodology

<!-- GENERATED FILE. Edit scripts/build_docs.py, not this file. Every number below is read from data/processed/ at build time. -->

## Study area and nodes

Six corridor nodes on two routes from the Karawang and Bekasi plant
clusters to Tanjung Priok and Patimban ports, plus six buyer-country
nodes in the network model.

Administrative boundaries come from **geoBoundaries v6** (Runfola et al.,
2020), not from GADM. Port and estate centroids are resolved at runtime
from **OpenStreetMap via the Nominatim API**, not from Pelindo or KSOP
records, with the values observed on 2026-08-24 pinned as a fallback so a
network outage cannot silently change the study geometry.

Plant nodes use per-estate footprints: area-equivalent discs around the
estate centroid sized to published gross area, KIIC 1,400 ha and MM2100
805 ha. They replace the shared four-kabupaten polygon of the first
release, under which the two plant nodes were geometrically identical.

Port footprints are 0.04 by 0.04 degree boxes, about **4.4 km square**,
around the port centroid. Earlier text described these as 2.2 km.

## Hazard layers and their limits

| Hazard | Source | Native resolution |
|---|---|---|
| Riverine and coastal flood | WRI Aqueduct Floods v2 | 30 arc-seconds |
| TXx, R95p | NASA NEX-GDDP-CMIP6 via Earth Engine | 25 km |

Zonal statistics include every cell intersecting a footprint
(`all_touched=True`) and mask by geometry rather than by a nodata
sentinel. The alternative returns false zeros for any footprint smaller
than one raster cell, which is every node in this study at the CMIP6
resolution.

**Resolution limit.** The corridor spans roughly 60 km and the CMIP6 grid
is 25 km, so TXx cannot differentiate the inland nodes: the two plants
and both corridors return scores within 0.01 of each other. The heat
pathway supports corridor-level statements only.

## Scenario labelling

Flood layers are CMIP5-RCP (Aqueduct); the climate indices are CMIP6-SSP
(NEX-GDDP). Results are therefore labelled **RCP 4.5 / SSP2-4.5** and
**RCP 8.5 / SSP5-8.5**, and a `scenario_label` column carries the dual
label in every output file.

## Baseline is not comparable with the horizons

Baseline hazard scores are reported for documentation of the historical layers used. They are NOT comparable with the projection horizons: the riverine layers differ in forcing between the two sides, and the coastal layers differ in subsidence convention. Heat and extreme precipitation are now scored at baseline from the CMIP6 historical experiment, but the two flood asymmetries cannot be resolved from the retired Aqueduct archive. Change statements in this study are restricted to comparisons among future scenarios and horizons, which share forcing, convention, and hazard set.

- `riverine_flood`: baseline forced by WATCH 1979-2010 reanalysis, futures by NorESM1-M (CMIP5/ISIMIP); Aqueduct v2 publishes no per-GCM historical riverine layer
- `coastal_flood`: baseline uses the nosub (no subsidence) product, futures use wtsub (with subsidence); the matching wtsub historical layer is no longer retrievable from the retired WRI public S3 archive
- `heat_txx`: RESOLVED. Scored at baseline from the CMIP6 historical experiment, 1995-2014, through the same code path as the future horizons
- `r95p_precip`: RESOLVED. Scored at baseline from the CMIP6 historical experiment, 1995-2014, through the same code path as the future horizons

## Normalization thresholds

Flood depth uses the JRC Industry-sector depth-damage curve, 0 m to 6 m
(Huizinga et al., 2017). That anchor is sound: the index is a depth in
metres and the curve is defined on depth in metres.

The climatological thresholds are **not** literature-anchored:

| Index | Low | High | Status |
|---|---|---|---|
| `heat_txx_c` | 35 | 40 | **uncalibrated placeholder** |
| `r95p_mm` | 250 | 600 | **uncalibrated placeholder** |

The TXx range was previously attributed to Sherwood and Huber (2010) and
Im et al. (2017). Both are **wet-bulb** studies and TXx is a dry-bulb
index, so neither supports these values; the attributions have been
removed. `hazards.normalize.compute_regional_thresholds` implements the
ETCCDI percentile calibration (local historical p50 and p99, Zhang et al.,
2011) and runs as soon as the CMIP6 historical rasters exist.

`scripts/threshold_sensitivity.py` quantifies what rests on this. See
`data/processed/threshold_sensitivity.csv`.

## Multi-Node Climate Risk Index

MN-CRI(c, s, t) = sum over nodes i in corridor c of w_i * H_i * V_i * E_i.

`E_i` is identically 1, because only in-corridor nodes are summed, so it
cancels. Without an exposure quantity this is a weighted
hazard-times-vulnerability score, **not** an IPCC risk index. Buyer nodes
do not enter the index.

Vulnerability factors, central (Monte Carlo range):

- plant: 0.65 (0.4 to 0.85)
- corridor: 0.45 (0.2 to 0.65)
- port: 0.85 (0.65 to 0.95)

Plant is anchored on Huizinga et al. (2017) JRC Industry curve. The
earlier attribution to Koks et al. (2019) was wrong: that study covers
road and railway assets and contains no manufacturing damage factor.

## Network and stress test

Directed graph in NetworkX. Plant capacity is derived from the 95th
percentile of observed monthly national export value and split between
estates in proportion to gross area, then enforced by **node splitting**
so the limit binds the facility rather than either outbound edge. The
first release used a hardcoded 1e8 USD per month on each plant edge,
which was the binding constraint on the whole solution.

Return periods per shock scenario are **author-set assumptions**, not
values from a published table:

| Shock | Assumed return period (yr) |
|---|---|
| port priok close 7d | 10 |
| port priok close 14d | 20 |
| port priok close 30d | 50 |
| port patimban close 14d | 25 |
| plant flood kiic | 15 |
| plant flood mm2100 | 15 |
| compound buyer phl vnm | 30 |
| compound priok plus phl | 50 |
| corridor priok disrupt 7d | 15 |
| corridor patimban disrupt 7d | 15 |

## Adaptation cost-benefit

Expected annual loss integrates a loss-exceedance curve rather than
summing loss over return period across scenarios, which double counted
the severe events. Only supply-side losses enter, because the measures
modelled are physical works at a node.

Benefits are reported both flat and rising with the modelled hazard
trajectory. Monte Carlo samples five parameters: capex, opex percentage
of capex, risk reduction, return period and cascading multiplier, with a
distinct seed per option and discount rate.

## Historical-exposure regression

Three specifications, because the hazard question and the
buyer-vulnerability question have different identification requirements.

- **A**, aggregate monthly time series with year and month-of-year
  effects, Newey-West HAC errors. n = 131 months. This is the
  honest sample size: the hazard series is Indonesia-wide and identical
  across partners, so the panel dimension adds nothing to identifying it.
- **B**, two-way fixed effects on exposure times buyer vulnerability.
  The interaction varies across both i and t, so the equation with both
  a_i and a_t becomes estimable, which it is not for the main effect.
- **C**, the published one-way specification, retained for comparison.

Inference is by restricted wild cluster bootstrap with Webb six-point
weights (Cameron et al., 2008; Webb, 2014; Roodman et al., 2019). With
six clusters the conventional sandwich estimator is severely biased.

The hazard result is a **bounded null**: no detectable association,
with a minimum detectable effect of about 55 percent in monthly
export value at 80 percent power. Effects smaller than that cannot be
ruled out.

## Validation

EM-DAT events are assigned to the AOI at two tiers, `corridor` (a
kabupaten or city on the route) and `province` (Jawa Barat, DKI Jakarta,
Banten). Events naming Java only at island level are recorded but not
counted. The first release matched a bare `Java` substring and admitted
events from Central Java, East Java, Sulawesi, Kalimantan, Papua and
Sumatra.

The coastal-versus-inland comparison is descriptive and supports no
inference. A Spearman rank correlation between modelled node score and
attributed events is reported with its power stated; at six nodes it is
exploratory.

## Reproducibility

Python 3.11, pinned dependencies, fixed seeds.

**The WRI Aqueduct v2 public S3 archive has been retired.** As of
2026-08-24 every object under `AqueductFloodTool/download/` returns 404
and the prefix lists zero keys. `scripts/fetch_aqueduct.py` can no longer
acquire its inputs, so the rasters in `data/raw/aqueduct/` must be
deposited with the paper rather than cited by URL.

Two stages still require Earth Engine credentials: regenerating the CMIP6
R95p rasters with the corrected wet-day climatological window, and
running the CMIP6 historical experiment to provide a baseline for heat
and precipitation and to calibrate the normalization thresholds.

## Current MN-CRI

| corridor | scenario_label | horizon | mn_cri | comparable_to_future |
|---|---|---|---|---|
| Karawang_to_Patimban | baseline (historical) | 0 | 0.251 | False |
| Karawang_to_Patimban | RCP 4.5 / SSP2-4.5 | 2030 | 0.2 | True |
| Karawang_to_Patimban | RCP 4.5 / SSP2-4.5 | 2040 | 0.284 | True |
| Karawang_to_Patimban | RCP 4.5 / SSP2-4.5 | 2050 | 0.326 | True |
| Karawang_to_Patimban | RCP 8.5 / SSP5-8.5 | 2030 | 0.272 | True |
| Karawang_to_Patimban | RCP 8.5 / SSP5-8.5 | 2040 | 0.373 | True |
| Karawang_to_Patimban | RCP 8.5 / SSP5-8.5 | 2050 | 0.409 | True |
| Karawang_to_Priok | baseline (historical) | 0 | 0.389 | False |
| Karawang_to_Priok | RCP 4.5 / SSP2-4.5 | 2030 | 0.29 | True |
| Karawang_to_Priok | RCP 4.5 / SSP2-4.5 | 2040 | 0.378 | True |
| Karawang_to_Priok | RCP 4.5 / SSP2-4.5 | 2050 | 0.425 | True |
| Karawang_to_Priok | RCP 8.5 / SSP5-8.5 | 2030 | 0.362 | True |
| Karawang_to_Priok | RCP 8.5 / SSP5-8.5 | 2040 | 0.506 | True |
| Karawang_to_Priok | RCP 8.5 / SSP5-8.5 | 2050 | 0.558 | True |

Hazard rows in the current run: 168.
