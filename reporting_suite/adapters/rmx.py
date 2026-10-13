"""Mounts the Resource Matrix as the suite's "Resource Matrix" tab.

The app's own window is embedded as a child widget. Its Matrix and Roster tabs
(and the drill-down tabs it opens) stay inside it as sub-tabs. Sign-in is the
suite's shared Support-portal session; when none is set up, the app's refresh
routes to Settings through `inner.suite_show_settings`.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QWidget

TAB = "Resource Matrix"


def _settings_widget(inner) -> QWidget:
    from reporting_suite.shell.theme import PALETTE
    from rmx.store.settings import app_dir
    lab = QLabel("Signs in with the Support portal sign-in above. Portal exports are kept in "
                 f"{inner.settings.resolved_data_folder()}; the roster and its settings in "
                 f"{app_dir()}.")
    lab.setWordWrap(True)
    lab.setStyleSheet(f"color: {PALETTE['muted']};")
    return lab


def mount(window, settings_tab) -> QWidget:
    from rmx.gui.main_window import MainWindow

    inner = MainWindow(splash=None, embedded=True)
    inner.setWindowFlags(Qt.Widget)
    inner.suite_show_settings = window.show_settings
    window.set_app_widget(TAB, inner)
    settings_tab.add_app_section(TAB, _settings_widget(inner))
    return inner
