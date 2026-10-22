"""Find bundled files, whether running from source or from the frozen exe.

PyInstaller unpacks data files to a temporary directory and points sys._MEIPASS
at it; Nuitka places them beside the exe. reporting_suite.shell.paths knows both. Resolving relative to __file__ works from source and fails only in the
built exe — the one place nobody is watching.
"""
from __future__ import annotations

from pathlib import Path

LOGO = "Contoso-logo.png"
ICON = "matrix_icon.ico"


def assets_dir() -> Path:
    from reporting_suite.shell.paths import bundled_assets, is_frozen
    if is_frozen():
        return bundled_assets()
    return Path(__file__).resolve().parents[1] / "_assets"


def _maybe(name: str) -> Path | None:
    candidate = assets_dir() / name
    return candidate if candidate.exists() else None


def logo_path() -> Path | None:
    return _maybe(LOGO)


def icon_path() -> Path | None:
    return _maybe(ICON)
