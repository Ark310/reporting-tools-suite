"""Task 17: the frozen exe finds its bundled Chromium and its data files."""
from __future__ import annotations

import sys

from reporting_suite import __main__ as entry


def test_frozen_run_points_playwright_at_the_bundled_chromium(tmp_path, monkeypatch):
    (tmp_path / "ms-playwright").mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    entry.configure_playwright_path()
    import os
    assert os.environ["PLAYWRIGHT_BROWSERS_PATH"] == str(tmp_path / "ms-playwright")


def test_a_user_set_browsers_path_is_left_alone(tmp_path, monkeypatch):
    (tmp_path / "ms-playwright").mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", "D:/mine")
    entry.configure_playwright_path()
    import os
    assert os.environ["PLAYWRIGHT_BROWSERS_PATH"] == "D:/mine"


def test_from_source_the_browsers_path_is_not_set(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    entry.configure_playwright_path()
    import os
    assert "PLAYWRIGHT_BROWSERS_PATH" not in os.environ


def test_app_assets_resolve_under_meipass_assets_when_frozen(tmp_path, monkeypatch):
    """The four apps all look in _MEIPASS/assets when frozen; suite.spec merges
    their asset folders there. Each must find its own icon by name."""
    from incident_scraper import theme as incident_theme
    from report_downloader.branding import assets as rd_assets
    from rmx.gui import assets as rmx_assets
    from wtr.gui import assets as wtr_assets

    bundle = tmp_path / "assets"
    bundle.mkdir()
    for name in ("incident_icon.ico", "report_downloader.ico", "matrix_icon.ico",
                 "clock_icon.ico", "Contoso-logo.png"):
        (bundle / name).write_bytes(b"x")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert incident_theme.asset_path("incident_icon.ico") == bundle / "incident_icon.ico"
    assert rd_assets.assets_dir() == bundle
    assert rmx_assets.icon_path() == bundle / "matrix_icon.ico"
    assert wtr_assets.assets_dir() == bundle
