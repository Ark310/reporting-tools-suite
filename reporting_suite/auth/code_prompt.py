"""The one 2FA code prompt every portal sign-in shares.

Sign-in runs Playwright on its own thread, so the code provider is called from a
worker. It hands the question to the GUI thread through a queued signal and waits
on a threading.Event (at most WAIT_SECONDS). Called on the GUI thread itself, it
shows the dialog directly instead of waiting on itself.
"""
from __future__ import annotations

import itertools
import threading
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, QRegularExpression, Qt, QThread, Signal, Slot
from PySide6.QtGui import QFont, QPixmap, QRegularExpressionValidator
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout)

from reporting_suite.shell.theme import PALETTE

WAIT_SECONDS = 300
ERROR_RED = "#c0392b"
LOGO_PATH = Path(__file__).resolve().parents[1] / "assets" / "Contoso-logo.png"


class CodeDialog(QDialog):
    def __init__(self, attempt: int = 1, reason: str = "", parent=None):
        super().__init__(parent)
        from reporting_suite import PRODUCT_NAME
        self.setWindowTitle(PRODUCT_NAME)
        self.setModal(True)
        self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 22)
        lay.setSpacing(10)

        logo = QLabel()
        pm = QPixmap(str(LOGO_PATH))
        if not pm.isNull():
            logo.setPixmap(pm.scaledToHeight(34, Qt.SmoothTransformation))
        logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)

        self.heading = QLabel("Two-factor verification")
        self.heading.setAlignment(Qt.AlignCenter)
        self.heading.setStyleSheet(
            f"font-size: 14pt; font-weight: 600; color: {PALETTE['brand_deep']};")
        self.prompt = QLabel("Enter the 6-digit code from your authenticator app.")
        self.prompt.setAlignment(Qt.AlignCenter)
        self.prompt.setWordWrap(True)
        self.prompt.setStyleSheet(f"color: {PALETTE['muted']};")
        lay.addWidget(self.heading)
        lay.addWidget(self.prompt)

        self.code = QLineEdit()
        self.code.setValidator(QRegularExpressionValidator(QRegularExpression(r"\d{6}"), self.code))
        self.code.setMaxLength(6)
        self.code.setAlignment(Qt.AlignCenter)
        self.code.setPlaceholderText("000000")
        f = QFont("Consolas", 18)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 6)
        self.code.setFont(f)
        self.code.setMinimumHeight(48)
        self.code.setStyleSheet("QLineEdit { font-family: Consolas; font-size: 18pt; }")
        lay.addSpacing(4)
        lay.addWidget(self.code)

        self.reason = QLabel(reason or "That code was not accepted. Try the newest one.")
        self.reason.setWordWrap(True)
        self.reason.setAlignment(Qt.AlignCenter)
        self.reason.setStyleSheet(f"color: {ERROR_RED}; font-weight: 600;")
        lay.addWidget(self.reason)
        self.reason.setVisible(attempt > 1)

        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setProperty("secondary", True)
        self.verify_button = QPushButton("Verify")
        self.verify_button.setDefault(True)
        self.verify_button.setEnabled(False)
        for b in (self.cancel_button, self.verify_button):
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumWidth(96)
            row.addWidget(b)
        lay.addSpacing(6)
        lay.addLayout(row)

        self.cancel_button.clicked.connect(self.reject)
        self.verify_button.clicked.connect(self._verify)
        self.code.textChanged.connect(
            lambda t: self.verify_button.setEnabled(self.code.hasAcceptableInput()))
        self.code.setFocus()

    def _verify(self):
        if self.code.hasAcceptableInput():
            self.accept()

    def value(self) -> str:
        return self.code.text() if self.code.hasAcceptableInput() else ""


class _Request:
    __slots__ = ("id", "attempt", "reason", "event", "answer", "dialog")

    def __init__(self, rid, attempt, reason):
        self.id, self.attempt, self.reason = rid, attempt, reason
        self.event = threading.Event()
        self.answer: Optional[str] = None
        self.dialog: Optional[CodeDialog] = None


class GuiCodeProvider(QObject):
    """Callable code provider; create it on the GUI thread, call it from anywhere."""

    _ask = Signal(object)
    _abandon = Signal(object)

    def __init__(self, parent=None, *, auto_answer: Callable[[int, str], Optional[str]] | None = None,
                 show: bool = True, progress: Callable[[str], None] | None = None):
        super().__init__(parent)
        self._progress = progress           # ("waiting_code" | "code_submitted")
        self._auto = auto_answer            # tests only
        self._show = show                   # tests only
        self._ids = itertools.count(1)
        self._ask.connect(self._on_ask, Qt.QueuedConnection)
        self._abandon.connect(self._on_abandon, Qt.QueuedConnection)

    def _report(self, state: str) -> None:
        if self._progress is not None:
            try:
                self._progress(state)
            except Exception:               # noqa: BLE001 - progress never breaks a sign-in
                pass

    def __call__(self, attempt: int, reason: str = "") -> Optional[str]:
        answer = self._ask_code(attempt, reason)
        if answer:
            self._report("code_submitted")
        return answer

    def _ask_code(self, attempt: int, reason: str) -> Optional[str]:
        req = _Request(next(self._ids), attempt, reason or "")
        self._report("waiting_code")
        if QThread.currentThread() is self.thread():
            return self._answer_now(req)
        self._ask.emit(req)
        if not req.event.wait(WAIT_SECONDS):
            req.event.set()                 # a late answer is ignored
            self._abandon.emit(req)         # close a dialog nobody will read
            return None
        return req.answer or None

    # -- GUI thread -----------------------------------------------------
    def _answer_now(self, req: _Request) -> Optional[str]:
        if self._auto is not None:
            return self._auto(req.attempt, req.reason) or None
        if not self._show:
            return None
        dlg = CodeDialog(req.attempt, req.reason, QApplication.activeWindow())
        return (dlg.value() or None) if dlg.exec() == QDialog.Accepted else None

    @Slot(object)
    def _on_ask(self, req: _Request) -> None:
        if req.event.is_set():
            return
        if self._auto is not None or not self._show:
            req.answer = self._answer_now(req)
            req.event.set()
            return
        dlg = CodeDialog(req.attempt, req.reason, QApplication.activeWindow())
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        req.dialog = dlg

        def done(result):
            if not req.event.is_set():
                req.answer = dlg.value() if result == QDialog.Accepted else None
                req.event.set()
            req.dialog = None

        dlg.finished.connect(done)
        dlg.open()
        dlg.raise_()
        dlg.activateWindow()

    @Slot(object)
    def _on_abandon(self, req: _Request) -> None:
        if req.dialog is not None:
            req.dialog.reject()
