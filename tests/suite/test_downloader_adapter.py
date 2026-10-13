"""The Report Downloader tab adapter: three sub-tabs, a Settings section, a shutdown hook."""
from __future__ import annotations

from contextlib import contextmanager

import pytest


@pytest.fixture
def mounted(qapp, tmp_appdata, memory_vault, monkeypatch):
    from reporting_suite.__main__ import ensure_apps_on_path
    ensure_apps_on_path()
    from reporting_suite.auth import hooks
    monkeypatch.setattr(hooks, "_shutdown", [])
    from reporting_suite.adapters import downloader
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.shell.main_window import SuiteWindow
    w = SuiteWindow()
    settings = SettingsTab(broker=None)
    w.set_app_widget("Settings", settings)
    w.settings = settings
    tabs = downloader.mount(w, settings)
    return w, settings, tabs, hooks


def _tab(w, name):
    return w.tabs.widget([w.tabs.tabText(i) for i in range(w.tabs.count())].index(name))


def test_mount_places_three_sub_tabs(mounted):
    w, _settings, tabs, _hooks = mounted
    assert _tab(w, "Report Downloader") is tabs
    assert [tabs.tabText(i) for i in range(tabs.count())] == ["Run", "Clients", "Save folders"]
    p = tabs.panel
    assert [tabs.widget(i) for i in range(3)] == [p.run_page, p.clients_page, p.folders_page]


def test_mount_adds_a_settings_section(mounted):
    _w, settings, _tabs, _hooks = mounted
    assert "Report Downloader" in settings.app_sections


def test_mount_registers_the_shutdown_disconnect(mounted):
    from reporting_suite.adapters import downloader
    _w, _s, _t, hooks = mounted
    assert hooks._shutdown == [downloader._disconnect_reports]


def test_missing_credentials_routes_to_settings(mounted):
    w, _s, tabs, _hooks = mounted
    from reporting_suite.settings.store import settings_path
    w.tabs.setCurrentIndex(0)
    p = tabs.panel
    p.set_test_state(clients=["Acme"], parent_dir=settings_path().parent.parent)
    p.start_button.click()
    assert w.tabs.currentIndex() == w.tabs.count() - 1
    assert "Settings" in p.last_error
    assert p.worker_thread is None


class _Ctx:
    def __init__(self):
        self.cookies = []

    def add_cookies(self, c):
        self.cookies.extend(c)

    def add_init_script(self, script=None, **k):
        pass


class _Page:
    def __init__(self):
        self.visited = []

    def goto(self, url, **k):
        self.visited.append(url)

    def wait_for_load_state(self, *a, **k):
        pass


def _fake_browser(monkeypatch, ctx, page, disconnected):
    from report_downloader.automation import browser

    @contextmanager
    def launch(*, headless, downloads_dir):
        launch.headless = headless
        yield "B", ctx, page
    monkeypatch.setattr(browser, "launch", launch)
    monkeypatch.setattr(browser, "disconnect", lambda pg, **k: disconnected.append(pg) or True)
    return launch


def test_shutdown_disconnects_a_live_reports_session(mounted, monkeypatch):
    from reporting_suite.adapters import downloader
    _w, _s, _t, hooks = mounted
    ctx, page, disconnected = _Ctx(), _Page(), []
    launch = _fake_browser(monkeypatch, ctx, page, disconnected)
    state = {"cookies": [{"name": "s", "value": "v"}], "origins": []}
    monkeypatch.setattr(hooks, "state_for", lambda portal: state if portal == "reports" else None)
    downloader._disconnect_reports()
    assert launch.headless is True
    assert ctx.cookies == state["cookies"]
    assert page.visited == ["http://reports.contoso.example"]
    assert disconnected == [page]


def test_shutdown_without_a_session_launches_nothing(mounted, monkeypatch):
    from reporting_suite.adapters import downloader
    _w, _s, _t, hooks = mounted
    ctx, page, disconnected = _Ctx(), _Page(), []
    launch = _fake_browser(monkeypatch, ctx, page, disconnected)
    monkeypatch.setattr(hooks, "state_for", lambda portal: None)
    downloader._disconnect_reports()
    assert not hasattr(launch, "headless") and disconnected == []


def test_build_window_mounts_the_downloader(qapp, tmp_appdata, memory_vault, monkeypatch):
    from reporting_suite.auth import hooks
    monkeypatch.setattr(hooks, "_shutdown", [])
    from reporting_suite.__main__ import build_window
    w = build_window(show_splash=False)
    tabs = _tab(w, "Report Downloader")
    assert hasattr(tabs, "panel")
