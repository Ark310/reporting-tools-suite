"""The built exe folder must not carry data files from the original projects.

Skipped until a build exists (Task 17 produces dist/).

Layout-agnostic (round 2): SUITE_DIST names the folder to check. Unset, it is
dist/ (the PyInstaller build, dist/<App>/_internal). Pointed at a Nuitka
standalone folder (dist/nuitka/ContosoReportingSuite.dist), the data files sit
beside the exe and that folder is the bundle root.

Rule:
* NAMES match a file or folder at any depth (case-insensitive).
* TOP_LEVEL_DIRS (`live`, `recon`) match only a folder sitting directly under the
  bundle root, under the app folder one level down (dist/<App>/), or directly under
  `_internal` (PyInstaller's data folder): where a project-derived data folder would land. A third-party package may have
  its own nested folder with one of these names, so those are left alone.
"""
from __future__ import annotations

import fnmatch
import os
from pathlib import Path

import pytest

DIST = Path(os.environ.get("SUITE_DIST") or Path(__file__).resolve().parents[2] / "dist")


def bundle_roots(dist: Path) -> list[Path]:
    """The folders the frozen code resolves data under (help.bundle_root()):
    <App>/_internal for PyInstaller, the exe's own folder for Nuitka."""
    if any(dist.glob("*.exe")):
        return [dist / "_internal"] if (dist / "_internal").is_dir() else [dist]
    return sorted(dist.glob("*/_internal")) + sorted(
        d for d in dist.glob("*") if d.is_dir() and any(d.glob("*.exe"))
        and not (d / "_internal").is_dir())

NAMES = ("*.csv", "portal_users.json", "contoso_users.json", "*holidays_all*.json",
         "Sample Output", "Raw Data", "cmd.json", "*.sql", ".env", ".env.*",
         "client_key.json")
TOP_LEVEL_DIRS = ("live", "recon")


def _top_level_data_dir(root: Path, p: Path) -> bool:
    """`live`/`recon` directly under the bundle root, under an app folder one level
    down (dist/<App>/live), or directly under any `_internal`. Third-party packages
    sit inside _internal/<pkg>/, so their nested folders never match."""
    if p.name.lower() not in TOP_LEVEL_DIRS or not p.is_dir():
        return False
    parent = p.parent.relative_to(root).parts
    if any(root.glob("*.exe")) and not (root / "_internal").is_dir():
        # A Nuitka folder: third-party packages sit directly under the root, so
        # only a data folder directly beside the exe counts.
        return len(parent) == 0
    return len(parent) <= 1 or parent[-1].lower() == "_internal"


def offending(root: Path) -> list[str]:
    """Every file or folder under `root` that the rule above forbids."""
    hits = []
    for p in root.rglob("*"):
        name = p.name.lower()
        if any(fnmatch.fnmatch(name, pat.lower()) for pat in NAMES) \
                or _top_level_data_dir(root, p):
            hits.append(p.relative_to(root).as_posix())
    return sorted(hits)


def _make(root: Path, *rels: str) -> None:
    for rel in rels:
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x")


def test_guard_catches_forbidden_names(tmp_path):
    _make(tmp_path, "ok/app.exe", "_internal/x/portal_users.json", "Raw Data/a.txt",
          "data/holidays_all_2026.json", "q/report.sql", "keys/client_key.json",
          "x/.env", "x/.env.local", "_internal/live/cmd.json", "z/out.csv",
          "_internal/Sample Output/r.xlsx", "recon/r.json", "_internal/recon/r.json",
          "App/live/cmd.json", "App/_internal/recon/r.json")
    hits = offending(tmp_path)
    assert not any(h.startswith("ok") for h in hits)
    for rel in ("_internal/x/portal_users.json", "Raw Data", "data/holidays_all_2026.json",
                "q/report.sql", "keys/client_key.json", "x/.env", "x/.env.local",
                "_internal/live", "_internal/live/cmd.json", "z/out.csv",
                "_internal/Sample Output", "recon", "_internal/recon", "App/live",
                "App/_internal/recon"):
        assert rel in hits, rel


def test_guard_on_a_nuitka_folder_flags_only_data_beside_the_exe(tmp_path):
    _make(tmp_path, "App.exe", "somepkg/live/__init__.py", "live/cmd.json", "x/out.csv")
    assert offending(tmp_path) == ["live", "live/cmd.json", "x/out.csv"]


def test_bundle_roots_for_both_layouts(tmp_path):
    _make(tmp_path, "pyi/App/App.exe", "pyi/App/_internal/a.txt", "nk/App.dist/App.exe")
    assert bundle_roots(tmp_path / "pyi") == [tmp_path / "pyi/App/_internal"]
    assert bundle_roots(tmp_path / "pyi/App") == [tmp_path / "pyi/App/_internal"]
    assert bundle_roots(tmp_path / "nk/App.dist") == [tmp_path / "nk/App.dist"]
    assert bundle_roots(tmp_path / "nk") == [tmp_path / "nk/App.dist"]


def test_guard_ignores_nested_third_party_live_and_recon(tmp_path):
    _make(tmp_path, "_internal/somepkg/live/__init__.py", "_internal/otherpkg/recon/x.py",
          "_internal/somepkg/environment.py", "App/_internal/pkg/sub/live/m.py")
    assert offending(tmp_path) == []


@pytest.mark.skipif(not DIST.is_dir(), reason="dist/ not built yet")
def test_built_bundle_has_no_project_data():
    assert offending(DIST) == []


def log_files(dist: Path) -> list[str]:
    """Every *.log inside a built app folder (the exe's folder, _internal included)."""
    hits = []
    for root in bundle_roots(dist):
        app = root.parent if root.name.lower() == "_internal" else root
        hits += [p.relative_to(app).as_posix() for p in app.rglob("*.log")]
    return sorted(hits)


def test_log_guard_finds_logs_in_both_layouts(tmp_path):
    _make(tmp_path, "pyi/App/App.exe", "pyi/App/_internal/ms-playwright/c/debug.log",
          "nk/App.dist/App.exe", "nk/App.dist/ms-playwright/c/chrome-win/debug.log",
          "nk/build.log")
    assert log_files(tmp_path / "pyi") == ["_internal/ms-playwright/c/debug.log"]
    assert log_files(tmp_path / "nk/App.dist") == ["ms-playwright/c/chrome-win/debug.log"]


@pytest.mark.skipif(not DIST.is_dir(), reason="dist/ not built yet")
def test_built_bundle_has_no_log_files():
    assert log_files(DIST) == []


# Files the frozen code opens, at the path it resolves them to (relative to
# bundle_root(): dist/<App>/_internal for PyInstaller, the exe folder for
# Nuitka): help.GUIDE_REL, about.SECURITY_REL,
# app_icon.ICON_PATH, the splash manifest and every theme glyph.
_SRC_THEME = Path(__file__).resolve().parents[2] / "reporting_suite" / "assets" / "theme"
REQUIRED = ("docs/user-guide/Contoso-Reporting-Suite-User-Guide.pdf",
            "docs/SECURITY-REPORT.pdf",
            "reporting_suite/assets/suite.ico",
            "reporting_suite/assets/splash/manifest.json",
            *(f"reporting_suite/assets/theme/{p.name}" for p in sorted(_SRC_THEME.glob("*.png"))))


@pytest.mark.skipif(not DIST.is_dir(), reason="dist/ not built yet")
def test_built_bundle_has_required_files():
    from reporting_suite.shell import about, help as help_mod
    assert help_mod.GUIDE_REL in REQUIRED and about.SECURITY_REL in REQUIRED
    assert any(r.startswith("reporting_suite/assets/theme/") for r in REQUIRED)
    roots = bundle_roots(DIST)
    assert roots, f"no bundle folder (<App>/_internal or an exe folder) under {DIST}"
    for root in roots:
        missing = [r for r in REQUIRED if not (root / r).is_file()]
        assert missing == [], f"{root}: {missing}"
