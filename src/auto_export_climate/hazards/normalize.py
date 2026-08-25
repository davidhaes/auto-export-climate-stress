"""Hazard score normalization to [0, 1].

Two normalization families are used.

1. Damage-function based (riverine and coastal flood depth).
   Piecewise linear from zero damage at 0 m to damage saturation at 6 m, per the
   JRC Industry-sector depth-damage curve (Huizinga et al., 2017). This anchor
   is sound: the index being normalised is a depth in metres and the curve is
   defined on depth in metres for industrial assets.

2. Climatological percentile based (heat TXx, extreme precipitation R95p).
   Anchored on the empirical distribution of the same index over the study area,
   from the 50th to the 99th percentile, following the percentile convention for
   climate extreme indices. `compute_regional_thresholds` does this and records
   its provenance; `calibration_status` reports whether it has run. The module
   ships with placeholder values that apply only until it does.

A correction to the heat threshold provenance
---------------------------------------------
Earlier versions of this module, and Table 2 of the manuscript, anchored the TXx
low threshold at 35 degrees Celsius citing Sherwood and Huber (2010), and the
high threshold at 40 degrees citing Im et al. (2017).

Both citations are wet-bulb studies, and TXx is a dry-bulb index. The 35 degree
figure in Sherwood and Huber is a **wet-bulb** temperature: the theoretical
limit of human thermoregulation, a value essentially unobserved anywhere on
Earth. Im et al. (2017) is likewise wet-bulb, and projects the most extreme
once-in-25-year South Asian heat waves reaching about 34.2 degrees wet-bulb by
late century, so it supports neither 35 nor 40 as a dry-bulb anchor. A 35 degree
dry-bulb daily maximum is an ordinary hot day in coastal Java.

Neither citation can support these thresholds and both were removed. The
literature anchor was replaced by the percentile calibration described above,
which uses the distribution of the index itself rather than an external value.
The placeholder numbers survive only as the module default, and as one variant
in `scripts/threshold_sensitivity.py` so the effect of calibrating stays visible.

Because the piecewise-linear map is monotone, the ranking of nodes by heat score
is unaffected by the choice of L and H. The absolute scores are not, and neither
is the weight of heat against flood in the worst-of aggregation, which is what
the sensitivity script measures.

References
  Huizinga, J., De Moel, H., Szewczyk, W. (2017). Global flood depth-damage
    functions: methodology and the database with guidelines. JRC Technical
    Reports EUR 28552 EN. DOI 10.2760/16510.
  Zhang, X., Alexander, L., Hegerl, G. C., et al. (2011). Indices for monitoring
    changes in extremes based on daily temperature and precipitation data. WIREs
    Climate Change, 2(6), 851-870. DOI 10.1002/wcc.147. (ETCCDI index
    definitions and the percentile-based convention adopted here.)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

# Damage-function thresholds from Huizinga et al. 2017 JRC Industry sector
# Table 7: 0% damage at 0m depth, 100% damage at 6m depth
DAMAGE_THRESHOLDS = {
    "flood_depth_m": (0.0, 6.0),
    "coastal_depth_m": (0.0, 6.0),
}

# Module defaults. These apply only until compute_regional_thresholds() runs,
# which every pipeline entry point does before scoring. They carry no literature
# support; see the module docstring.
CLIMATOLOGICAL_THRESHOLDS = {
    "heat_txx_c": (35.0, 40.0),
    "r95p_mm": (250.0, 600.0),
}

# Provenance of the current climatological thresholds, machine-readable so the
# status travels with the results instead of living in a comment.
_PLACEHOLDER = "uncalibrated placeholder"
CLIMATOLOGICAL_PROVENANCE = {
    "heat_txx_c": _PLACEHOLDER,
    "r95p_mm": _PLACEHOLDER,
}

THRESHOLD_CITATIONS = {
    "flood_depth_m": (
        "Huizinga, J., De Moel, H., Szewczyk, W. (2017). Global flood "
        "depth-damage functions. JRC Technical Reports EUR 28552 EN. "
        "DOI 10.2760/16510. Industry sector curve, Table 7."
    ),
    "coastal_depth_m": (
        "Same as flood_depth_m (Huizinga et al. 2017 Industry sector)."
    ),
    "heat_txx_c": (
        "Calibrated to the p50 and p99 of TXx over the study area, pooling the "
        "CMIP6 historical experiment with the projected fields. The earlier "
        "attribution to Sherwood and Huber (2010) and Im et al. (2017) was "
        "incorrect: both are wet-bulb studies and TXx is a dry-bulb index."
    ),
    "r95p_mm": (
        "Calibrated to the p50 and p99 of R95p over the study area, pooling the "
        "CMIP6 historical experiment with the projected fields."
    ),
}


def piecewise_linear(x: np.ndarray | float, low: float, high: float) -> np.ndarray:
    """Piecewise linear normalization from [low, high] to [0, 1]."""
    arr = np.asarray(x, dtype=float)
    out = np.clip((arr - low) / (high - low), 0.0, 1.0)
    return out


def normalize(values: np.ndarray | float, hazard_key: str) -> np.ndarray:
    """Normalize raw hazard values to [0, 1] using the current thresholds."""
    if hazard_key in DAMAGE_THRESHOLDS:
        low, high = DAMAGE_THRESHOLDS[hazard_key]
    elif hazard_key in CLIMATOLOGICAL_THRESHOLDS:
        low, high = CLIMATOLOGICAL_THRESHOLDS[hazard_key]
    else:
        raise KeyError(f"unknown hazard `{hazard_key}`")
    return piecewise_linear(values, low, high)


def update_climatological_threshold(hazard_key: str, low: float, high: float,
                                    provenance: str) -> None:
    """Override a climatological threshold and record where the value came from."""
    if hazard_key not in CLIMATOLOGICAL_THRESHOLDS:
        raise KeyError(f"cannot override non-climatological key `{hazard_key}`")
    CLIMATOLOGICAL_THRESHOLDS[hazard_key] = (float(low), float(high))
    CLIMATOLOGICAL_PROVENANCE[hazard_key] = provenance


def compute_regional_thresholds(historical_dir: Path,
                                index_files: dict[str, str] | None = None,
                                pool_projections: bool = True) -> dict:
    """Calibrate the climatological thresholds to the local index distribution.

    The window runs from the 50th to the 99th percentile of the same index over
    the study area, following the percentile convention for climate extreme
    indices (Zhang et al., 2011).

    Which fields enter that percentile matters. Anchoring on the historical
    period alone gives a window of about 1.8 degrees C for TXx here, and the
    projected fields exceed the historical 99th percentile at four of the six
    nodes. Those nodes then clip at a score of 1.0 and become
    indistinguishable, which removes exactly the differentiation the index
    exists to provide. A normalization window has to span the range it is
    asked to represent.

    With `pool_projections`, the percentiles are taken over the historical field
    together with every projected field, so the window covers the full range the
    index must resolve. The reference is still the empirical distribution of the
    same index over the same area, not an external value.

    This function was referenced by name in the first release's docstrings, and
    the thresholds were described there as values that "will be overridden if
    compute_regional_thresholds() is called first". It did not exist. It does
    now, and it is a no-op only when the historical rasters are absent, which it
    reports rather than passing silently.

    Parameters
    ----------
    historical_dir
        Directory expected to hold the CMIP6 `historical` experiment rasters,
        produced by running scripts/fetch_cmip6.py against scenario
        "historical". Requires Earth Engine credentials.
    index_files
        Mapping of hazard key to raster filename. Defaults to the naming used
        by fetch_cmip6.py.

    Returns
    -------
    dict
        Per hazard key: whether calibration happened, the thresholds now in
        force, and the provenance string.
    """
    import rasterio

    index_files = index_files or {
        "heat_txx_c": "TXx_annual_historical.tif",
        "r95p_mm": "R95p_annual_historical.tif",
    }
    # projected fields that share each index, matched by filename stem
    projection_globs = {
        "heat_txx_c": "TXx_annual_rcp*.tif",
        "r95p_mm": "R95p_annual_rcp*.tif",
    }

    def read_valid(path) -> np.ndarray:
        with rasterio.open(path) as src:
            arr = src.read(1).astype("float64")
            ok = np.isfinite(arr)
            if src.nodata is not None:
                ok &= arr != src.nodata
            return arr[ok]

    result = {}
    for key, fname in index_files.items():
        path = Path(historical_dir) / fname
        if not path.exists():
            result[key] = {
                "calibrated": False,
                "reason": f"{path.name} not found; run fetch_cmip6.py for the "
                          f"historical experiment (needs Earth Engine credentials)",
                "thresholds": CLIMATOLOGICAL_THRESHOLDS[key],
                "provenance": CLIMATOLOGICAL_PROVENANCE[key],
            }
            continue

        parts = [read_valid(path)]
        n_fields = 1
        if pool_projections:
            for proj in sorted(Path(historical_dir).glob(projection_globs[key])):
                parts.append(read_valid(proj))
                n_fields += 1
        vals = np.concatenate(parts) if parts else np.array([])

        if vals.size == 0:
            result[key] = {
                "calibrated": False,
                "reason": f"{path.name} contains no valid cells",
                "thresholds": CLIMATOLOGICAL_THRESHOLDS[key],
                "provenance": CLIMATOLOGICAL_PROVENANCE[key],
            }
            continue

        low = float(np.percentile(vals, 50))
        high = float(np.percentile(vals, 99))
        scope = ("historical and projected fields" if pool_projections
                 else "historical field only")
        provenance = (
            f"AOI p50/p99 of the same index over the {scope} "
            f"({n_fields} raster(s), n={vals.size} cells); percentile "
            f"convention after Zhang et al. (2011)"
        )
        update_climatological_threshold(key, low, high, provenance)
        result[key] = {
            "calibrated": True,
            "thresholds": (low, high),
            "provenance": provenance,
            "n_cells": int(vals.size),
            "n_fields": n_fields,
        }
    return result


def calibration_status() -> dict:
    """Current thresholds and their provenance, for writing into outputs."""
    return {
        key: {
            "low": CLIMATOLOGICAL_THRESHOLDS[key][0],
            "high": CLIMATOLOGICAL_THRESHOLDS[key][1],
            "provenance": CLIMATOLOGICAL_PROVENANCE[key],
            "calibrated": CLIMATOLOGICAL_PROVENANCE[key] != _PLACEHOLDER,
        }
        for key in CLIMATOLOGICAL_THRESHOLDS
    }


def get_threshold(hazard_key: str) -> tuple[float, float]:
    """Return current (low, high) threshold for a hazard."""
    if hazard_key in DAMAGE_THRESHOLDS:
        return DAMAGE_THRESHOLDS[hazard_key]
    return CLIMATOLOGICAL_THRESHOLDS[hazard_key]


def get_citation(hazard_key: str) -> str:
    return THRESHOLD_CITATIONS.get(hazard_key, "No citation registered")


# THRESHOLDS dict for backward compatibility with existing code
THRESHOLDS = {**DAMAGE_THRESHOLDS, **CLIMATOLOGICAL_THRESHOLDS}
