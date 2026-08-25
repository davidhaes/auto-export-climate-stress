from __future__ import annotations

from pathlib import Path

import geopandas as gpd

from .normalize import normalize
from .zonal import extract_values


def r95p_score(raster_path: Path, node_geom: gpd.GeoDataFrame) -> float:
    """Normalized R95p score for a node footprint.

    The R95p rasters exported from Earth Engine carry no declared nodata value.
    Sampling them with a fill-based mask returns zeros for every cell outside
    the footprint, and those zeros are then indistinguishable from observed
    values, driving the footprint mean to zero. `extract_values` masks by
    geometry instead of by sentinel, which removes that failure mode.
    """
    vals = extract_values(raster_path, node_geom, non_negative=True)
    if vals.size == 0:
        return 0.0
    return float(normalize(float(vals.mean()), "r95p_mm"))
