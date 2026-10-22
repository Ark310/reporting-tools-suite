"""Sign-in progress indicator: a small spinner plus one line of text.

One widget per place that shows it (Settings section, Home card). Drive it with
set_state(); it hides itself when idle. Self-contained so any layout can host it.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from reporting_suite.shell.theme import PALETTE

ERROR_RED = "#c0392b"
HIDE_MS = 3000
SPINNING = ("signing_in", "waiting_code", "code_submitted")
TITLES = {"support": "Support", "reports": "Reports"}


class Spinner(QWidget):
    """A 16 px rotating arc in the brand colour (QTimer-driven, ~60 fps)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(16, 16)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    @property
    def running(self) -> bool:
        return self._timer.isActive()

    def start(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._angle = (self._angle + 6) % 360
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(2, 2, 12, 12)
        track = QColor(PALETTE["brand"])
        track.setAlpha(40)
        p.setPen(QPen(track, 2.0))
        p.drawEllipse(rect)
        pen = QPen(QColor(PALETTE["brand"]), 2.0)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, int(-self._angle * 16), -100 * 16)   # clockwise 100 degree arc


class SignInStatus(QWidget):
    def __init__(self, portal: str = "support", parent=None):
        super().__init__(parent)
        self.portal = portal
        self.state = ""
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.spinner = Spinner(self)
        self.label = QLabel()
        self.label.setWordWrap(True)
        lay.addWidget(self.spinner, 0, Qt.AlignVCenter)
        lay.addWidget(self.label, 1, Qt.AlignVCenter)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(HIDE_MS)
        self._hide_timer.timeout.connect(self._go_idle)
        self._go_idle()

    def text(self) -> str:
        return self.label.text()

    def _go_idle(self) -> None:
        self._hide_timer.stop()
        self.spinner.stop()
        self.state = ""
        self.label.clear()
        self.hide()

    def set_state(self, state: str, detail: str = "") -> None:
        title = TITLES.get(self.portal, self.portal.title())
        texts = {
            "signing_in": f"Signing in to {title} portal…",
            "waiting_code": "Waiting for your 2-factor code…",
            "code_submitted": "Checking your code…",
            "signed_in": "Signed in ✓",
            "failed": f"Sign-in failed: {detail}" if detail else "Sign-in failed",
            "cancelled": "Sign-in cancelled",
        }
        if state not in texts:
            self._go_idle()
            return
        self._hide_timer.stop()
        self.state = state
        color = {"signed_in": PALETTE["ok"], "failed": ERROR_RED}.get(state, PALETTE["muted"])
        weight = "600" if state in ("signed_in", "failed") else "400"
        self.label.setStyleSheet(f"color: {color}; font-weight: {weight};")
        self.label.setText(texts[state])
        if state in SPINNING:
            self.spinner.show()
            self.spinner.start()
        else:
            self.spinner.stop()
            self.spinner.hide()
        self.show()
        if state in ("signed_in", "cancelled"):
            self._hide_timer.start()
