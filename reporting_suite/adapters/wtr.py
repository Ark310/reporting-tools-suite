"""Mounts the Weekly Time Ledger as the suite's "Weekly Time Ledger" tab.

WTR's own window is embedded as a child widget, menu bar and all. Its Rules and
Email panes are already tabs inside that window, so they stay there as sub-tabs;
Settings only gets a short note on where sign-in and WTR's settings live.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QWidget

TAB = "Weekly Time Ledger"


def _settings_widget() -> QWidget:
    from reporting_suite.shell.theme import PALETTE
    from wtr.store import config
    lab = QLabel("Signs in with the Support portal sign-in above. Rules, email recipients and "
                 f"the roster are kept on this PC in {config.config_path().parent}, as before.")
    lab.setWordWrap(True)
    lab.setStyleSheet(f"color: {PALETTE['muted']};")
    return lab


def mount(window, settings_tab) -> QWidget:
    from reporting_suite.auth import hooks
    from wtr.gui.main_window import MainWindow

    inner = MainWindow(embedded=True)
    inner.setWindowFlags(Qt.Widget)
    window.set_app_widget(TAB, inner)
    settings_tab.add_app_section(TAB, _settings_widget())

    def save_pending_roster() -> None:
        # Standalone, closing the window saved pending roster edits
        # (MainWindow.closeEvent). Embedded, the window is never closed on its
        # own, so the suite's shutdown closes it to run the same save.
        inner.close()

    hooks.on_shutdown(save_pending_roster)
    return inner
