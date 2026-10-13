"""Entry point: python -m reporting_suite.

Startup order: apps/ on sys.path, credit check, theme, splash; the window, the
session broker and the app tabs are built while the splash plays; the window is
shown when the splash finishes (on Settings with a welcome banner when this PC
has no sign-in yet).
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot


def _root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[1]


def ensure_apps_on_path() -> None:
    apps = _root() / "apps"
    if apps.is_dir() and str(apps) not in sys.path:
        sys.path.insert(0, str(apps))


class _SessionBridge(QObject):
    """broker.on_change fires on worker threads; this hops it to the GUI thread."""
    changed = Signal(str, bool)

    def __init__(self, window):
        super().__init__(window)
        self._w = window
        self.changed.connect(self._apply)

    def notify(self, portal: str, signed_in: bool) -> None:   # any thread
        self.changed.emit(portal, bool(signed_in))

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


def refresh_home(window) -> None:
    """Fill the Home cards from each adapter's last_run() (tiny file reads)."""
    from reporting_suite.adapters import downloader, incident, rmx, wtr
    for app, mod in (("Incident Reports", incident), ("Resource Matrix", rmx),
                     ("Weekly Time Ledger", wtr), ("Report Downloader", downloader)):
        try:
            when, path = mod.last_run()
        except Exception:                   # noqa: BLE001
            when, path = "never", None
        window.home.set_last_run(app, when, path)


def open_output(path: str) -> bool:
    """Open a folder or file in the shell; nothing happens for a path that is gone."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    if not path or not Path(path).exists():
        return False
    return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(path)))


def wire_shell(window) -> None:
    """Home cards, Help and About."""
    from reporting_suite.shell import help as help_mod
    from reporting_suite.shell.about import AboutDialog

    def on_tab(_i: int) -> None:
        if window.tabs.currentWidget() is window.home:
            refresh_home(window)
    window.tabs.currentChanged.connect(on_tab)
    window.home.open_output_requested.connect(open_output)
    window.help_button.clicked.connect(lambda: help_mod.open_guide(window))
    window.about_button.clicked.connect(lambda: AboutDialog(window).exec())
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
    provider = GuiCodeProvider(w)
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
    broker.on_change.append(w.session_bridge.notify)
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
    ensure_apps_on_path()
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from reporting_suite import PRODUCT_NAME
    from reporting_suite.auth import hooks
    from reporting_suite.shell import tamper, theme

    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Contoso.ReportingToolsSuite")
    except Exception:
        pass
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(PRODUCT_NAME)
    icon = Path(__file__).resolve().parent / "assets" / "suite.ico"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))

    if not tamper.check_or_quit():
        # Ruling R10: tamper.py queues the notice and calls QApplication.exit(3).
        return app.exec()

    theme.apply(app)
    app.aboutToQuit.connect(hooks.run_shutdown)
    window = build_window(show_splash=True)
    app._reporting_suite_window = window          # keep it alive for the event loop
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
