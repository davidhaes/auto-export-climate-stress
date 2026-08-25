# Climate stress test of the Indonesian automotive export corridor

Multi-node, multi-hazard, multi-scenario climate stress test of the automotive
export corridor in northwest Java: two industrial estates in Karawang and
Bekasi, two road corridors, the ports of Tanjung Priok and Patimban, and the six
largest buyer countries. Hazard scoring, network stress testing, adaptation
cost-benefit analysis and an empirical panel check, end to end, from public
data.

The pipeline regenerates every number, table and figure reported in the
accompanying manuscript. No result is transcribed by hand, and every parameter
that is not read from a data source is declared in
[`check/PARAMETER_REGISTER.md`](check/PARAMETER_REGISTER.md).

## Questions the analysis answers

- How much export value is at risk under RCP 4.5 and RCP 8.5 at 2030, 2040 and 2050?
- Which node carries the most corridor risk, and does that ranking survive a change in the hazard normalization window?
- What does a 30-day closure of Tanjung Priok cost, and how wide is the uncertainty band?
- Which adaptation measures clear a benefit-cost ratio of 1, at 3, 5 and 8 percent discount rates?
- Does historical hazard exposure explain monthly export volatility from 2015 to 2025, and if not, how large an effect would be needed before this design could detect one?

## Repository layout

```
src/auto_export_climate/   package: hazards, network, scenarios, econ, viz, io_utils
scripts/                   one script per pipeline stage, plus the audits
tests/                     unit tests for the scoring and inference code
data/                      raw, processed and AOI layers (not tracked; see MANIFEST.md)
manuscript/figures/        the nine figures the analysis produces
manuscript/tables/         the tables the analysis produces
check/                     audit reports: parameters, citations, figures, provenance
docs/                      methodology, data dictionary, references
reports/                   generated plain-language summaries of the results
```

What is deliberately not tracked, and why:

- `submission/` and `manuscript/source/` hold the manuscript prepared for the
  journal. This repository publishes the method and the code, not the paper. The
  build script regenerates those files from the tracked code.
- `outputs/` holds exploratory charts, maps, the HTML explorer and the findings
  bundle, all reproduced by one pipeline run.
- `data/` is too large for version control and its redistribution terms vary by
  provider. `data/raw/MANIFEST.md` records version, retrieval date and checksum
  per file so the tree can be rebuilt.
- `notes/` and `trash/` are working folders local to the author's copy.

Each untracked folder carries a README explaining itself in a working copy.

## Reproducing the analysis

Windows 11, Python 3.11.

```bash
python -m venv .venv
.venv/Scripts/activate
pip install -r requirements.txt
pip install -e .
cp credentials.env.example credentials.env
```

Fill in `credentials.env` before running anything that fetches data. It needs a
Google Earth Engine service-account key for the CMIP6 stages and a Copernicus
CDS key for ERA5-Land. `credentials.env` is in `.gitignore` and must stay there.

Run everything:

```bash
python scripts/run_pipeline.py
```

Run part of it:

```bash
python scripts/run_pipeline.py --from hazards
```

```bash
python scripts/run_pipeline.py --only figure1,figure_audit,manuscript
```

`scripts/preflight_check.py` runs first and reports which credentials are
present, so a missing key fails early rather than halfway through a fetch.

## Where the numbers come from

Every parameter that is not read from a data source is listed in
[`check/PARAMETER_REGISTER.md`](check/PARAMETER_REGISTER.md), with its value,
its source, and whether it is measured, taken from the literature, or assumed by
the author. Twenty-six of fifty-seven parameters are author assumptions; the
register says so for each one rather than leaving the reader to work it out.

The other audit reports:

| Report | What it checks |
|---|---|
| [`check/FIGURE_AUDIT.md`](check/FIGURE_AUDIT.md) | Figures newer than the data they plot, resolution against the journal minimum, colours against the shared palette, and the headline value of each figure re-derived from source |
| [`check/citation_audit.md`](check/citation_audit.md) | Every in-text citation against the reference list |
| [`check/DATA_DEPOSIT_MANIFEST.md`](check/DATA_DEPOSIT_MANIFEST.md) | What goes in the data deposit, with licences and provenance |
| [`check/FINAL_AUDIT.md`](check/FINAL_AUDIT.md) | Standing gaps and known limitations |

## Data sources

| Source | Used for | Licence |
|---|---|---|
| WRI Aqueduct Floods v2 | Riverine and coastal flood depth at RP100 | CC BY 4.0 |
| NASA NEX-GDDP-CMIP6 | TXx and R95p, historical and projected | Public domain |
| ERA5-Land (Copernicus) | Historical monthly climate | Copernicus licence |
| UN Comtrade | Monthly export value by buyer | UN Comtrade terms |
| EM-DAT (CRED) | Observed disaster events, 2015 to 2025 | Academic, non-commercial |
| ND-GAIN | Country vulnerability and readiness | CC BY 4.0 |
| geoBoundaries v6 | Administrative boundaries | CC BY 4.0 |
| OpenStreetMap via Nominatim | Facility coordinates | ODbL |

Raw data is not redistributed here. `data/raw/MANIFEST.md` records the version,
retrieval date and checksum of each file so the tree can be rebuilt.

## Two things a reader should know before using the results

The riverine flood baseline and the projected layers use different climate
forcing, and the coastal layers differ in subsidence convention, so a
baseline-to-future difference in this dataset is not a climate signal. The code
enforces this: `scenarios/baseline.py` raises rather than let a baseline delta
be computed. Section 3.2.2 of the paper explains the asymmetry.

The panel regression does not find a significant effect of hazard exposure on
export volatility. That is a null result with eleven years of monthly data and
six clusters, not evidence of no effect; the minimum detectable effect is
reported alongside it.

## Citation

See [`CITATION.cff`](CITATION.cff).

## Licence

MIT for the code. Data licences are those of the original providers, listed
above.
