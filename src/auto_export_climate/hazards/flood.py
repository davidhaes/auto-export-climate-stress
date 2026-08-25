from __future__ import annotations

from pathlib import Path

import geopandas as gpd

from .normalize import normalize
from .zonal import extract_values


def zonal_stats_depth(raster_path: Path, node_geom: gpd.GeoDataFrame) -> dict:
    """Mean and max flood depth (m) within node geometry.

    Sampling follows `hazards.zonal.extract_values`: every cell intersecting
    the footprint is included, and cells outside the footprint are excluded by
    the geometry mask rather than by a nodata sentinel.
    """
    vals = extract_values(raster_path, node_geom, non_negative=True)
    if vals.size == 0:
        return {"mean_depth_m": 0.0, "max_depth_m": 0.0, "valid_pixels": 0}
    return {
        "mean_depth_m": float(vals.mean()),
        "max_depth_m": float(vals.max()),
        "valid_pixels": int(vals.size),
    }


def flood_score(raster_path: Path, node_geom: gpd.GeoDataFrame, kind: str = "riverine") -> float:
    stats = zonal_stats_depth(raster_path, node_geom)
    key = "flood_depth_m" if kind == "riverine" else "coastal_depth_m"
    # use max for risk score (worst-case within node), bounded by threshold
    return float(normalize(stats["max_depth_m"], key))
