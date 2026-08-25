from pathlib import Path

from auto_export_climate.io_utils.paths import get_paths


def test_paths_root_has_pyproject():
    p = get_paths()
    assert (p.root / "pyproject.toml").exists()


def test_paths_ensure_creates_dirs(tmp_path: Path):
    p = get_paths()
    p.ensure()
    for sub in [p.data_raw, p.data_processed, p.data_aoi, p.outputs, p.logs]:
        assert sub.exists()
