"""The one safe opener: an existing folder, or an .xlsx/.html/.pdf/.csv file; nothing else."""
from __future__ import annotations

import logging
from pathlib import Path

_log = logging.getLogger("reporting_suite")
OPENABLE_SUFFIXES = {".xlsx", ".html", ".pdf", ".csv"}


def classify(path: str) -> str:
    """"ok", "missing" (nothing there) or "type" (exists, but not a folder or an
    openable file type). One stat; call it on click only."""
    if not path:
        return "missing"
    p = Path(path)
    try:
        if p.is_dir():
            return "ok"
        if not p.is_file():
            return "missing"
        return "ok" if p.suffix.lower() in OPENABLE_SUFFIXES else "type"
    except OSError:
        return "missing"


def open_output(path: str) -> bool:
    """Open an existing folder, or an .xlsx/.html/.pdf/.csv file; refuse all else.
    The path comes from last_run() (already checked off-thread); this is one stat."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    from reporting_suite.shell import tamper
    if not tamper.check_or_quit(site="menu"):
        return False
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
