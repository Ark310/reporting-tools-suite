"""Mounts Report Downloader as the suite's "Report Downloader" tab.

The panel owns every widget. This module places its three pages in sub-tabs and
puts a second "Save folders" page (the same FoldersPage class) in Settings. Both
pages are bound to one shared settings model, so a save in either shows in the
other. It also registers the shutdown hook that disconnects the shared
Reports-portal session when the suite closes.
"""
from __future__ import annotations

import tempfile
import threading
from pathlib import Path

from PySide6.QtWidgets import QTabWidget, QWidget

TAB = "Report Downloader"
SHUTDOWN_TIMEOUT_S = 30


def _settings_widget(model) -> QWidget:
    """The Settings tab's view: a second FoldersPage, with its own Save button."""
    from PySide6.QtWidgets import QVBoxLayout
    from reporting_suite.settings.app_section import note, unnest_scrolls
    from report_downloader.qt.panel import FoldersPage

    page = FoldersPage(save_button=True)
    page.reload(model.load())
    page.persist = model.save
    model.bind(page, lambda: page.reload(model.load()))
    host = QWidget()
    lay = QVBoxLayout(host)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(note("The same save folders as the tab's “Save folders” page; saving here "
                       "updates it too. The tab saves them when a run starts."))
    lay.addWidget(unnest_scrolls(page))
    host.page = page
    return host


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

    from reporting_suite.settings.app_models import model_for
    model = model_for("downloader")

    panel = DownloaderPanel(on_open_settings=window.show_settings)
    panel.persist_folders = model.save
    model.bind(panel.folders_page, lambda: panel.folders_page.reload(model.load()))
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
    view = _settings_widget(model)
    settings_tab.add_app_section(TAB, view)
    tabs.settings_view = view.page
    hooks.on_shutdown(_disconnect_reports)
    _attach_links(window, panel)
    _observe_summary(panel)
    return tabs


def _observe_summary(panel) -> None:
    """Home's key numbers: how many client reports the last run finished and how
    many failed, from the SummaryEvent the worker posts at the end of a run (the
    same event that tells the panel the run is done). Observed by wrapping put() on
    the panel's event queue, so it is recorded on the worker thread. No
    report_downloader code changes."""
    from report_downloader.events import SummaryEvent
    q = panel.events
    put = q.put
    if getattr(put, "_suite_wrapped", False):
        return

    def put_and_record(item, *args, **kwargs):
        put(item, *args, **kwargs)
        if isinstance(item, SummaryEvent):
            try:
                from datetime import datetime

                from reporting_suite.shell import home_summary
                home_summary.update("downloader", done=len(item.successes),
                                    failed=len(item.failures),
                                    when=datetime.now().isoformat(timespec="seconds"))
            except Exception:               # noqa: BLE001
                pass
    put_and_record._suite_wrapped = True
    q.put = put_and_record


def _attach_links(window, panel) -> None:
    """"Open reports folder": the parent folder the panel shows, else the common
    parent of the four save folders in the saved config."""
    from reporting_suite.shell.report_links import LABELS, ReportLinks, last_reports

    def targets() -> dict:
        typed = panel.output_parent_edit.text().strip()
        return {"Open reports folder": typed or last_reports("downloader")["Open reports folder"]}
    links = ReportLinks(LABELS["downloader"], provider=targets)
    panel.report_links = links
    if hasattr(window, "attach_report_links"):
        window.attach_report_links(TAB, links)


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
