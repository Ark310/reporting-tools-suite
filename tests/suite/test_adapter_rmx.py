"""The Resource Matrix tab: shared sign-in, bundled Chromium first, portal URL
from suite settings, suite palette (BEHIND/OVER unchanged), embedded without
its own header, portal exports kept out of the install folder."""
from __future__ import annotations

import threading
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _apps_on_path():
    from reporting_suite.__main__ import ensure_apps_on_path
    ensure_apps_on_path()


def _suite_url(url):
    from reporting_suite.settings import store
    cfg = store.load()
    cfg["support_url"] = url
    store.save(cfg)


def _stub_portal(monkeypatch, browsers):
    from rmx.portal.scrape import ScrapeResult

    class FakeBrowser:
        def __init__(self, base="https://portal.contoso.example", headless=True, **kw):
            self.base = base.rstrip("/")
            self.headless = headless
            self.context = object()
            browsers.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    monkeypatch.setattr("rmx.portal.browser.PortalBrowser", FakeBrowser)
    monkeypatch.setattr("rmx.portal.scrape.fetch_all", lambda *a, **k: ScrapeResult())
    monkeypatch.setattr("rmx.portal.login.sign_in",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not sign in")))


def _run(worker):
    out = []
    worker.done.connect(out.append)
    worker.run()
    return out[0]


# --- sign-in through the broker -------------------------------------------

def test_worker_attaches_the_shared_session_and_never_signs_in(qapp, tmp_appdata, monkeypatch):
    from rmx.gui.refresh import PortalWorker
    calls, browsers = [], []
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support", lambda ctx, base: calls.append((ctx, base)))
    _stub_portal(monkeypatch, browsers)
    _suite_url("https://portal.contoso.example")
    result = _run(PortalWorker("", "", tmp_appdata / "Raw Data"))
    assert result.problems == []
    assert browsers[0].base == "https://portal.contoso.example" and browsers[0].headless is True
    assert calls == [(browsers[0].context, "https://portal.contoso.example")]


def test_worker_refuses_an_off_policy_portal_before_attaching(qapp, tmp_appdata, monkeypatch):
    from rmx.gui.refresh import PortalWorker
    calls = []
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support", lambda ctx, base: calls.append(base))
    _stub_portal(monkeypatch, [])
    _suite_url("https://evil.example.com")
    result = _run(PortalWorker("", "", tmp_appdata / "Raw Data"))
    assert calls == []
    assert any("UrlRejected" in p for p in result.problems)


def test_attach_runs_on_the_worker_thread_not_the_gui_thread(qapp, tmp_appdata, monkeypatch):
    """attach_support can block for minutes on a 2FA code; it must never run on the GUI thread."""
    from rmx.gui.refresh import PortalWorker
    seen = []
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support",
                        lambda ctx, base: seen.append(threading.get_ident()))
    _stub_portal(monkeypatch, [])
    worker = PortalWorker("", "", tmp_appdata / "Raw Data")
    worker.start()
    assert worker.wait(10_000)
    assert seen and seen[0] != threading.get_ident()


def _Window(folder):
    """A stand-in for rmx's MainWindow: a real widget (dialogs parent to it)."""
    from PySide6.QtWidgets import QWidget
    from rmx.store.settings import Settings

    class W(QWidget):
        def __init__(self):
            super().__init__()
            self.settings = Settings(data_folder=str(folder))
            self.shown_settings = 0
            self._portal_worker = None

        def suite_show_settings(self):
            self.shown_settings += 1
    return W()


def test_refresh_without_credentials_routes_to_settings(qapp, tmp_appdata, memory_vault, monkeypatch):
    import rmx.gui.refresh as refresh
    from PySide6.QtWidgets import QMessageBox
    told = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: told.append(a[2]))
    monkeypatch.setattr(refresh.SignInDialog, "exec",
                        lambda self: (_ for _ in ()).throw(AssertionError("no rmx sign-in dialog")))
    monkeypatch.setattr(refresh, "PortalWorker",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no fetch")))
    w = _Window(tmp_appdata)
    refresh.refresh_from_portal(w)
    assert w.shown_settings == 1
    assert told and "Settings" in told[0]


def test_refresh_with_credentials_starts_the_worker_without_a_password(qapp, tmp_appdata, monkeypatch):
    import rmx.gui.refresh as refresh
    monkeypatch.setattr("reporting_suite.settings.settings_tab.has_credentials", lambda portal: portal == "support")
    monkeypatch.setattr(refresh.SignInDialog, "exec",
                        lambda self: (_ for _ in ()).throw(AssertionError("no rmx sign-in dialog")))
    made = []

    class Sig:
        def connect(self, *a, **k):
            pass

    class FakeWorker:
        def __init__(self, username, password, into, parent=None):
            made.append((username, password, into))
            self.step, self.needs_code, self.done = Sig(), Sig(), Sig()

        def start(self):
            made.append("started")

    monkeypatch.setattr(refresh, "PortalWorker", FakeWorker)
    w = _Window(tmp_appdata / "exports")
    refresh.refresh_from_portal(w)
    assert made == [("", "", tmp_appdata / "exports"), "started"]
    assert w.shown_settings == 0


# --- palette ---------------------------------------------------------------

def test_palette_is_the_suite_palette_with_meaning_colours_kept():
    from rmx.gui import palette
    assert (palette.BRAND, palette.BRAND_DEEP, palette.INK, palette.MUTED) == (
        "#51639e", "#3f4f82", "#1e2536", "#6b7480")
    assert palette.BEHIND == "#b3261e" and palette.OVER == "#a15c00"


def test_no_old_brand_literals_left_in_chrome():
    gui = Path(__file__).resolve().parents[2] / "apps" / "rmx" / "gui"
    for f in gui.glob("*.py"):
        text = f.read_text(encoding="utf-8").lower()
        assert "#0b3a63" not in text, f.name
        if f.name != "palette.py":
            assert "#0f4c81" not in text, f.name


# --- bundled Chromium first, installed Chrome as fallback -------------------

class _Ctx:
    def set_default_timeout(self, ms):
        pass

    def close(self):
        pass


class _Browser:
    def new_context(self, **kw):
        return _Ctx()

    def close(self):
        pass


def _fake_pw(monkeypatch, fail_bundled):
    launches = []

    class Chromium:
        def launch(self, **kw):
            launches.append(kw)
            if fail_bundled and "channel" not in kw:
                raise RuntimeError("Executable doesn't exist")
            return _Browser()

    class PW:
        chromium = Chromium()

        def start(self):
            return self

        def stop(self):
            pass

    monkeypatch.setattr("playwright.sync_api.sync_playwright", lambda: PW())
    return launches


def test_browser_launches_bundled_chromium_first(monkeypatch):
    from rmx.portal.browser import PortalBrowser
    launches = _fake_pw(monkeypatch, fail_bundled=False)
    with PortalBrowser("https://portal.contoso.example"):
        pass
    assert len(launches) == 1 and "channel" not in launches[0]


def test_browser_falls_back_to_installed_chrome(monkeypatch):
    from rmx.portal.browser import PortalBrowser
    launches = _fake_pw(monkeypatch, fail_bundled=True)
    with PortalBrowser("https://portal.contoso.example", headless=False, slow_mo_ms=250):
        pass
    assert [k.get("channel") for k in launches] == [None, "chrome"]
    assert launches[1]["slow_mo"] == 250 and launches[1]["args"] == ["--start-maximized"]
    assert launches[1]["headless"] is False


# --- portal exports out of the install folder --------------------------------

def test_default_data_folder_is_under_the_suite_appdata(tmp_appdata):
    from rmx.store.settings import Settings, app_dir
    assert Settings().resolved_data_folder() == (
        tmp_appdata / "Contoso Reporting Suite" / "rmx" / "Raw Data")
    # Settings, roster and holidays stay where the standalone app kept them.
    assert app_dir() == tmp_appdata / "ContosoResourceMatrix"


def test_a_chosen_data_folder_still_wins(tmp_appdata, tmp_path):
    from rmx.store.settings import Settings
    assert Settings(data_folder=str(tmp_path / "x")).resolved_data_folder() == tmp_path / "x"


# --- the embedded window ----------------------------------------------------

def test_embedded_window_has_no_header(qapp, tmp_appdata):
    from rmx.gui.main_window import MainWindow
    inner = MainWindow(splash=None, embedded=True)
    assert inner.styleSheet() == ""
    assert inner.header.isHidden()
    standalone = MainWindow()
    assert not standalone.header.isHidden()


def test_mount_embeds(qapp, tmp_appdata, memory_vault, monkeypatch):
    from PySide6.QtCore import Qt
    from reporting_suite.shell.main_window import SuiteWindow
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.adapters import rmx as ad
    w = SuiteWindow()
    settings = SettingsTab()
    widget = ad.mount(w, settings)
    assert w.tabs.widget(2) is widget
    assert w.tabs.tabText(2) == "Resource Matrix"
    assert not (widget.windowFlags() & Qt.Window)
    assert widget.header.isHidden()
    assert widget.suite_show_settings == w.show_settings
    subs = [widget.tabs.tabText(i) for i in range(widget.tabs.count())]
    assert subs[:2] == ["Matrix", "Roster"]
    assert "Resource Matrix" in settings.app_sections


def test_mount_apps_mounts_rmx_before_wtr(monkeypatch):
    import reporting_suite.__main__ as m
    from reporting_suite.adapters import downloader, incident, rmx, wtr
    seen = []
    monkeypatch.setattr(incident, "mount", lambda w, s: seen.append("incident"))
    monkeypatch.setattr(downloader, "mount", lambda w, s: seen.append("rd"))
    monkeypatch.setattr(wtr, "mount", lambda w, s: seen.append("wtr"))
    monkeypatch.setattr(rmx, "mount", lambda w, s: seen.append("rmx"))

    class W:
        settings = object()
    m.mount_apps(W())
    assert seen.index("rmx") < seen.index("wtr")


@pytest.mark.parametrize("signed_in", [True, False])
def test_auto_refresh_on_open_follows_the_suite_sign_in(qapp, tmp_appdata, monkeypatch, signed_in):
    """'Only when a sign-in is already saved' now means the suite's Support sign-in;
    rmx's own (no longer used) saved credentials neither start nor stop it."""
    import rmx.gui.main_window as mw
    import rmx.store.creds as creds
    monkeypatch.setattr("reporting_suite.settings.settings_tab.has_credentials",
                        lambda portal: signed_in and portal == "support")
    monkeypatch.setattr(creds, "is_remembered", lambda u: not signed_in)
    inner = mw.MainWindow(splash=None, embedded=True)
    started = []
    monkeypatch.setattr(mw, "refresh_from_portal", lambda w: started.append(w))
    monkeypatch.setattr(mw.QTimer, "singleShot", lambda ms, fn: fn())
    inner._maybe_auto_refresh()
    assert started == ([inner] if signed_in else [])


# --- R15: embedded auto-refresh waits for the first view of the tab ------------

def _mounted(monkeypatch, signed_in=True):
    import rmx.gui.main_window as mw
    from reporting_suite.shell.main_window import SuiteWindow
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.adapters import rmx as ad
    monkeypatch.setattr("reporting_suite.settings.settings_tab.has_credentials",
                        lambda portal: signed_in and portal == "support")
    calls = []
    monkeypatch.setattr(mw, "refresh_from_portal", lambda w: calls.append(w))
    monkeypatch.setattr(mw, "AUTO_REFRESH_DELAY_MS", 0)
    w = SuiteWindow()
    inner = ad.mount(w, SettingsTab())

    class Started:
        """Refreshes started by THIS inner window (earlier tests' windows may
        still have a pending first load of their own)."""
        def __eq__(self, other):
            return [c for c in calls if c is inner] == other
    return w, inner, Started()


def _spin(qapp, rounds=5):
    for _ in range(rounds):
        qapp.processEvents()


def test_mounting_does_not_auto_refresh(qapp, tmp_appdata, memory_vault, monkeypatch):
    w, inner, started = _mounted(monkeypatch)
    _spin(qapp)                       # _first_load runs
    w.show()
    _spin(qapp)                       # suite visible, but on Home
    try:
        assert started == []
    finally:
        w.hide()


def test_first_view_of_the_tab_auto_refreshes_once(qapp, tmp_appdata, memory_vault, monkeypatch):
    w, inner, started = _mounted(monkeypatch)
    _spin(qapp)
    w.show()
    try:
        w.tabs.setCurrentWidget(inner)
        _spin(qapp)
        assert started == [inner]
        w.tabs.setCurrentIndex(0)
        _spin(qapp)
        w.tabs.setCurrentWidget(inner)
        _spin(qapp)
        assert started == [inner]
    finally:
        w.hide()


def test_standalone_still_auto_refreshes_at_first_load(qapp, tmp_appdata, monkeypatch):
    import rmx.gui.main_window as mw
    calls = []
    monkeypatch.setattr(mw.MainWindow, "_maybe_auto_refresh", lambda self: calls.append(self))
    standalone = mw.MainWindow()
    standalone._first_load()
    assert calls == [standalone]
    embedded = mw.MainWindow(embedded=True)
    embedded._first_load()
    assert calls == [standalone]


# --- R16: embedded right-click opens Settings, never forgets legacy creds ------

def _refresh_button(inner):
    from PySide6.QtWidgets import QPushButton
    return next(b for b in inner.findChildren(QPushButton) if b.text() == "Refresh from portal")


def test_embedded_right_click_opens_settings_and_keeps_legacy_creds(qapp, tmp_appdata, monkeypatch):
    import rmx.gui.main_window as mw
    import rmx.store.creds as creds
    from PySide6.QtCore import QPoint
    monkeypatch.setattr(creds, "forget", lambda *a: (_ for _ in ()).throw(AssertionError("forgot")))
    monkeypatch.setattr(mw, "forget_sign_in", lambda w: (_ for _ in ()).throw(AssertionError("forgot")))
    inner = mw.MainWindow(embedded=True)
    shown = []
    inner.suite_show_settings = lambda: shown.append(1)
    button = _refresh_button(inner)
    button.customContextMenuRequested.emit(QPoint(1, 1))
    assert shown == [1]
    assert button.toolTip() == ("Downloads the latest exports from the Support portal "
                                "using your sign-in from Settings → Support portal.")


def test_standalone_right_click_still_forgets(qapp, tmp_appdata, monkeypatch):
    import rmx.gui.main_window as mw
    from PySide6.QtCore import QPoint
    forgot = []
    monkeypatch.setattr(mw, "forget_sign_in", lambda w: forgot.append(w))
    inner = mw.MainWindow()
    button = _refresh_button(inner)
    button.customContextMenuRequested.emit(QPoint(1, 1))
    assert forgot == [inner]
    assert "Right-click to forget the saved sign-in" in button.toolTip()
