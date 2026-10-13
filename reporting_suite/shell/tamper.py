"""Reacts to a failed credit check: notice, then exit (once)."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from reporting_suite import credit

TITLE = "Contoso Reporting Tools Suite"
MESSAGE = ("This copy of the Contoso Reporting Tools Suite has been modified "
           "and cannot run.")

_tampered = False
_verified = False


def _reset() -> None:
    """Clear the latch and the success cache (tests only)."""
    global _tampered, _verified
    _tampered = _verified = False


def _notify(parent) -> None:
    QMessageBox.critical(parent, TITLE, MESSAGE)
    QApplication.exit(3)


def check_or_quit(parent=None) -> bool:
    """True if the credit line is intact; otherwise show a notice, exit, return False."""
    global _tampered, _verified
    if _tampered:
        return False
    if _verified:
        return True
    try:
        credit.verify()
    except credit.TamperError:
        _tampered = True
        QTimer.singleShot(0, lambda: _notify(parent))
        return False
    _verified = True
    return True
