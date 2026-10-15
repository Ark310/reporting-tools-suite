"""Mounts the Incident Report Scraper as the suite's "Incident Reports" tab.

Two sub-tabs: "Run & report" is the app's own window embedded as a child widget
(scope, run buttons, live log, last-report bar), and "Weights & settings" is its
settings form as a page. Sign-in is the suite's shared Support-portal session;
when none is set up, the run page's message links to the suite's Settings tab.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QTabWidget, QWidget

TAB = "Incident Reports"
RUN_TAB = "Run & report"
SETTINGS_TAB = "Weights & settings"


def _label(name: str) -> str:
    return name.replace("&", "&&")          # a bare & is a mnemonic in a tab label


def _settings_widget() -> QWidget:
    from reporting_suite.shell.theme import PALETTE
    from incident_scraper import appconfig
    lab = QLabel("Signs in with the Support portal sign-in above. Weights, workers and the "
                 f"output folder are on the tab's “{SETTINGS_TAB}” page and kept in "
                 f"{appconfig.config_path()}.")
    lab.setWordWrap(True)
    lab.setProperty("pii", True)  # blurred in user-guide screenshots
    lab.setStyleSheet(f"color: {PALETTE['muted']};")
    return lab


def mount(window, settings_tab) -> QWidget:
    from incident_scraper import appconfig
    from incident_scraper.gui.main_window import MainWindow
    from incident_scraper.gui.settings_dialog import SettingsPage

    inner = MainWindow(embedded=True)
    inner.setWindowFlags(Qt.Widget)
    page = SettingsPage(appconfig.load())

    tabs = QTabWidget()
    tabs.addTab(inner, _label(RUN_TAB))
    tabs.addTab(page, _label(SETTINGS_TAB))

    inner.show_settings_page = lambda: tabs.setCurrentWidget(page)
    inner.suite_show_settings = window.show_settings
    page.saved.connect(lambda _vals: inner.reload_settings())

    def on_suite_tab(_index: int) -> None:
        # The sign-in may have been set up in Settings since this tab was built.
        if window.tabs.currentWidget() is tabs:
            inner.refresh_creds_status()
    window.tabs.currentChanged.connect(on_suite_tab)

    # Standalone, the window refused to close mid-run; the suite keeps that rule.
    from reporting_suite.auth import hooks
    from incident_scraper.gui.main_window import RUN_IN_PROGRESS
    hooks.on_close_request(lambda: RUN_IN_PROGRESS if inner._thread is not None else None)

    window.set_app_widget(TAB, tabs)
    settings_tab.add_app_section(TAB, _settings_widget())
    tabs.run_page, tabs.settings_page = inner, page
    return tabs


def last_run() -> tuple[str, str | None]:
    """(when, output folder) from the report already on disk; never raises."""
    from reporting_suite.adapters._when import NEVER
    try:
        from incident_scraper import appconfig
        from incident_scraper.gui.lastreport import read_last_report
        info = read_last_report(appconfig.load()["output_dir"])
        if not info:
            return NEVER
        return (info["label"], info["dir"])
    except Exception:                       # noqa: BLE001 - a card must never break the shell
        return NEVER
