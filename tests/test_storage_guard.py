from pathlib import Path

from auto_export_climate.io_utils.storage_guard import folder_size_bytes, humanize


def test_humanize_handles_units():
    assert humanize(0).endswith("B")
    assert humanize(1500).endswith("KB")
    assert humanize(2 * 1024**3).endswith("GB")


def test_folder_size_empty(tmp_path: Path):
    assert folder_size_bytes(tmp_path) == 0


def test_folder_size_counts(tmp_path: Path):
    f = tmp_path / "a.bin"
    f.write_bytes(b"x" * 1234)
    assert folder_size_bytes(tmp_path) >= 1234
