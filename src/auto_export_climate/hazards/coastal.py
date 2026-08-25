from __future__ import annotations

from pathlib import Path

import geopandas as gpd

from .flood import zonal_stats_depth
from .normalize import normalize


def coastal_score(raster_path: Path, node_geom: gpd.GeoDataFrame) -> float:
    stats = zonal_stats_depth(raster_path, node_geom)
    return float(normalize(stats["max_depth_m"], "coastal_depth_m"))
