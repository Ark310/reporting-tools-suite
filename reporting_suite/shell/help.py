"""Help: open the bundled PDF user guide (and other bundled documents)."""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

GUIDE_REL = "docs/user-guide/Contoso-Reporting-Suite-User-Guide.pdf"
GUIDE_MISSING = "The user guide isn't included in this build yet."
TITLE = "Contoso Reporting Tools Suite"


def bundle_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[2]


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
    return open_bundled(GUIDE_REL, GUIDE_MISSING, parent)
