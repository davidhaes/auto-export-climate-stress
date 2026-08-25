import numpy as np

from auto_export_climate.hazards.normalize import THRESHOLDS, normalize


def test_below_low_threshold_is_zero():
    assert float(normalize(0.0, "flood_depth_m")) == 0.0


def test_above_high_threshold_is_one():
    assert float(normalize(10.0, "flood_depth_m")) == 1.0


def test_midpoint_is_half():
    low, high = THRESHOLDS["flood_depth_m"]
    mid = (low + high) / 2
    assert abs(float(normalize(mid, "flood_depth_m")) - 0.5) < 1e-9


def test_array_input():
    arr = np.array([0.0, 0.5, 1.5, 3.0, 5.0])
    out = normalize(arr, "flood_depth_m")
    assert out.shape == arr.shape
    assert (out >= 0).all() and (out <= 1).all()
