"""The built exe folder must not carry data files from the original projects.

Skipped until a build exists (Task 17 produces dist/)."""
from __future__ import annotations

import fnmatch
from pathlib import Path

import pytest

DIST = Path(__file__).resolve().parents[2] / "dist"

FORBIDDEN = ("*.csv", "portal_users.json", "contoso_users.json", "*holidays_all*.json",
             "Sample Output", "Raw Data", "recon", "live", "cmd.json", "*.sql", ".env",
             "client_key.json")


def offending(root: Path) -> list[str]:
    """Every file or folder under `root` whose name matches a forbidden pattern."""
    hits = []
    for p in root.rglob("*"):
        if any(fnmatch.fnmatch(p.name.lower(), pat.lower()) for pat in FORBIDDEN):
            hits.append(str(p.relative_to(root)))
    return sorted(hits)


def test_guard_catches_forbidden_names(tmp_path):
    for rel in ("ok/app.exe", "_internal/x/portal_users.json", "Raw Data/a.txt",
                "data/holidays_all_2026.json", "q/report.sql", "keys/client_key.json",
                "x/.env", "y/live/cmd.json", "z/out.csv"):
        f = tmp_path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x")
    hits = offending(tmp_path)
    assert "ok" not in hits and str(Path("ok/app.exe")) not in hits
    for name in ("portal_users.json", "Raw Data", "holidays_all_2026.json", "report.sql",
                 "client_key.json", ".env", "live", "cmd.json", "out.csv"):
        assert any(Path(h).name == name for h in hits), name


@pytest.mark.skipif(not DIST.is_dir(), reason="dist/ not built yet")
def test_built_bundle_has_no_project_data():
    assert offending(DIST) == []
