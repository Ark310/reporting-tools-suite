"""The one safe opener: an existing folder, or an .xlsx/.html/.pdf/.csv file; nothing else."""
from __future__ import annotations

import logging
from pathlib import Path

_log = logging.getLogger("reporting_suite")
OPENABLE_SUFFIXES = {".xlsx", ".html", ".pdf", ".csv"}


def open_output(path: str) -> bool:
    """Open an existing folder, or an .xlsx/.html/.pdf/.csv file; refuse all else.
    The path comes from last_run() (already checked off-thread); this is one stat."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    if not path:
        return False
    p = Path(path)
    try:
        ok = p.is_dir() or (p.is_file() and p.suffix.lower() in OPENABLE_SUFFIXES)
    except OSError:
        ok = False
    if not ok:
        _log.info("open output refused: %s", path)
        return False
    return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))))
