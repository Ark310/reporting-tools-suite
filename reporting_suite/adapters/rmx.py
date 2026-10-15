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
    lab.setProperty("pii", True)  # blurred in user-guide screenshots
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


def last_run() -> tuple[str, str | None]:
    """The period last looked at, with the data folder; never raises.

    rmx records no refresh time, only the window last viewed. With no window
    recorded the answer is "—" and the data folder."""
    from reporting_suite.adapters._when import NEVER
    try:
        import json
        from pathlib import Path

        from rmx.store import settings as st
        path = st.settings_path()
        if not path.is_file():
            return NEVER
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return NEVER
        cfg = st.load()
        folder = cfg.resolved_data_folder()
        shown = str(folder) if Path(folder).is_dir() else None
        if cfg.last_start and cfg.last_end:
            return (f"{cfg.last_start} to {cfg.last_end}", shown)
        return ("—", shown)
    except Exception:                       # noqa: BLE001
        return NEVER
