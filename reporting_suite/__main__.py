"""Entry point: python -m reporting_suite.

Startup order: apps/ on sys.path, credit check, theme, splash; the window, the
session broker and the app tabs are built while the splash plays; the window is
shown when the splash finishes (on Settings with a welcome banner when this PC
has no sign-in yet).
"""
from __future__ import annotations

import logging
import os
import sys
import threading
from pathlib import Path


def configure_playwright_path() -> None:
    """When frozen, point Playwright at the Chromium bundled with the exe
    (PyInstaller: _internal/ms-playwright; Nuitka: <dist>/ms-playwright).

    Must run before anything imports playwright. A no-op from source, where
    Playwright uses its default %LOCALAPPDATA%/ms-playwright; an explicit
    PLAYWRIGHT_BROWSERS_PATH set by the user is left alone.
    """
    from reporting_suite.shell.paths import bundle_root, is_frozen
    if is_frozen():
        bundled = bundle_root() / "ms-playwright"
        if bundled.is_dir():
            os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(bundled))


configure_playwright_path()

from PySide6.QtCore import QObject, Signal, Slot  # noqa: E402  (after the browser path)


def _root() -> Path:
    from reporting_suite.shell.paths import bundle_root
    return bundle_root()


def ensure_apps_on_path() -> None:
    apps = _root() / "apps"
    if apps.is_dir() and str(apps) not in sys.path:
        sys.path.insert(0, str(apps))


class _SessionBridge(QObject):
    """broker.on_change fires on worker threads; this hops it to the GUI thread."""
    changed = Signal(str, bool)
    progressed = Signal(str, str, str)

    def __init__(self, window):
        super().__init__(window)
        self._w = window
        self.changed.connect(self._apply)
        self.progressed.connect(self._apply_progress)

    def notify(self, portal: str, signed_in: bool) -> None:   # any thread
        self.changed.emit(portal, bool(signed_in))

    def progress(self, portal: str, state: str, detail: str = "") -> None:   # any thread
        self.progressed.emit(portal, state, detail or "")

    @Slot(str, str, str)
    def _apply_progress(self, portal: str, state: str, detail: str) -> None:   # GUI thread
        try:
            self._w.home.signin_status(portal).set_state(state, detail)
        except KeyError:
            pass
        sec = self._w.settings.sections.get(portal)
        if sec is not None:
            sec.signin_status.set_state(state, detail)

    @Slot(str, bool)
    def _apply(self, portal: str, signed_in: bool) -> None:   # GUI thread
        try:
            self._w.home.set_signed_in(portal, signed_in)
        except KeyError:
            pass
        sec = self._w.settings.sections.get(portal)
        if sec is not None:
            sec.set_session(signed_in)


def mount_apps(window) -> None:
    """Tasks 10-13 mount each app's tab and its settings section here."""
    from reporting_suite.adapters import downloader, incident, rmx, wtr
    incident.mount(window, window.settings)
    rmx.mount(window, window.settings)
    wtr.mount(window, window.settings)
    downloader.mount(window, window.settings)


_log = logging.getLogger("reporting_suite")
from reporting_suite.shell.opener import OPENABLE_SUFFIXES  # noqa: E402,F401
_APP_MODULES = (("Incident Reports", "incident"), ("Resource Matrix", "rmx"),
                ("Weekly Time Ledger", "wtr"), ("Report Downloader", "downloader"))


class _HomeRefresher(QObject):
    """Runs the adapters' last_run() on a worker thread, then reads home_summary.json,
    the saved sign-ins and the view-last-report targets there too; results reach the
    Home tab through queued signals, so a slow or UNC path never stalls the UI."""
    result = Signal(str, str, object)
    summary = Signal(object)

    def __init__(self, window):
        super().__init__(window)
        self._w = window
        self._busy = False
        self._again = False
        self.result.connect(self._apply)
        self.summary.connect(self._apply_summary)

    def start(self) -> None:
        if self._busy:
            self._again = True              # re-run once the current pass ends
            return
        self._busy = True
        self._again = False
        threading.Thread(target=self._work, name="home-refresh", daemon=True).start()

    def _work(self) -> None:
        import importlib
        from reporting_suite.adapters._when import NEVER
        try:
            ran = {}
            for app, name in _APP_MODULES:
                try:
                    when, path = importlib.import_module(f"reporting_suite.adapters.{name}").last_run()
                except Exception:           # noqa: BLE001
                    when, path = NEVER
                ran[name] = (when, path) != NEVER
                self.result.emit(app, when, path)
            self.summary.emit(_read_home_facts(ran))
        finally:
            self._busy = False
        if self._again:
            self._again = False
            self.start()

    @Slot(str, str, object)
    def _apply(self, app: str, when: str, path) -> None:
        self._w.home.set_last_run(app, when, path)

    @Slot(object)
    def _apply_summary(self, facts) -> None:
        self._w.home.apply_summary(*facts)


def _read_home_facts(ran: dict | None = None) -> tuple[dict, dict, dict, dict]:
    """(home_summary, {portal: sign-in saved}, {app key: report targets},
    {app key: last_run() is not never}); worker thread only, never raises. `ran`
    comes from the last_run() calls the refresher already made, so no extra I/O."""
    from reporting_suite.shell import home_summary
    from reporting_suite.shell.report_links import last_reports
    summary = home_summary.read()
    creds = {}
    for portal in ("support", "reports"):
        try:
            from reporting_suite.settings.settings_tab import has_credentials
            creds[portal] = bool(has_credentials(portal))
        except Exception:                   # noqa: BLE001
            creds[portal] = False
    targets = {key: last_reports(key) for _app, key in _APP_MODULES}
    return summary, creds, targets, dict(ran or {})


def refresh_home(window) -> None:
    """Fill the Home cards from each adapter's last_run(), off the GUI thread."""
    r = getattr(window, "home_refresher", None)
    if r is None:
        r = window.home_refresher = _HomeRefresher(window)
    r.start()


def open_output(path: str) -> bool:
    """Open an existing folder or an .xlsx/.html/.pdf/.csv file (see shell.opener)."""
    from reporting_suite.shell import opener
    return opener.open_output(path)


def wire_shell(window) -> None:
    """Home cards, Help and About."""
    from reporting_suite.shell import help as help_mod
    from reporting_suite.shell.about import AboutDialog
    from reporting_suite.shell.quick_tips import QuickTipsDialog

    def on_tab(_i: int) -> None:
        if window.tabs.currentWidget() is window.home:
            refresh_home(window)
    window.tabs.currentChanged.connect(on_tab)
    window.home.open_output_requested.connect(open_output)

    def open_app(name: str) -> None:
        for i in range(window.tabs.count()):
            if window.tabs.tabText(i) == name:
                window.tabs.setCurrentIndex(i)
                return

    def open_guide() -> None:
        if help_mod.open_guide(window):
            window.home.mark_guide_opened()
    window.home.open_app_requested.connect(open_app)
    window.home.settings_requested.connect(window.show_settings)
    window.home.guide_requested.connect(open_guide)
    window.header.guide_action.triggered.connect(open_guide)
    window.header.tips_action.triggered.connect(
        lambda: QuickTipsDialog(window, open_guide).exec())
    window.header.about_action.triggered.connect(lambda: AboutDialog(window).exec())
    refresh_home(window)


def _request_sign_in(window, portal: str) -> None:
    from reporting_suite.settings.settings_tab import has_credentials
    if not has_credentials(portal):
        window.show_settings()
    window.settings.section(portal).test_sign_in()


def _route(window, load_error: str) -> None:
    from reporting_suite.settings.settings_tab import has_credentials
    if load_error or not (has_credentials("support") or has_credentials("reports")):
        window.show_settings()
        window.settings.show_welcome(load_error)
        _log.info("startup: opened on Settings with the welcome banner")
    else:
        _log.info("startup: opened on Home")


def build_window(show_splash: bool = True):
    """Build the window, broker and tabs. With the splash, show the window when it
    finishes; without it, route to the right tab and leave showing to the caller."""
    ensure_apps_on_path()
    from reporting_suite.auth import hooks, portals
    from reporting_suite.auth.broker import SessionBroker
    from reporting_suite.auth.code_prompt import GuiCodeProvider
    from reporting_suite.settings import store
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.shell.main_window import SuiteWindow

    splash = None
    if show_splash:
        from reporting_suite.shell.splash import AnimatedSplash
        splash = AnimatedSplash()
        holder: dict = {}

        def finished():
            w = holder.get("w")
            if w is not None:
                _route(w, holder.get("err", ""))
                w.show()
                w.raise_()
                w.activateWindow()
        splash.start(finished)

    cfg = store.load()                      # once: a corrupt file is set aside on first read
    load_error = cfg.get("_load_error", "")
    w = SuiteWindow()
    bridge_ref: dict = {}
    provider = GuiCodeProvider(
        w, progress=lambda s: bridge_ref["b"].progress("support", s, "") if "b" in bridge_ref else None)
    broker = SessionBroker({"support": portals.support_sign_in(provider)})
    def urls() -> dict:
        cfg_now = store.load()
        return {"support": cfg_now["support_url"], "reports": cfg_now["reports_url"]}
    hooks.install(broker, urls=urls)
    settings = SettingsTab(broker=broker, cfg=cfg)
    w.set_app_widget("Settings", settings)
    w.settings_placeholder = None
    w.settings, w.broker, w.code_provider = settings, broker, provider
    w.session_bridge = _SessionBridge(w)
    bridge_ref["b"] = w.session_bridge
    broker.on_change.append(w.session_bridge.notify)
    from reporting_suite.auth import progress as signin_progress
    signin_progress.on_progress.append(w.session_bridge.progress)   # broker and Reports sign-ins
    w.home.sign_in_requested.connect(lambda portal: _request_sign_in(w, portal))
    mount_apps(w)
    wire_shell(w)

    if splash is not None:
        w.splash = splash
        holder.update(w=w, err=load_error)
    else:
        _route(w, load_error)
    return w


def main() -> int:
    from reporting_suite.shell import app_icon
    app_icon.set_app_user_model_id()        # before the QApplication exists
    ensure_apps_on_path()
    from reporting_suite.security import logs
    logs.install()                          # %LOCALAPPDATA%\...\logs, passwords masked
    from PySide6.QtWidgets import QApplication
    from reporting_suite import PRODUCT_NAME
    from reporting_suite.auth import hooks
    from reporting_suite.shell import tamper, theme

    app = QApplication.instance() or QApplication(sys.argv)
    from reporting_suite.shell import gc_guard
    gc_guard.install(app)                   # cyclic GC only on the GUI thread
    app.setApplicationName(PRODUCT_NAME)
    app_icon.apply(app)

    if not tamper.check_or_quit(site="startup"):
        # Ruling R10: tamper.py queues the notice and calls QApplication.exit(3).
        return app.exec()

    theme.apply(app)
    app.aboutToQuit.connect(hooks.run_shutdown)
    tamper.install_quit_guard(app)          # recheck workers abandon cleanly on quit
    window = build_window(show_splash=True)
    app._reporting_suite_window = window          # keep it alive for the event loop
    # Frozen builds only: a periodic timer and a one-shot background re-check
    # (both no-ops from source, where the manifest is None).
    tamper.start_periodic_checks(window)
    tamper.start_background_recheck(window)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
