# Validation Against EM-DAT International Disaster Database

This report compares model hazard scores at corridor nodes against observed disaster events from EM-DAT (CRED, UCLouvain) for Indonesia 2015-2025, filtered to events affecting the AOI region (Jawa Barat, DKI Jakarta or Banten at province level, or a kabupaten or city on the corridor route). Events naming Java only at island level are excluded: that text cannot be verified to include the study area. An earlier filter matched a bare "Java" substring and returned 78 events, of which 33 were from Central Java, East Java, Bali, Sulawesi, Kalimantan, Papua or Sumatra.

## AOI-relevant event summary

- Total events in AOI region 2015-2025: **47**
- Flood events specifically: **43**
- Years covered: [2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025]
- Year span: 11 years
- Empirical return period (any disaster, AOI region): **0.23 years**
- Empirical return period (flood only): **0.26 years**
- Total deaths from AOI events: 354
- Total affected: 2,310,689
- Total damage (USD thousands): 1,593,000

## Events per year by disaster type

| Year | Disaster Type | Event Count |
|---|---|---|
| 2015 | Flood | 3 |
| 2015 | Mass movement (wet) | 1 |
| 2016 | Flood | 6 |
| 2017 | Flood | 2 |
| 2017 | Mass movement (wet) | 1 |
| 2018 | Flood | 2 |
| 2019 | Flood | 3 |
| 2020 | Flood | 10 |
| 2021 | Flood | 8 |
| 2022 | Flood | 4 |
| 2023 | Mass movement (wet) | 1 |
| 2024 | Flood | 2 |
| 2024 | Mass movement (wet) | 1 |
| 2025 | Flood | 3 |

## Modeled hazard score per node

| Node | Region | Modeled hazard (worst-of across future scenarios) |
|---|---|---|
| plant_kiic | Jawa Barat | 0.890 |
| plant_mm2100 | Jawa Barat | 0.890 |
| corridor_patimban | Jawa Barat | 0.886 |
| corridor_priok | Jawa Barat / DKI Jakarta | 0.869 |
| port_tanjung_priok | DKI Jakarta | 0.675 |
| port_patimban | Jawa Barat | 0.236 |

## Coastal and inland event counts (descriptive)

- Coastal-type events in AOI (storm + coastal/flash flood): **4**
- Riverine-type events in AOI: **39**
- Port nodes mean modeled hazard: **0.455**
- Plant nodes mean modeled hazard: **0.890**

**No inference is drawn from these four numbers.** Descriptive counts only. EM-DAT does not geocode subtype to node, so these totals cannot be attributed to port versus inland footprints, and no relationship between them and the modeled scores is tested or implied. An earlier version of this report concluded from the same figures that a positive relationship between coastal event count and port-node hazard supported the model's risk attribution. That conclusion was not supportable: there is one observation on each side of each comparison, so no relationship can be estimated, and the counts in fact showed more riverine events alongside the higher plant score.

## Rank correlation between modeled hazard and observed events

Events are attributed to a node when the EM-DAT Location field names a place associated with that node. Because EM-DAT geocodes to province rather than to facility, several nodes necessarily share keywords.

| Node | Modeled hazard | Events naming node area | Total affected |
|---|---|---|---|
| corridor_patimban | 0.886 | 1 | 130 |
| corridor_priok | 0.869 | 14 | 1,115,945 |
| plant_kiic | 0.890 | 2 | 131,669 |
| plant_mm2100 | 0.890 | 3 | 613,510 |
| port_patimban | 0.236 | 0 | 0 |
| port_tanjung_priok | 0.675 | 2 | 190,738 |

- Spearman versus event_count: rho = 0.426, p = 0.399 (not significant at 5%)
- Spearman versus affected: rho = 0.319, p = 0.538 (not significant at 5%)

n = 6 nodes. Spearman's rho on six paired ranks cannot reach p < 0.05 unless the ordering is near-perfect, and several nodes share location keywords because EM-DAT geocodes to province rather than to facility. Treat as exploratory; a non-significant result here is a statement about EM-DAT granularity, not about the model.

## Severity-stratified empirical return periods

Events are stratified into severity tiers using thresholds derived from disaster impact literature. The major and catastrophic tiers approximate the severity range modeled in the supply chain stress test scenarios.

| Severity tier | Threshold | Events | Empirical RP (yr) |
|---|---|---|---|
| Minor | < 10 deaths, < 10k affected, < USD 1M | 11 | 1.00 |
| Moderate | 10+ deaths OR 10k+ affected OR USD 1M+ | 26 | 0.42 |
| Major | 50+ deaths OR 100k+ affected OR USD 50M+ | 9 | 1.22 |
| Catastrophic | 100+ deaths OR 500k+ affected OR USD 500M+ | 1 | 11.00 |

Comparison with cost-benefit return period assumptions:
- Port closure 30 days assumed RP: 50 years (cost-benefit) versus catastrophic AOI event empirical RP: 11.00 years (EM-DAT)
- Plant flood assumed RP: 15 years (cost-benefit) versus major AOI event empirical RP: 1.22 years (EM-DAT)

The cost-benefit return periods are conservative compared to the EM-DAT empirical frequencies for the broader AOI region. This is because the cost-benefit assumptions target shocks specifically disrupting the corridor (port closure, plant production halt), which is a stricter criterion than any major flood occurring somewhere in the AOI region. The discrepancy is documented as a limitation requiring per-node disruption history (not available at this study's scope) for finer calibration.

## Events specifically mentioning AOI locations

| AOI Area | Events | Empirical RP (yr) | Deaths | Affected |
|---|---|---|---|---|
| Karawang | 2 | 5.50 | 15 | 131,669 |
| Bekasi | 3 | 3.67 | 78 | 613,510 |
| Purwakarta | 1 | 11.00 | 5 | 130 |
| Subang | 0 | no event recorded | 0 | 0 |
| Jakarta_Utara | 2 | 5.50 | 16 | 190,738 |

Areas listed are the four kabupaten of the study area plus the Tanjung Priok port district. Bogor and Bandung appeared in earlier versions of this table and have been removed: both are in Jawa Barat but neither lies on the Karawang-Priok or Karawang-Patimban route, and between them they contributed 19 of the 26 events previously reported here. Areas with no named event are shown rather than omitted.

## Catastrophic events in AOI 2015-2025

Events with 100+ deaths, 500,000+ affected, or USD 500M+ damage.
These represent the upper bound of disaster impact in the study region during the observation period.

| Date | Type | Location | Deaths | Affected | Damage (USD'000) |
|---|---|---|---|---|---|
| 2019-12-31 | Flood | Labuhanbatu Utara districts (North Sumatra); Saling,Talang Datuk, Talang Tinggi and Lunjuk sub-districts (Bengkulu province); Jakarta, Bekasi, Bogor, Depok in West Java district; Banten Province | 66 | 501,110 | 1,200,000 |

## Validation limitations

EM-DAT records events at country level with province-level Admin Units when available, not at the kabupaten (district) level. The validation is therefore a regional consistency check rather than a node-by-node correspondence test. Per-node validation would require disaster databases with finer spatial granularity, which we identify as a limitation in the manuscript.

## Source attribution

All historical events are sourced from EM-DAT, the International Disaster Database maintained by the Centre for Research on the Epidemiology of Disasters (CRED) at UCLouvain, Brussels, Belgium. Per-event source verification at the EM-DAT entry level can be performed using the DisNo. identifier provided in the parsed CSV at data/raw/emdat/emdat_aoi_events.csv.
