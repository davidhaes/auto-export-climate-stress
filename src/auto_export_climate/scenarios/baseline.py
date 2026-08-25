"""Why the baseline period is not comparable with the projection horizons.

Every hazard layer in this study has a baseline entry, and it is tempting to
read the difference between baseline and a future horizon as a projected change.
For this dataset that reading is not valid. Three separate asymmetries sit
between the baseline and the futures, and each of them moves scores on its own,
independently of any climate signal.

1. Riverine flood: different forcing on each side.
   Baseline is `inunriver_historical_000000000WATCH_1980_rp00100.tif`, driven by
   the WATCH 1979-2010 reanalysis. Futures are driven by NorESM1-M from the
   CMIP5/ISIMIP fast-track ensemble. WRI Aqueduct v2 does not publish a
   per-GCM historical riverine layer, so no GCM-consistent baseline exists in
   the product. The difference between the two sides therefore contains a
   reanalysis-versus-model term of unknown sign and magnitude.

   The size of that term is visible in the data. Over this AOI the riverine
   rasters take six distinct values across 25,300 cells, and the cell count per
   value is identical between baseline and future: the inundation footprint does
   not move at all, only the depth assigned to each zone changes. Three of the
   five wet zones increase from baseline to RCP 8.5 2050 and the two deepest
   decrease. A node's apparent direction of change is decided by which zone its
   footprint happens to touch, not by a coherent regional signal.

2. Coastal flood: different subsidence convention on each side.
   Baseline is `inuncoast_historical_nosub_hist_rp0100_0.tif`, the no-subsidence
   product. Futures are `inuncoast_{rcp}_wtsub_{year}_rp0100_0.tif`, the
   with-subsidence product. Land subsidence is therefore switched off on one
   side of the comparison and on for the other. In North Jakarta, where Tanjung
   Priok sits, subsidence dominates relative sea-level change, so the
   baseline-to-future increase at that node is largely a subsidence term rather
   than a sea-level-rise term.

   The matching `wtsub` historical layer would resolve this, but the WRI public
   S3 archive that served these files has since been retired: as of 2026-08-24
   the entire `AqueductFloodTool/download/` prefix returns an empty listing, so
   no additional layer can be obtained from that source.

3. Heat and extreme precipitation: RESOLVED.
   These were previously unscored at baseline, so a worst-of aggregation
   compared two scored hazards at baseline against four in the future. The
   CMIP6 historical experiment, 1995-2014, has since been run through the same
   code path, and both indices are now scored at baseline. All four hazards
   enter the comparison on both sides.

Consequence enforced by this module
-----------------------------------
Two of the three asymmetries are resolved; the two flood ones are not, and they
cannot be resolved from the retired Aqueduct archive. Flood is the dominant
hazard at several nodes at baseline, so `BASELINE_COMPARABLE` remains False and
downstream code must not compute or report a baseline-to-future delta while it
stays False. Comparisons among future
scenarios and horizons are unaffected: those share a common GCM, a common
subsidence convention, and a common set of scored hazards, so RCP 8.5 versus
RCP 4.5, and 2050 versus 2030, are internally valid.

Baseline rows are still computed and written, because they document the
historical layers that were used and because removing them silently would be
worse than labelling them. They carry `comparable_to_future = False`.
"""
from __future__ import annotations

BASELINE_COMPARABLE: bool = False

BASELINE_ASYMMETRIES: dict[str, str] = {
    "riverine_flood": (
        "baseline forced by WATCH 1979-2010 reanalysis, futures by NorESM1-M "
        "(CMIP5/ISIMIP); Aqueduct v2 publishes no per-GCM historical riverine layer"
    ),
    "coastal_flood": (
        "baseline uses the nosub (no subsidence) product, futures use wtsub "
        "(with subsidence); the matching wtsub historical layer is no longer "
        "retrievable from the retired WRI public S3 archive"
    ),
    "heat_txx": (
        "RESOLVED. Scored at baseline from the CMIP6 historical experiment, "
        "1995-2014, through the same code path as the future horizons"
    ),
    "r95p_precip": (
        "RESOLVED. Scored at baseline from the CMIP6 historical experiment, "
        "1995-2014, through the same code path as the future horizons"
    ),
}

BASELINE_NOTE: str = (
    "Baseline hazard scores are reported for documentation of the historical "
    "layers used. They are NOT comparable with the projection horizons: the "
    "riverine layers differ in forcing between the two sides, and the coastal "
    "layers differ in subsidence convention. Heat and extreme precipitation are "
    "now scored at baseline from the CMIP6 historical experiment, but the two "
    "flood asymmetries cannot be resolved from the retired Aqueduct archive. "
    "Change statements in this study are restricted to comparisons among future "
    "scenarios and horizons, which share forcing, convention, and hazard set."
)


def assert_no_baseline_delta(context: str) -> None:
    """Guard for code paths that would difference baseline against a future."""
    if not BASELINE_COMPARABLE:
        raise ValueError(
            f"{context}: baseline-to-future differencing is disabled. "
            f"{BASELINE_NOTE}"
        )
