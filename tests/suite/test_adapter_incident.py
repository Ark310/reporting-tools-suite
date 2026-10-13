"""The Incident Reports tab: shared sign-in (with 2FA) through the broker, TLS
verified, bundled Chromium first, credentials from suite settings, settings split
into sub-tabs, output under Documents when unset, suite theme. Metrics and outputs
are untouched (tests/golden covers build_report)."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _apps_on_path():
    from reporting_suite.__main__ import ensure_apps_on_path
    ensure_apps_on_path()


@pytest.fixture
def cfg_file(tmp_path, monkeypatch):
    """Point incident's ~/.contoso/incident_settings.json at a temp file."""
    from incident_scraper import appconfig
    p = tmp_path / ".contoso" / "incident_settings.json"
    monkeypatch.setattr(appconfig, "config_path", lambda: p)
    return p


# --- brief Step 1 -------------------------------------------------------------

async def test_ensure_attaches_via_broker(monkeypatch):
    from incident_scraper import run
    seen = {}
    async def fake_attach(ctx, base): seen["base"] = base
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support_async", fake_attach)
    class FakeBr:
        context = object()
        async def open(self): return self
    monkeypatch.setattr("incident_scraper.portal.async_browser.AsyncBrowser", lambda **k: FakeBr())
    ops = run._LiveOps("https://portal.contoso.example", "", "", 4)
    await ops._ensure()
    assert seen["base"] == "https://portal.contoso.example"


def test_tls_errors_not_ignored():
    import inspect
    from incident_scraper.portal import async_browser
    assert "ignore_https_errors" not in inspect.getsource(async_browser)


def test_no_hardcoded_user_path():
    import inspect
    from incident_scraper import creds
    assert "USER" not in inspect.getsource(creds)


def test_load_credentials_from_suite(memory_vault, tmp_appdata):
    from reporting_suite.settings import store, secrets
    d = store.load(); d["support_username"] = "u"; store.save(d); secrets.save_password("support", "u", "p")
    from incident_scraper.creds import load_credentials
    assert load_credentials() == ("https://portal.contoso.example", "u", "p")


# --- sign-in -----------------------------------------------------------------

def _fake_browser(monkeypatch, made):
    class FakeBr:
        def __init__(self, **kw):
            self.kw = kw
            self.context = object()
            made.append(self)

        async def open(self):
            return self

        async def close(self):
            made.append("closed")
    monkeypatch.setattr("incident_scraper.portal.async_browser.AsyncBrowser", FakeBr)


async def test_ensure_never_uses_the_old_login(monkeypatch):
    from incident_scraper import run
    made = []
    _fake_browser(monkeypatch, made)
    async def attach(ctx, base):
        made.append(("attach", ctx, base))
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support_async", attach)
    async def old_login(*a, **k):
        raise AssertionError("tradedesk_login_once must not run")
    monkeypatch.setattr("incident_scraper.portal.tradedesk_login.tradedesk_login_once", old_login)
    ops = run._LiveOps("https://portal.contoso.example/", "u", "p", 4)
    await ops._ensure()
    await ops._ensure()                                   # once per run, not per call
    br = made[0]
    assert br.kw == {"headless": True, "base": "https://portal.contoso.example"}
    assert made[1:] == [("attach", br.context, "https://portal.contoso.example")]


async def test_ensure_refuses_an_off_policy_portal_before_opening_a_browser(monkeypatch):
    from incident_scraper import run
    from reporting_suite.settings.url_policy import UrlRejected
    made = []
    _fake_browser(monkeypatch, made)
    async def attach(ctx, base):
        made.append("attach")
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support_async", attach)
    ops = run._LiveOps("https://evil.example.com", "u", "p", 4)
    with pytest.raises(UrlRejected):
        await ops._ensure()
    assert made == []


async def test_a_failed_sign_in_still_closes_the_browser(monkeypatch, tmp_path):
    """A rejected session (or a bad certificate, now that TLS is verified) fails
    the run with a readable error, and the headless browser is not orphaned."""
    from incident_scraper import run
    made = []
    _fake_browser(monkeypatch, made)
    async def attach(ctx, base):
        raise RuntimeError("net::ERR_CERT_AUTHORITY_INVALID at https://portal.contoso.example/")
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support_async", attach)
    monkeypatch.setattr("reporting_suite.auth.hooks._broker", object())     # inside the suite
    with pytest.raises(RuntimeError, match="ERR_CERT"):
        await run.scrape(tmp_path, "2026-10-13",
                         creds_loader=lambda: ("https://portal.contoso.example", "u", "p"))
    assert made[-1] == "closed"


def test_a_tls_failure_reaches_the_gui_log_not_a_crash(qapp, tmp_path, monkeypatch):
    import incident_scraper.gui.main_window as mw
    import incident_scraper.gui.worker as wk
    async def boom(*a, **k):
        raise RuntimeError("net::ERR_CERT_AUTHORITY_INVALID at https://portal.contoso.example/")
    monkeypatch.setattr(wk, "scrape", boom)
    monkeypatch.setattr(mw.QMessageBox, "warning", lambda *a, **k: None)
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: ("b", "u", "p"))
    w = mw.MainWindow(cfg={"output_dir": str(tmp_path), "workers": 1})
    fails = []
    worker = wk.ReportWorker(output_dir=str(tmp_path), do_scrape=True, do_report=False)
    worker.failed.connect(fails.append)
    worker.failed.connect(w._on_failed)
    worker.run()
    assert fails == ["RuntimeError: net::ERR_CERT_AUTHORITY_INVALID at https://portal.contoso.example/"]
    assert "ERROR: RuntimeError: net::ERR_CERT_AUTHORITY_INVALID" in w.log.toPlainText()
    assert w.status_chip.text() == "Failed"


def test_attach_runs_off_the_gui_thread(qapp, tmp_path, monkeypatch):
    """The 2FA prompt can take minutes; sign-in must never run on the GUI thread."""
    import incident_scraper.gui.worker as wk
    from incident_scraper import run
    made, seen = [], []
    _fake_browser(monkeypatch, made)
    async def attach(ctx, base):
        seen.append(threading.get_ident())
        raise RuntimeError("stop here")
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support_async", attach)
    monkeypatch.setattr(run, "load_credentials", lambda: ("https://portal.contoso.example", "u", "p"))
    worker = wk.ReportWorker(output_dir=str(tmp_path), do_scrape=True, do_report=False)
    t = threading.Thread(target=worker.run)              # ReportWorker runs on a QThread
    t.start(); t.join(10)
    assert seen and seen[0] != threading.get_ident()


# --- browser: bundled Chromium first, TLS verified ------------------------------

def _fake_async_pw(monkeypatch, fail_bundled):
    launches, contexts = [], []

    class Ctx:
        def set_default_timeout(self, ms):
            pass

    class Browser:
        async def new_context(self, **kw):
            contexts.append(kw)
            return Ctx()

        async def close(self):
            pass

    class Chromium:
        async def launch(self, **kw):
            launches.append(kw)
            if fail_bundled and "channel" not in kw:
                raise RuntimeError("Executable doesn't exist")
            return Browser()

    class PW:
        chromium = Chromium()

        async def start(self):
            return self

        async def stop(self):
            pass

    monkeypatch.setattr("incident_scraper.portal.async_browser.async_playwright", lambda: PW())
    return launches, contexts


async def test_browser_launches_bundled_chromium_first(monkeypatch):
    from incident_scraper.portal.async_browser import AsyncBrowser
    launches, contexts = _fake_async_pw(monkeypatch, fail_bundled=False)
    br = await AsyncBrowser(headless=True, base="https://portal.contoso.example").open()
    await br.close()
    assert launches == [{"headless": True}]
    assert contexts == [{"accept_downloads": False}]


async def test_browser_falls_back_to_installed_chrome(monkeypatch):
    from incident_scraper.portal.async_browser import AsyncBrowser
    launches, contexts = _fake_async_pw(monkeypatch, fail_bundled=True)
    br = await AsyncBrowser(headless=True).open()
    await br.close()
    assert [k.get("channel") for k in launches] == [None, "chrome"]
    assert contexts == [{"accept_downloads": False}]


# --- credentials ---------------------------------------------------------------

def test_load_credentials_uses_the_suite_portal_url(memory_vault, tmp_appdata):
    from reporting_suite.settings import store, secrets
    d = store.load(); d["support_url"] = "https://portal.contoso.example/"; d["support_username"] = "u"
    store.save(d); secrets.save_password("support", "u", "p")
    from incident_scraper.creds import load_credentials
    assert load_credentials() == ("https://portal.contoso.example", "u", "p")


@pytest.mark.parametrize("user,message", [
    ("", r"^No portal username found; configure credentials first\.$"),
    ("u", r"^No portal password in keyring for this username\.$")])   # R18: original texts
def test_missing_credentials_fail_with_the_original_messages(memory_vault, tmp_appdata, user, message):
    from reporting_suite.settings import store
    d = store.load(); d["support_username"] = user; store.save(d)
    from incident_scraper.creds import load_credentials
    with pytest.raises(RuntimeError, match=message):
        load_credentials()


def test_old_keyring_entry_is_not_read(memory_vault, tmp_appdata):
    memory_vault.d[("ContosoKBScraper-TicketPortal", "u")] = "old"
    from reporting_suite.settings import store
    d = store.load(); d["support_username"] = "u"; store.save(d)
    from incident_scraper.creds import load_credentials
    with pytest.raises(RuntimeError):
        load_credentials()


# --- output folder (spec 11.6) ---------------------------------------------------

def test_output_dir_defaults_to_documents(cfg_file):
    from incident_scraper import appconfig
    out = Path(appconfig.load()["output_dir"])
    assert out.parts[-2:] == ("Contoso Reports", "Incident Reports")
    assert out.is_absolute()


def test_a_relative_output_dir_falls_back_to_documents(cfg_file):
    """R19: the old relative "output" resolved against the exe's working folder; in
    the suite that is not where the store was, so it is treated as unset (and
    flagged for the live log). Nothing is moved, and the file keeps its value."""
    from incident_scraper import appconfig
    cfg_file.parent.mkdir(parents=True)
    cfg_file.write_text(json.dumps({"output_dir": "output", "workers": 3}), encoding="utf-8")
    cfg = appconfig.load()
    assert cfg["output_dir"] == appconfig.default_output_dir()
    assert cfg["_legacy_output_dir"] == "output"
    appconfig.save(cfg)
    on_disk = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert on_disk["output_dir"] == "output"
    assert "_legacy_output_dir" not in on_disk


def test_an_absolute_output_dir_still_wins(cfg_file):
    from incident_scraper import appconfig
    appconfig.save({"output_dir": r"C:\reports"})
    cfg = appconfig.load()
    assert cfg["output_dir"] == r"C:\reports" and "_legacy_output_dir" not in cfg


def test_the_run_page_says_where_reports_now_go(qapp, cfg_file, monkeypatch):
    import incident_scraper.gui.main_window as mw
    from incident_scraper import appconfig
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: ("b", "u", "p"))
    cfg_file.parent.mkdir(parents=True)
    cfg_file.write_text(json.dumps({"output_dir": "output"}), encoding="utf-8")
    inner = mw.MainWindow(embedded=True)
    log = inner.log.toPlainText()
    assert len(log.splitlines()) == 1
    assert appconfig.default_output_dir() in log and '"output"' in log
    assert "Weights & settings" in log and "Output folder" in log
    quiet = mw.MainWindow(cfg=_full_cfg(output_dir=str(cfg_file.parent)), embedded=True)
    assert quiet.log.toPlainText() == ""


async def test_scraping_outside_the_suite_fails_cleanly(monkeypatch):
    from incident_scraper import run
    from reporting_suite.auth import hooks
    made = []
    _fake_browser(monkeypatch, made)
    monkeypatch.setattr(hooks, "_broker", None)
    ops = run._LiveOps("https://portal.contoso.example", "u", "p", 4)
    with pytest.raises(RuntimeError, match=r"^Run this from the Contoso Reporting Tools Suite\.$"):
        await ops._ensure()


def test_saving_does_not_pin_the_documents_default(cfg_file):
    from incident_scraper import appconfig
    cfg = appconfig.load()
    cfg["workers"] = 6
    appconfig.save(cfg)
    on_disk = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert on_disk["output_dir"] is None and on_disk["workers"] == 6


# --- settings page --------------------------------------------------------------

def _full_cfg(**kw):
    cfg = {"portal_url": "https://portal.contoso.example", "username": "abc",
           "output_dir": "C:/out", "workers": 4, "pseudonymize": False,
           "effort_weights": {"quality": 0.45, "volume": 0.25, "recurrence": 0.30},
           "reason_weights": {"Negligence": 3.0},
           "sentiment_weights": {"description": 0.25, "initial_review": 0.20,
                                 "resolution": 0.45, "comments": 0.10},
           "open_last_on_startup": False, "window_geometry": [1, 2, 3, 4]}
    cfg.update(kw)
    return cfg


def test_settings_page_has_no_credential_fields(qapp):
    from PySide6.QtWidgets import QLineEdit, QWidget
    from incident_scraper.gui.settings_dialog import SettingsPage
    page = SettingsPage(_full_cfg())
    assert isinstance(page, QWidget)
    for gone in ("url_edit", "user_edit", "pw_edit"):
        assert not hasattr(page, gone)
    assert all(e.echoMode() != QLineEdit.Password for e in page.findChildren(QLineEdit))
    vals = page.values()
    assert not {"portal_url", "username", "password"} & set(vals)


def test_settings_page_keeps_every_other_field(qapp):
    from incident_scraper.gui.settings_dialog import SettingsPage
    page = SettingsPage(_full_cfg())
    assert page.out_edit.text() == "C:/out"
    assert (page.workers_spin.minimum(), page.workers_spin.maximum()) == (1, 10)
    for s in [*page.effort_spins.values(), *page.sentiment_spins.values()]:
        assert (s.minimum(), s.maximum(), s.singleStep(), s.decimals()) == (0.0, 1.0, 0.05, 2)
    assert page.values() == {
        "output_dir": "C:/out", "workers": 4, "pseudonymize": False,
        "open_last_on_startup": False,
        "effort_weights": {"quality": 0.45, "volume": 0.25, "recurrence": 0.30},
        "sentiment_weights": {"description": 0.25, "initial_review": 0.20,
                              "resolution": 0.45, "comments": 0.10},
        "reason_weights": {"Negligence": 3.0}}


def test_settings_page_save_persists_and_keeps_untouched_keys(qapp, cfg_file):
    from incident_scraper.gui.settings_dialog import SettingsPage
    from incident_scraper import appconfig
    page = SettingsPage(_full_cfg())
    saved = []
    page.saved.connect(saved.append)
    page.workers_spin.setValue(7)
    page.effort_spins["quality"].setValue(0.9)
    page.save_button.click()
    on_disk = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert on_disk["workers"] == 7 and on_disk["effort_weights"]["quality"] == 0.9
    assert on_disk["username"] == "abc" and on_disk["window_geometry"] == [1, 2, 3, 4]
    assert "password" not in json.dumps(on_disk).lower()
    assert saved and saved[0]["workers"] == 7
    assert appconfig.load()["workers"] == 7


def test_standalone_dialog_still_wraps_the_page(qapp):
    from incident_scraper.gui.settings_dialog import SettingsDialog, SettingsPage
    dlg = SettingsDialog(_full_cfg())
    assert isinstance(dlg.page, SettingsPage)


# --- theme ------------------------------------------------------------------------

def test_theme_keeps_colours_but_no_stylesheet():
    from incident_scraper import theme
    assert theme.PALETTE["brand"] == "#51639e"
    assert not hasattr(theme, "app_stylesheet")


def test_standalone_entry_does_not_apply_the_old_stylesheet():
    import inspect
    from incident_scraper import app
    assert "app_stylesheet" not in inspect.getsource(app)


# --- the embedded window -------------------------------------------------------------

def test_embedded_window_hides_branding_but_keeps_status(qapp, tmp_path, monkeypatch):
    import incident_scraper.gui.main_window as mw
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: ("b", "u", "p"))
    inner = mw.MainWindow(cfg=_full_cfg(output_dir=str(tmp_path)), embedded=True)
    assert inner.styleSheet() == ""
    assert inner.brand_header.isHidden()
    assert not inner.status_chip.isHidden()
    standalone = mw.MainWindow(cfg=_full_cfg(output_dir=str(tmp_path)))
    assert not standalone.brand_header.isHidden()


def _mount(qapp, monkeypatch, tmp_path, creds=True):
    import incident_scraper.gui.main_window as mw
    from incident_scraper import appconfig
    from reporting_suite.shell.main_window import SuiteWindow
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.adapters import incident as ad
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: ("b", "u", "p") if creds else None)
    p = tmp_path / ".contoso" / "incident_settings.json"
    monkeypatch.setattr(appconfig, "config_path", lambda: p)
    appconfig.save(_full_cfg(output_dir=str(tmp_path / "out")))
    w = SuiteWindow()
    settings = SettingsTab()
    tabs = ad.mount(w, settings)
    return w, settings, tabs


def test_mount_embeds_two_sub_tabs(qapp, tmp_appdata, memory_vault, monkeypatch):
    from PySide6.QtCore import Qt
    from incident_scraper.gui.main_window import MainWindow
    from incident_scraper.gui.settings_dialog import SettingsPage
    w, settings, tabs = _mount(qapp, monkeypatch, tmp_appdata)
    i = [w.tabs.tabText(k) for k in range(w.tabs.count())].index("Incident Reports")
    assert w.tabs.widget(i) is tabs
    # "&&" is a literal ampersand in a tab label (a bare "&" would underline the next letter)
    assert [tabs.tabText(k) for k in range(tabs.count())] == ["Run && report", "Weights && settings"]
    run_page, weights = tabs.widget(0), tabs.widget(1)
    assert isinstance(run_page, MainWindow) and not (run_page.windowFlags() & Qt.Window)
    assert run_page.brand_header.isHidden()
    assert isinstance(weights, SettingsPage)
    assert "Incident Reports" in settings.app_sections


def test_settings_button_switches_to_the_weights_sub_tab(qapp, tmp_appdata, memory_vault, monkeypatch):
    import incident_scraper.gui.main_window as mw
    monkeypatch.setattr(mw.SettingsDialog, "exec",
                        lambda self: (_ for _ in ()).throw(AssertionError("no dialog when embedded")))
    w, settings, tabs = _mount(qapp, monkeypatch, tmp_appdata)
    tabs.setCurrentIndex(0)
    tabs.widget(0).settings_btn.click()
    assert tabs.currentIndex() == 1


def test_saving_weights_reloads_the_run_page(qapp, tmp_appdata, memory_vault, monkeypatch):
    w, settings, tabs = _mount(qapp, monkeypatch, tmp_appdata)
    run_page, page = tabs.widget(0), tabs.widget(1)
    page.workers_spin.setValue(9)
    page.save_button.click()
    assert run_page.cfg["workers"] == 9


def test_missing_credentials_route_to_suite_settings(qapp, tmp_appdata, memory_vault, monkeypatch):
    w, settings, tabs = _mount(qapp, monkeypatch, tmp_appdata, creds=False)
    run_page = tabs.widget(0)
    assert run_page.run_btn.isEnabled() is False
    assert "credential" in run_page.creds_label.text().lower()
    w.tabs.setCurrentIndex(0)
    run_page.creds_label.linkActivated.emit("settings")
    assert w.tabs.currentWidget() is w.settings_placeholder or \
        w.tabs.currentIndex() == w.tabs.count() - 1


def test_credentials_status_refreshes_when_the_tab_is_shown(qapp, tmp_appdata, memory_vault, monkeypatch):
    import incident_scraper.gui.main_window as mw
    w, settings, tabs = _mount(qapp, monkeypatch, tmp_appdata, creds=False)
    run_page = tabs.widget(0)
    assert run_page.run_btn.isEnabled() is False
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: ("b", "u", "p"))
    w.tabs.setCurrentIndex(0)
    w.tabs.setCurrentWidget(tabs)
    assert run_page.run_btn.isEnabled() is True


def test_mount_apps_keeps_tab_order(monkeypatch):
    import reporting_suite.__main__ as m
    from reporting_suite.adapters import downloader, incident, rmx, wtr
    seen = []
    for name, mod in (("rd", downloader), ("wtr", wtr), ("rmx", rmx), ("incident", incident)):
        monkeypatch.setattr(mod, "mount", lambda w, s, n=name: seen.append(n))

    class W:
        settings = object()
    m.mount_apps(W())
    assert "incident" in seen
    assert seen.index("rmx") < seen.index("wtr")


# --- R17: the suite refuses to close while a run is in progress -------------------

_RUN_MSG = ("A scrape/report run is still in progress. Please wait for it to "
            "finish before closing.")


@pytest.fixture
def clean_vetoes(monkeypatch):
    from reporting_suite.auth import hooks
    monkeypatch.setattr(hooks, "_close_vetoes", [])
    return hooks


def _close(w, monkeypatch):
    from PySide6.QtGui import QCloseEvent
    import reporting_suite.shell.main_window as smw
    told = []
    monkeypatch.setattr(smw.QMessageBox, "information", lambda *a, **k: told.append(a[1:3]))
    ev = QCloseEvent()
    w.closeEvent(ev)
    return ev.isAccepted(), told


def test_a_veto_blocks_close_and_says_why(qapp, clean_vetoes, monkeypatch):
    from reporting_suite.shell.main_window import SuiteWindow
    clean_vetoes.on_close_request(lambda: "busy one")
    clean_vetoes.on_close_request(lambda: None)
    clean_vetoes.on_close_request(lambda: "busy two")
    assert clean_vetoes.close_blockers() == ["busy one", "busy two"]
    accepted, told = _close(SuiteWindow(), monkeypatch)
    assert accepted is False
    assert told and "busy one" in told[0][1] and "busy two" in told[0][1]


def test_no_blockers_closes(qapp, clean_vetoes, monkeypatch):
    from reporting_suite.shell.main_window import SuiteWindow
    clean_vetoes.on_close_request(lambda: None)
    accepted, told = _close(SuiteWindow(), monkeypatch)
    assert accepted is True and told == []


def test_a_failing_veto_does_not_trap_the_user(qapp, clean_vetoes, monkeypatch):
    from reporting_suite.shell.main_window import SuiteWindow
    clean_vetoes.on_close_request(lambda: 1 / 0)
    accepted, _ = _close(SuiteWindow(), monkeypatch)
    assert accepted is True


def test_incident_veto_only_while_a_run_is_in_progress(qapp, tmp_appdata, memory_vault,
                                                       clean_vetoes, monkeypatch):
    w, settings, tabs = _mount(qapp, monkeypatch, tmp_appdata)
    inner = tabs.widget(0)
    assert clean_vetoes.close_blockers() == []
    inner._thread = object()
    try:
        assert clean_vetoes.close_blockers() == [_RUN_MSG]
        accepted, told = _close(w, monkeypatch)
        assert accepted is False and told[0] == ("Run in progress", _RUN_MSG)
    finally:
        inner._thread = None
    assert clean_vetoes.close_blockers() == []


def test_other_apps_register_no_close_veto(qapp, tmp_appdata, memory_vault, clean_vetoes):
    """None of the other originals refused to close mid-run: WTR's closeEvent only
    saves roster edits, rmx has no closeEvent, and the Report Downloader's only
    WM_DELETE_WINDOW handler is on its roster dialog."""
    from reporting_suite.shell.main_window import SuiteWindow
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.adapters import downloader, rmx, wtr
    w = SuiteWindow()
    for ad in (rmx, wtr, downloader):
        ad.mount(w, SettingsTab())
    assert clean_vetoes._close_vetoes == []
