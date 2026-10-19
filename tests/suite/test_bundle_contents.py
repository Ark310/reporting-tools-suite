"""The built exe folder must not carry data files from the original projects.

Skipped until a build exists (Task 17 produces dist/).

Rule:
* NAMES match a file or folder at any depth (case-insensitive).
* TOP_LEVEL_DIRS (`live`, `recon`) match only a folder sitting directly under the
  bundle root, under the app folder one level down (dist/<App>/), or directly under
  `_internal` (PyInstaller's data folder): where a project-derived data folder would land. A third-party package may have
  its own nested folder with one of these names, so those are left alone.
"""
from __future__ import annotations

import fnmatch
from pathlib import Path

import pytest

DIST = Path(__file__).resolve().parents[2] / "dist"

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


def test_guard_ignores_nested_third_party_live_and_recon(tmp_path):
    _make(tmp_path, "_internal/somepkg/live/__init__.py", "_internal/otherpkg/recon/x.py",
          "_internal/somepkg/environment.py", "App/_internal/pkg/sub/live/m.py")
    assert offending(tmp_path) == []


@pytest.mark.skipif(not DIST.is_dir(), reason="dist/ not built yet")
def test_built_bundle_has_no_project_data():
    assert offending(DIST) == []


# Files the frozen code opens, at the path it resolves them to (relative to
# _MEIPASS, i.e. dist/<App>/_internal): help.GUIDE_REL, about.SECURITY_REL,
# app_icon.ICON_PATH, the splash manifest and every theme glyph.
_SRC_THEME = Path(__file__).resolve().parents[2] / "reporting_suite" / "assets" / "theme"
REQUIRED = ("docs/user-guide/Contoso-Reporting-Suite-User-Guide.pdf",
            "docs/SECURITY-REPORT.md",
            "reporting_suite/assets/suite.ico",
            "reporting_suite/assets/splash/manifest.json",
            *(f"reporting_suite/assets/theme/{p.name}" for p in sorted(_SRC_THEME.glob("*.png"))))


@pytest.mark.skipif(not DIST.is_dir(), reason="dist/ not built yet")
def test_built_bundle_has_required_files():
    from reporting_suite.shell import about, help as help_mod
    assert help_mod.GUIDE_REL in REQUIRED and about.SECURITY_REL in REQUIRED
    assert any(r.startswith("reporting_suite/assets/theme/") for r in REQUIRED)
    roots = sorted(DIST.glob("*/_internal"))
    assert roots, "no <App>/_internal folder under dist/"
    for meipass in roots:
        missing = [r for r in REQUIRED if not (meipass / r).is_file()]
        assert missing == [], f"{meipass}: {missing}"
