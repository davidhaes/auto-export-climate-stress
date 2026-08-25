from __future__ import annotations

from pathlib import Path
from typing import Iterable

from ..config import STORAGE_STOP_BYTES, STORAGE_WARN_BYTES
from ..logging_setup import get_logger
from .paths import get_paths

log = get_logger(__name__)


class StorageCapExceeded(RuntimeError):
    pass


def folder_size_bytes(folder: Path) -> int:
    if not folder.exists():
        return 0
    total = 0
    for f in folder.rglob("*"):
        if f.is_file():
            try:
                total += f.stat().st_size
            except OSError:
                continue
    return total


def total_data_bytes(folders: Iterable[Path] | None = None) -> int:
    if folders is None:
        p = get_paths()
        folders = [p.data_raw, p.data_processed, p.data_aoi]
    return sum(folder_size_bytes(f) for f in folders)


def humanize(n: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    x = float(n)
    for u in units:
        if x < 1024 or u == units[-1]:
            return f"{x:.2f} {u}"
        x /= 1024
    return f"{n} B"


def assert_under_cap(stage: str = "unspecified") -> int:
    total = total_data_bytes()
    log.info(f"storage check at stage `{stage}`: {humanize(total)}")
    if total >= STORAGE_STOP_BYTES:
        msg = (
            f"storage cap exceeded at `{stage}`: {humanize(total)} "
            f">= {humanize(STORAGE_STOP_BYTES)}. "
            "Suggestion: narrow AOI buffer, reduce temporal range, "
            "or coarsen raster resolution before re-running."
        )
        log.error(msg)
        raise StorageCapExceeded(msg)
    if total >= STORAGE_WARN_BYTES:
        log.warning(
            f"storage warning at `{stage}`: {humanize(total)} "
            f">= {humanize(STORAGE_WARN_BYTES)}. Approaching cap, monitor closely."
        )
    return total
