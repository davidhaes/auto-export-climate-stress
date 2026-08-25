"""Shared zonal-statistics helper for raster hazard layers.

Rationale
---------
Node footprints in this study span three orders of magnitude in size, from
port envelopes of roughly 20 km2 to the plant-estate footprints of 8 to 14 km2,
while the raster layers span 1 km (Aqueduct) to 25 km (NEX-GDDP-CMIP6) cell
size. Sampling a polygon that is smaller than one raster cell with the default
`rasterio.mask.mask(all_touched=False)` rule returns *no* cells, because that
rule keeps only cells whose centre falls inside the polygon. Downstream code
that interprets an empty selection as "no hazard" then records a score of zero
that is indistinguishable from a genuine zero.

Two rules are therefore enforced here for every hazard layer:

1. `all_touched=True`, so any cell intersecting the footprint is included. For
   sub-cell footprints this yields the value of the cell(s) the node sits in,
   which is the correct interpretation of a coarse-resolution field at a point.
2. `filled=False`, so cells outside the polygon are returned masked rather than
   replaced by a fill value. Relying on the fill value is unsafe when the source
   raster declares no nodata: `mask()` then fills with 0, and a downstream test
   of the form `values != -9999` accepts those zeros as observations, biasing
   any mean toward zero.

Both failure modes were present in the first release of this pipeline and are
corrected here.
"""
from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.mask import mask


def extract_values(
    raster_path: Path,
    node_geom: gpd.GeoDataFrame,
    non_negative: bool = False,
) -> np.ndarray:
    """Return the raster values intersecting `node_geom` as a 1-D array.

    Parameters
    ----------
    raster_path
        Single-band raster to sample.
    node_geom
        Node footprint. Reprojected to the raster CRS before masking.
    non_negative
        Drop negative values as well as nodata. Appropriate for depth and
        accumulation fields, where a negative value can only be a sentinel.

    Returns
    -------
    np.ndarray
        Valid values inside the footprint. Empty if the footprint does not
        intersect the raster at all.
    """
    with rasterio.open(raster_path) as src:
        geoms = node_geom.to_crs(src.crs).geometry
        try:
            arr, _ = mask(
                src,
                geoms,
                crop=True,
                filled=False,
                all_touched=True,
            )
        except ValueError:
            # footprint lies entirely outside the raster extent
            return np.array([], dtype="float64")

        band = arr[0]
        values = np.ma.getdata(band).astype("float64")
        outside = np.ma.getmaskarray(band)

        valid = ~outside & np.isfinite(values)
        if src.nodata is not None:
            valid &= values != src.nodata
        if non_negative:
            valid &= values >= 0

        return values[valid]
