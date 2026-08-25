from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

REQUIRED_KEYS = (
    "dataset_name", "source", "source_url", "license",
    "access_date", "spatial_resolution", "temporal_coverage",
    "preprocessing_steps", "unit", "citation_apa",
    "citation_bibtex", "file_size_mb", "crs",
)


def write_sidecar(file_path: Path, meta: dict[str, Any]) -> Path:
    missing = [k for k in REQUIRED_KEYS if k not in meta or meta[k] in (None, "")]
    if missing:
        raise ValueError(f"metadata missing keys for {file_path.name}: {missing}")
    meta = dict(meta)
    meta["file_size_mb"] = round(file_path.stat().st_size / 1024**2, 3)
    if "access_date" not in meta or not meta["access_date"]:
        meta["access_date"] = date.today().isoformat()
    out = file_path.with_suffix(file_path.suffix + ".metadata.json")
    out.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def append_manifest(manifest_path: Path, entry: dict[str, Any]) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    if not manifest_path.exists():
        manifest_path.write_text("# Manifest\n\n", encoding="utf-8")
    line = (
        f"- `{entry.get('file')}` | {entry.get('dataset_name')} | "
        f"{entry.get('source')} | coverage: {entry.get('temporal_coverage')} | "
        f"resolution: {entry.get('spatial_resolution')}\n"
    )
    with manifest_path.open("a", encoding="utf-8") as fh:
        fh.write(line)
