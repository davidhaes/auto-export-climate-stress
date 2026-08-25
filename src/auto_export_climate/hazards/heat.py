from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np

from .normalize import normalize
from .zonal import extract_values


def txx_score(raster_path: Path, node_geom: gpd.GeoDataFrame) -> float:
    """Normalized TXx score for a node footprint.

    NEX-GDDP-CMIP6 cells are about 25 km across, so most node footprints in
    this study fall inside a single cell. `extract_values` includes every
    intersecting cell, which for a sub-cell footprint returns the value of the
    cell containing the node. The 95th percentile is retained for the larger
    footprints, where it guards against a single anomalous cell; for a
    single-cell selection it reduces to that cell's value.
    """
    vals = extract_values(raster_path, node_geom)
    if vals.size == 0:
        return 0.0
    p95 = float(np.percentile(vals, 95))
    return float(normalize(p95, "heat_txx_c"))
