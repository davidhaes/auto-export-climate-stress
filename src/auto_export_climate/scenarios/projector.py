from __future__ import annotations

from pathlib import Path

from ..io_utils.paths import get_paths


def aqueduct_path(kind: str, scenario: str, year: int) -> Path:
    """kind in {riverine, coastal}. scenario in {baseline, rcp45, rcp85}."""
    p = get_paths()
    base = p.data_raw / "aqueduct"
    if scenario == "baseline":
        return base / f"{kind}_baseline_rp100_aoi.tif"
    return base / f"{kind}_{scenario}_{year}_rp100_aoi.tif"


def cmip6_path(index: str, scenario: str, year: int) -> Path:
    p = get_paths()
    return p.data_raw / "cmip6" / f"{index}_{scenario}_{year}.tif"


def has_anchor(kind: str, scenario: str, year: int) -> bool:
    return aqueduct_path(kind, scenario, year).exists()


def interpolate_score(score_low: float, score_high: float,
                      year_low: int, year_high: int, year_target: int) -> float:
    if year_high == year_low:
        return score_low
    w = (year_target - year_low) / (year_high - year_low)
    return float(score_low * (1 - w) + score_high * w)
