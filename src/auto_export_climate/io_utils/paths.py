from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


def _find_project_root(start: Path) -> Path:
    for candidate in [start, *start.parents]:
        if (candidate / "pyproject.toml").exists():
            return candidate
    # fallback: two levels up from this file (src/auto_export_climate/io_utils/)
    return start.parents[3]


@dataclass(frozen=True)
class ProjectPaths:
    root: Path
    data_raw: Path
    data_processed: Path
    data_aoi: Path
    outputs: Path
    figures: Path
    maps: Path
    interactive: Path
    insights: Path
    tables: Path
    reports: Path
    logs: Path
    docs: Path
    credentials_env: Path
    run_log: Path

    def ensure(self) -> None:
        for p in [
            self.data_raw, self.data_processed, self.data_aoi,
            self.outputs, self.figures, self.maps, self.interactive,
            self.insights, self.tables, self.reports, self.logs, self.docs,
        ]:
            p.mkdir(parents=True, exist_ok=True)


def get_paths() -> ProjectPaths:
    here = Path(__file__).resolve()
    root = _find_project_root(here)
    return ProjectPaths(
        root=root,
        data_raw=root / "data" / "raw",
        data_processed=root / "data" / "processed",
        data_aoi=root / "data" / "aoi",
        outputs=root / "outputs",
        figures=root / "outputs" / "figures",
        maps=root / "outputs" / "maps",
        interactive=root / "outputs" / "interactive",
        insights=root / "outputs" / "insights",
        tables=root / "outputs" / "tables",
        reports=root / "reports",
        logs=root / "logs",
        docs=root / "docs",
        credentials_env=root / "credentials.env",
        run_log=root / "outputs" / "run_log.md",
    )
