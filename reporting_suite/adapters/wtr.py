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
    lab.setProperty("pii", True)  # blurred in user-guide screenshots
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


def last_run() -> tuple[str, str | None]:
    """(when, output folder); never raises, never writes.

    The snapshot is rewritten after every run, so its mtime is the run time; it is
    not decompressed (only its gzip magic is checked). Settings are read with _load_stored (config.load() would also
    read the suite's settings store)."""
    from reporting_suite.adapters._when import NEVER, stamp
    try:
        from datetime import datetime
        from pathlib import Path

        from wtr.store import config, last_run as snapshot
        snap = snapshot.cache_path()
        if not snap.is_file():
            return NEVER
        with snap.open("rb") as fh:         # cheap sanity check: gzip magic only
            if fh.read(2) != bytes([0x1F, 0x8B]):
                return NEVER
        when = stamp(datetime.fromtimestamp(snap.stat().st_mtime).isoformat(timespec="seconds"))
        root = config._load_stored().get("output_root") or config.default_output_root()
        return (when, str(root) if Path(str(root)).is_dir() else None)
    except Exception:                       # noqa: BLE001
        return NEVER
