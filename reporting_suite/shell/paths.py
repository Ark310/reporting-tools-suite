"""Where the shipped data files live: one answer for source, PyInstaller and Nuitka.

* From source: the repository root (reporting_suite/, apps/, docs/ sit under it).
* PyInstaller one-dir: ``sys._MEIPASS`` (the ``_internal`` folder).
* Nuitka standalone: the folder holding the exe. Nuitka has no ``_MEIPASS``;
  data files are placed beside the exe, and a compiled module sees
  ``__compiled__`` in its globals (``sys.frozen`` is not guaranteed).

Import-light (stdlib only): the four apps use it for their asset lookups.
"""
from __future__ import annotations

import sys
from pathlib import Path


def _nuitka_standalone() -> bool:
    """True when this module was compiled by Nuitka in standalone mode."""
    compiled = globals().get("__compiled__")
    return compiled is not None and bool(getattr(compiled, "standalone", False))


def is_frozen() -> bool:
    """True in any built exe (PyInstaller or Nuitka standalone)."""
    return (hasattr(sys, "_MEIPASS") or bool(getattr(sys, "frozen", False))
            or _nuitka_standalone())


def bundle_root() -> Path:
    """The folder holding shipped data (see the module docstring)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def bundled_assets() -> Path:
    """The merged app ``assets/`` folder the four apps read when frozen."""
    return bundle_root() / "assets"
