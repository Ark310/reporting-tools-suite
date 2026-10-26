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


# --- reporting_suite.shell.paths.bundle_root (round 2, Task 1: Nuitka) -------------

REPO = __import__("pathlib").Path(__file__).resolve().parents[2]


def test_bundle_root_from_source_is_the_repo_root(monkeypatch):
    from reporting_suite.shell import paths
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    assert paths.bundle_root() == REPO
    assert paths.is_frozen() is False


def test_bundle_root_under_pyinstaller_is_meipass(tmp_path, monkeypatch):
    from reporting_suite.shell import paths
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "_internal"), raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "App.exe"))
    assert paths.bundle_root() == tmp_path / "_internal"
    assert paths.is_frozen() is True


def test_bundle_root_frozen_without_meipass_is_the_exe_folder(tmp_path, monkeypatch):
    """Nuitka standalone: data files sit beside the exe, there is no _MEIPASS."""
    from reporting_suite.shell import paths
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ContosoReportingSuite.exe"))
    assert paths.bundle_root() == tmp_path
    assert paths.is_frozen() is True


def test_bundle_root_when_nuitka_compiled_is_the_exe_folder(tmp_path, monkeypatch):
    """A Nuitka-compiled module sees __compiled__ in its globals; sys.frozen may be unset."""
    from reporting_suite.shell import paths
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(paths, "_nuitka_standalone", lambda: True)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ContosoReportingSuite.exe"))
    assert paths.bundle_root() == tmp_path
    assert paths.is_frozen() is True


def test_nuitka_frozen_points_playwright_beside_the_exe(tmp_path, monkeypatch):
    (tmp_path / "ms-playwright").mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ContosoReportingSuite.exe"))
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    entry.configure_playwright_path()
    import os
    assert os.environ["PLAYWRIGHT_BROWSERS_PATH"] == str(tmp_path / "ms-playwright")


def test_help_resolves_the_guide_beside_the_nuitka_exe(tmp_path, monkeypatch):
    from reporting_suite.shell import help as help_mod
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ContosoReportingSuite.exe"))
    assert help_mod.bundled(help_mod.GUIDE_REL) == tmp_path / help_mod.GUIDE_REL


def test_app_assets_resolve_beside_the_nuitka_exe(tmp_path, monkeypatch):
    """Nuitka: the merged assets/ folder sits beside the exe (no _MEIPASS)."""
    from incident_scraper import theme as incident_theme
    from report_downloader.branding import assets as rd_assets
    from rmx.gui import assets as rmx_assets
    from wtr.gui import assets as wtr_assets

    bundle = tmp_path / "assets"
    bundle.mkdir()
    for name in ("incident_icon.ico", "matrix_icon.ico"):
        (bundle / name).write_bytes(b"x")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ContosoReportingSuite.exe"))
    assert incident_theme.asset_path("incident_icon.ico") == bundle / "incident_icon.ico"
    assert rd_assets.assets_dir() == bundle
    assert rmx_assets.icon_path() == bundle / "matrix_icon.ico"
    assert wtr_assets.assets_dir() == bundle


# --- the real build: SUITE_DIST names an exe folder (Nuitka .dist or PyInstaller <App>/) ---

import os as _os  # noqa: E402

import pytest  # noqa: E402

_DIST = _os.environ.get("SUITE_DIST")
_EXE = next(iter(sorted(__import__("pathlib").Path(_DIST).glob("*.exe"))), None) if _DIST else None


@pytest.mark.skipif(_EXE is None, reason="SUITE_DIST not set to a built exe folder")
def test_the_built_folder_holds_every_path_the_frozen_code_resolves(monkeypatch):
    """Simulate the frozen process (sys.executable = the built exe, plus _MEIPASS
    for a PyInstaller folder) and check each runtime lookup lands on a real file."""
    from reporting_suite.shell import help as help_mod
    from reporting_suite.shell import paths
    from incident_scraper import theme as incident_theme
    from report_downloader.branding import assets as rd_assets
    from rmx.gui import assets as rmx_assets
    from wtr.gui import assets as wtr_assets

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(_EXE))
    internal = _EXE.parent / "_internal"
    if internal.is_dir():
        monkeypatch.setattr(sys, "_MEIPASS", str(internal), raising=False)
    else:
        monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    root = paths.bundle_root()
    assert help_mod.bundled(help_mod.GUIDE_REL).is_file()
    assert (root / "docs" / "SECURITY-REPORT.pdf").is_file()
    assert incident_theme.asset_path("incident_icon.ico") is not None
    assert (rd_assets.assets_dir() / rd_assets.ICON_NAME).is_file()
    assert rmx_assets.icon_path() is not None
    assert (wtr_assets.assets_dir() / wtr_assets.ICON_NAME).is_file()
    assert (root / "reporting_suite" / "assets" / "suite.ico").is_file()
    browsers = root / "ms-playwright"
    assert any(browsers.glob("chromium-*/chrome-win/chrome.exe")), browsers
    assert any(browsers.glob("chromium_headless_shell-*")), browsers
    assert (root / "vaderSentiment" / "vader_lexicon.txt").is_file()


def test_compiled_marker_alone_makes_paths_frozen(tmp_path, monkeypatch):
    """Nuitka sets no sys.frozen: _nuitka_standalone() must read the real
    __compiled__ global (here injected into the module) and accept only standalone."""
    from types import SimpleNamespace
    from reporting_suite.shell import paths
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ContosoReportingSuite.exe"))
    assert paths._nuitka_standalone() is False
    monkeypatch.setitem(vars(paths), "__compiled__", SimpleNamespace(standalone=False))
    assert paths._nuitka_standalone() is False and paths.is_frozen() is False
    monkeypatch.setitem(vars(paths), "__compiled__", SimpleNamespace(standalone=True))
    assert paths._nuitka_standalone() is True
    assert paths.is_frozen() is True
    assert paths.bundle_root() == tmp_path
