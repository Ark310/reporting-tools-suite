"""The Weekly Time Ledger tab: shared sign-in, bundled Chromium first, no
scheduler, portal URL from suite settings, embedded without its own header."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _apps_on_path():
    from reporting_suite.__main__ import ensure_apps_on_path
    ensure_apps_on_path()


@pytest.fixture
def home(tmp_path, monkeypatch):
    """WTR keeps its own files under Path.home()/.contoso; never the real one."""
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setattr(Path, "home", staticmethod(lambda: h))
    return h


def _stub_portal(monkeypatch, browsers):
    class FakeBrowser:
        def __init__(self, base, headless=True):
            self.base = base
            self.context = object()
            browsers.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    monkeypatch.setattr("wtr.portal.browser.PortalBrowser", FakeBrowser)
    for mod, fn, ret in [("wtr.portal.ledger", "fetch_ledger", ([], [], [])),
                         ("wtr.portal.leaves", "fetch_leaves", ([], [])),
                         ("wtr.portal.holidays", "fetch_holidays", ([], [])),
                         ("wtr.portal.roster", "fetch_users", ([], [])),
                         ("wtr.portal.tickets", "fetch_ticket_facts", ({}, []))]:
        monkeypatch.setattr(f"{mod}.{fn}", lambda *a, _r=ret, **k: _r)
    import wtr.portal.login as L
    monkeypatch.setattr(L, "login", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not log in")))


# --- sign-in through the broker -------------------------------------------

def test_fetcher_uses_broker_not_login(monkeypatch, tmp_appdata):
    import wtr.cli as cli
    called = {}
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support",
                        lambda ctx, base: called.setdefault("base", base))
    _stub_portal(monkeypatch, [])
    cli._default_fetcher({"portal_url": "https://portal.contoso.example"}, date(2026, 10, 5), date(2026, 10, 8))
    assert called["base"] == "https://portal.contoso.example"


def test_ticket_fetcher_uses_broker_and_needs_no_username(monkeypatch, tmp_appdata):
    import wtr.cli as cli
    calls = []
    browsers = []
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support", lambda ctx, base: calls.append((ctx, base)))
    _stub_portal(monkeypatch, browsers)
    assert cli._default_ticket_fetcher({"portal_url": "https://portal.contoso.example"}) == ({}, [])
    assert calls == [(browsers[0].context, "https://portal.contoso.example")]


def test_fetcher_refuses_an_off_policy_portal_before_attaching(monkeypatch, tmp_appdata):
    import wtr.cli as cli
    from reporting_suite.settings.url_policy import UrlRejected
    calls = []
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support", lambda ctx, base: calls.append(base))
    _stub_portal(monkeypatch, [])
    with pytest.raises(UrlRejected):
        cli._default_fetcher({"portal_url": "https://evil.example.com"}, date(2026, 10, 5), date(2026, 10, 8))
    with pytest.raises(UrlRejected):
        cli._default_ticket_fetcher({"portal_url": "https://evil.example.com"})
    assert calls == []


# --- bundled Chromium first, installed Chrome as fallback -------------------

class _Ctx:
    def set_default_timeout(self, ms):
        pass


class _Browser:
    def new_context(self, **kw):
        return _Ctx()

    def close(self):
        pass


def _fake_pw(monkeypatch, fail_bundled):
    import wtr.portal.browser as browser_mod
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

    monkeypatch.setattr(browser_mod, "sync_playwright", lambda: PW())
    return browser_mod, launches


def test_browser_launches_bundled_chromium_first(monkeypatch):
    browser_mod, launches = _fake_pw(monkeypatch, fail_bundled=False)
    with browser_mod.PortalBrowser("https://portal.contoso.example"):
        pass
    assert len(launches) == 1 and "channel" not in launches[0]


def test_browser_falls_back_to_installed_chrome(monkeypatch):
    browser_mod, launches = _fake_pw(monkeypatch, fail_bundled=True)
    with browser_mod.PortalBrowser("https://portal.contoso.example", headless=False, slow_mo_ms=250):
        pass
    assert [k.get("channel") for k in launches] == [None, "chrome"]
    assert launches[1]["slow_mo"] == 250 and launches[1]["args"] == ["--start-maximized"]
    assert launches[1]["headless"] is False


# --- the scheduler is gone ------------------------------------------------

def test_no_schedule_widgets(qapp):
    from wtr.gui.email_panel import EmailPanel
    p = EmailPanel()
    assert not hasattr(p, "enable_button") and not hasattr(p, "schedule_status")
    assert not hasattr(p, "schedule_recipients") and not hasattr(p, "day")
    assert hasattr(p, "send_button") and hasattr(p, "recipients")


def test_scheduler_module_and_cli_routing_are_gone():
    import importlib.util
    import wtr.gui.__main__ as entry
    assert importlib.util.find_spec("wtr.notify.schedule") is None
    assert not hasattr(entry, "wants_cli")


def test_the_email_panel_keeps_its_schedule_keys_in_the_config(qapp):
    """Editing an email setting must not drop or rewrite the stored schedule keys."""
    from wtr.gui.email_panel import EmailPanel
    cfg = {"email_recipients": ["user@contoso.example"], "email_schedule_recipients": ["user@contoso.example"],
           "email_schedule_day": "FRI", "email_schedule_time": "17:30"}
    p = EmailPanel()
    p.set_config(cfg)
    p.recipients.setPlainText("user@contoso.example")
    assert cfg["email_recipients"] == ["user@contoso.example"]
    assert cfg["email_schedule_recipients"] == ["user@contoso.example"]
    assert (cfg["email_schedule_day"], cfg["email_schedule_time"]) == ("FRI", "17:30")


# --- config: portal URL from suite settings, username optional, output root --

def _suite_url(url):
    from reporting_suite.settings import store
    cfg = store.load()
    cfg["support_url"] = url
    store.save(cfg)


def test_portal_url_comes_from_suite_settings(tmp_appdata, home):
    from wtr.store import config
    _suite_url("https://portal.contoso.example")
    assert config.load()["portal_url"] == "https://portal.contoso.example"


def test_saving_never_writes_the_suite_url_or_default_output_root(tmp_appdata, home):
    from wtr.store import config
    path = home / ".contoso" / "wtr_settings.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"portal_url": "https://portal.contoso.example", "username": "portal.admin",
                                "standard_hours": 8.0}), encoding="utf-8")
    _suite_url("https://portal.contoso.example")
    cfg = config.load()
    cfg["email_recipients"] = ["user@contoso.example"]
    config.save(cfg)
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk["portal_url"] == "https://portal.contoso.example"
    assert on_disk["output_root"] is None
    assert on_disk["username"] == "portal.admin" and on_disk["standard_hours"] == 8.0
    assert on_disk["email_recipients"] == ["user@contoso.example"]


def test_output_root_defaults_to_documents_folder(tmp_appdata, home):
    from wtr.store import config
    root = Path(config.load()["output_root"])
    assert root.parts[-2:] == ("Contoso Reports", "Weekly Time Ledger")


def test_a_chosen_output_root_still_wins(tmp_appdata, home):
    from wtr.store import config
    config.save({"output_root": "C:/reports"})
    assert config.load()["output_root"] == "C:/reports"


def test_other_keys_keep_their_values(tmp_appdata, home):
    from wtr.store import config
    cfg = config.load()
    for key in ("standard_hours", "regular_days_baseline", "half_day_weight", "red_threshold",
                "holiday_locations", "email_recipients", "email_schedule_recipients",
                "email_subject", "email_sender", "email_schedule_day", "email_schedule_time",
                "headless", "username"):
        assert cfg[key] == config.DEFAULTS[key]
    assert config.config_path() == home / ".contoso" / "wtr_settings.json"


# --- the embedded window ----------------------------------------------------

def test_embedded_window_has_no_header_or_own_stylesheet(qapp, tmp_appdata, home):
    from wtr.gui.main_window import MainWindow
    inner = MainWindow(embedded=True)
    assert inner.styleSheet() == ""
    assert inner.header.isHidden()
    assert inner.menuBar().actions(), "the File menu stays inside the tab"
    standalone = MainWindow()
    assert not standalone.header.isHidden()


def test_a_run_uses_the_current_suite_url(qapp, tmp_appdata, home):
    from wtr.gui.main_window import MainWindow
    inner = MainWindow(embedded=True)
    _suite_url("https://portal.contoso.example")
    assert inner._build_request().settings["portal_url"] == "https://portal.contoso.example"


def test_mount_embeds(qapp, tmp_appdata, memory_vault, home, monkeypatch):
    from reporting_suite.auth import hooks
    monkeypatch.setattr(hooks, "_shutdown", [])
    from PySide6.QtCore import Qt
    from reporting_suite.shell.main_window import SuiteWindow
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.adapters import wtr as ad
    w = SuiteWindow()
    settings = SettingsTab()
    widget = ad.mount(w, settings)
    assert w.tabs.widget(3) is widget
    assert w.tabs.tabText(3) == "Weekly Time Ledger"
    assert not (widget.windowFlags() & Qt.Window)
    tops = [widget.top_tabs.tabText(i) for i in range(widget.top_tabs.count())]
    assert tops[:3] == ["Home", "Rules", "Email"]
    assert "Weekly Time Ledger" in settings.app_sections


def test_suite_shutdown_saves_pending_roster_edits(qapp, tmp_appdata, memory_vault, home, monkeypatch):
    """Standalone, closing the window saved pending roster edits; embedded, the
    suite's shutdown does the same."""
    from reporting_suite.auth import hooks
    monkeypatch.setattr(hooks, "_shutdown", [])
    from reporting_suite.shell.main_window import SuiteWindow
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.adapters import wtr as ad
    w = SuiteWindow()
    widget = ad.mount(w, SettingsTab())
    saved = []
    monkeypatch.setattr(widget, "save_roster", lambda: saved.append(1) or True)
    widget._roster_dirty = True
    hooks.run_shutdown()
    assert saved == [1]


def test_mount_apps_mounts_wtr(monkeypatch):
    import reporting_suite.__main__ as m
    from reporting_suite.adapters import downloader, incident, rmx, wtr
    seen = []
    monkeypatch.setattr(incident, "mount", lambda w, s: seen.append("incident"))
    monkeypatch.setattr(downloader, "mount", lambda w, s: seen.append("rd"))
    monkeypatch.setattr(rmx, "mount", lambda w, s: seen.append("rmx"))
    monkeypatch.setattr(wtr, "mount", lambda w, s: seen.append("wtr"))

    class W:
        settings = object()
    m.mount_apps(W())
    assert "wtr" in seen
