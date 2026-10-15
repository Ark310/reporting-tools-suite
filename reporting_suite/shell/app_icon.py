"""Contoso logo for the taskbar, tray and every top-level window.

Qt top-level windows and dialogs inherit QApplication.windowIcon(), so setting it
once covers the SuiteWindow, splash, CodeDialog and AboutDialog.
"""
from __future__ import annotations

import sys
from pathlib import Path

APP_USER_MODEL_ID = "Contoso.ReportingToolsSuite.2"
ICON_PATH = Path(__file__).resolve().parents[1] / "assets" / "suite.ico"   # also under _MEIPASS when frozen


def set_app_user_model_id() -> None:
    """Stop Windows grouping the app under python/pythonw. Never raises."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:       # noqa: BLE001
        pass


def apply(app) -> None:
    from PySide6.QtGui import QIcon
    if ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(ICON_PATH)))
