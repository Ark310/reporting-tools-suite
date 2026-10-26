"""Help: open the bundled PDF user guide (and other bundled documents)."""
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from reporting_suite.shell.paths import bundle_root  # noqa: F401  (tests patch help.bundle_root)

GUIDE_REL = "docs/user-guide/Contoso-Reporting-Suite-User-Guide.pdf"
GUIDE_MISSING = "The user guide isn't included in this build yet."
TITLE = "Contoso Reporting Tools Suite"


def bundled(rel: str) -> Path:
    return bundle_root() / rel


def local_copy_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "Contoso Reporting Suite"


def _digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _same(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_size == b.stat().st_size and _digest(a) == _digest(b)
    except OSError:
        return False


def copy_to_local(src: Path) -> Path:
    """Copy next to the user's data (the unpack dir path is ugly and temporary);
    overwrite only when the content differs."""
    dest_dir = local_copy_dir()
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if not (dest.exists() and _same(src, dest)):
        shutil.copyfile(src, dest)
    return dest


def open_bundled(rel: str, missing_message: str, parent=None, copy: bool = True) -> bool:
    from reporting_suite.shell import tamper
    if not tamper.check_or_quit(parent, site="help"):
        return False
    src = bundled(rel)
    if not src.is_file():
        QMessageBox.information(parent, TITLE, missing_message)
        return False
    try:
        target = copy_to_local(src) if copy else src
    except OSError:
        target = src                      # a read-only profile: open in place
    return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(str(target))))


def open_guide(parent=None) -> bool:
    """Open the user guide; once it opens, Home's checklist ticks "Opened the user
    guide" (home_summary "_checklist", written off the GUI thread)."""
    opened = open_bundled(GUIDE_REL, GUIDE_MISSING, parent)
    if opened:
        from reporting_suite.shell import home_summary
        home_summary.update_async("_checklist", guide_opened=True)
    return opened
