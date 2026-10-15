"""Mounts Report Downloader as the suite's "Report Downloader" tab.

The panel owns every widget; this places its three pages in sub-tabs, adds the
app's note to Settings, and registers the shutdown hook that disconnects the
shared Reports-portal session when the suite closes.
"""
from __future__ import annotations

import tempfile
import threading
from pathlib import Path

from PySide6.QtWidgets import QLabel, QTabWidget, QWidget

TAB = "Report Downloader"
SHUTDOWN_TIMEOUT_S = 30


def _settings_widget() -> QWidget:
    from report_downloader import config as cfg_mod
    from reporting_suite.shell.theme import PALETTE
    folder = cfg_mod.default_config_path().parent
    lab = QLabel("Signs in with the Reports portal sign-in above. Save folders and the client "
                 f"list are kept on this PC in {folder}, as before.")
    lab.setWordWrap(True)
    lab.setProperty("pii", True)  # blurred in user-guide screenshots
    lab.setStyleSheet(f"color: {PALETTE['muted']};")
    return lab


def _disconnect_now() -> None:
    from reporting_suite.auth import hooks
    from reporting_suite.auth import state as auth_state
    from reporting_suite.settings import store
    from reporting_suite.settings.url_policy import check
    from report_downloader.automation import browser

    try:
        state = hooks.state_for("reports")
    except RuntimeError:
        return
    if not state:
        return
    url = check("reports", store.load()["reports_url"])
    with tempfile.TemporaryDirectory(prefix="suite-rd-bye-") as tmp:
        with browser.launch(headless=True, downloads_dir=Path(tmp)) as (_browser, context, page):
            auth_state.apply_sync(context, state)
            page.goto(url, wait_until="load")
            try:
                page.wait_for_load_state("networkidle", timeout=10_000)
            except Exception:       # noqa: BLE001 - as PlaywrightAutomation.goto
                pass
            browser.disconnect(page)


def _disconnect_reports() -> None:
    """Shutdown hook: end the shared Reports-portal session the way the old app
    did after every run (click Disconnect). Runs on its own thread, bounded,
    so a hung browser cannot hold the suite open."""
    def run():
        try:
            _disconnect_now()
        except Exception:           # noqa: BLE001 - best effort at exit, as worker.py's disconnect
            pass

    t = threading.Thread(target=run, name="rd-disconnect", daemon=True)
    t.start()
    t.join(SHUTDOWN_TIMEOUT_S)


def mount(window, settings_tab) -> QWidget:
    from reporting_suite.auth import hooks
    from report_downloader.qt.panel import DownloaderPanel

    panel = DownloaderPanel(on_open_settings=window.show_settings)
    tabs = QTabWidget()
    tabs.setObjectName("rdTabs")
    tabs.addTab(panel.run_page, "Run")
    tabs.addTab(panel.clients_page, "Clients")
    tabs.addTab(panel.folders_page, "Save folders")
    # The panel holds the state (event queue, poll timer, worker thread); it is
    # kept alive as a hidden child of the tab widget.
    panel.setParent(tabs)
    panel.hide()
    tabs.panel = panel
    window.set_app_widget(TAB, tabs)
    settings_tab.add_app_section(TAB, _settings_widget())
    hooks.on_shutdown(_disconnect_reports)
    return tabs


def last_run() -> tuple[str, str | None]:
    """(when, billing folder), from the folder's own mtime; never raises, never writes.

    Reads config.json directly (not config.load(), which sets a corrupt file aside
    and decrypts the password) and does no directory scan, so a OneDrive or UNC
    folder costs one stat."""
    from reporting_suite.adapters._when import NEVER, stamp
    try:
        import json
        from datetime import datetime
        from pathlib import Path

        from report_downloader import config as cfg_mod
        raw = json.loads(cfg_mod.default_config_path().read_text(encoding="utf-8"))
        folder = raw.get("output_folder_billing") if isinstance(raw, dict) else None
        if not folder or not isinstance(folder, str) or not Path(folder).is_dir():
            return NEVER
        mtime = Path(folder).stat().st_mtime
        return (stamp(datetime.fromtimestamp(mtime).isoformat(timespec="seconds")), folder)
    except Exception:                       # noqa: BLE001
        return NEVER
