from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from .io_utils.paths import get_paths

_RUN_HEADER_WRITTEN: dict[str, bool] = {}


class MarkdownHandler(logging.FileHandler):
    """Append-only markdown handler. Adds a run header on first emit per process."""

    def __init__(self, filename: Path):
        super().__init__(filename, mode="a", encoding="utf-8")
        self._key = str(filename)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            if not _RUN_HEADER_WRITTEN.get(self._key):
                stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                header = f"\n## Run {stamp}\n\n"
                self.stream.write(header) if self.stream else self._open().write(header)
                _RUN_HEADER_WRITTEN[self._key] = True
            level = record.levelname.lower()
            msg = record.getMessage()
            line = f"- **{level}** `{record.name}` {msg}\n"
            stream = self.stream or self._open()
            stream.write(line)
            self.flush()
        except Exception:
            self.handleError(record)


def get_logger(name: str = "auto_export_climate") -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)

    paths = get_paths()
    paths.outputs.mkdir(parents=True, exist_ok=True)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(levelname)s | %(name)s | %(message)s"))
    logger.addHandler(console)

    md = MarkdownHandler(paths.run_log)
    md.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(md)

    logger.propagate = False
    return logger
