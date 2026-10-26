"""Home's getting-started checklist.

The flags come from facts the suite already has: a saved sign-in (settings_tab.
has_credentials), a run (any "when" in home_summary.json, or an adapter's last_run()
that is not "never", so a run made before the suite recorded summaries still counts,
and "Ran X" never contradicts the card's "Last run") and the user guide
having been opened (set by help.open_guide). Nothing here reads files; the Home
refresher works the flags out off the GUI thread and hands them to set_flags().
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

from reporting_suite.shell.theme import PALETTE

ITEMS = [
    ("support", "Support portal sign-in saved", "Set up"),
    ("reports", "Reports portal sign-in saved", "Set up"),
    ("incident", "Ran Incident Reports", "Open"),
    ("rmx", "Ran Resource Matrix", "Open"),
    ("wtr", "Ran Weekly Time Ledger", "Open"),
    ("downloader", "Ran Report Downloader", "Open"),
    ("guide", "Opened the user guide", "Read"),
]
HIDE = "Hide checklist"
TITLE = "Getting started"
ALL_DONE = "All set. You can hide this checklist."


def flags_from(summary: dict, creds: dict, ran: dict | None = None) -> dict[str, bool]:
    """The checklist state from home_summary.read(), {portal: has_credentials} and
    {app key: last_run() is not "never"}."""
    summary = summary if isinstance(summary, dict) else {}
    ran = ran or {}
    out = {"support": bool(creds.get("support")), "reports": bool(creds.get("reports"))}
    for key in ("incident", "rmx", "wtr", "downloader"):
        section = summary.get(key)
        out[key] = bool(ran.get(key)) or (isinstance(section, dict) and bool(section.get("when")))
    marks = summary.get("_checklist")
    out["guide"] = isinstance(marks, dict) and bool(marks.get("guide_opened"))
    return out


def is_hidden(summary: dict) -> bool:
    marks = summary.get("_checklist") if isinstance(summary, dict) else None
    return isinstance(marks, dict) and bool(marks.get("hidden"))


class _Tick(QWidget):
    """A green disc with a check mark when done; an empty ring when not."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(20, 20)
        self._done = False

    def set_done(self, done: bool) -> None:
        self._done = done
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1.5, 1.5, 17, 17)
        if self._done:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(PALETTE["ok"]))
            p.drawEllipse(r)
            pen = QPen(QColor("#ffffff"), 2.2)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            path = QPainterPath()
            path.moveTo(6, 10.5)
            path.lineTo(9, 13.5)
            path.lineTo(14.5, 7.5)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        else:
            p.setPen(QPen(QColor("#b7bfd6"), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r)


class _Bar(QWidget):
    """A thin rounded progress track."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(6)
        self._frac = 0.0

    def set_fraction(self, frac: float) -> None:
        self._frac = max(0.0, min(1.0, frac))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(PALETTE["header"]))
        p.drawRoundedRect(QRectF(0, 0, self.width(), 6), 3, 3)
        if self._frac > 0:
            p.setBrush(QColor(PALETTE["ok"] if self._frac >= 1 else PALETTE["brand"]))
            p.drawRoundedRect(QRectF(0, 0, max(6.0, self.width() * self._frac), 6), 3, 3)


class Checklist(QFrame):
    hide_requested = Signal()
    action_requested = Signal(str)          # an ITEMS key

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("card", True)
        self.setObjectName("checklist")
        self._flags: dict[str, bool] = {k: False for k, _t, _a in ITEMS}
        self._ticks: dict[str, _Tick] = {}
        self._texts: dict[str, QLabel] = {}
        self._actions: dict[str, QPushButton] = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 18)
        lay.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(10)
        title = QLabel(TITLE)
        title.setStyleSheet(f"font-weight: 600; font-size: 12pt; color: {PALETTE['brand_deep']};")
        self.count_label = QLabel()
        self.count_label.setProperty("pill", True)
        self.hide_button = QPushButton(HIDE)
        self.hide_button.setProperty("link", True)
        self.hide_button.setCursor(Qt.PointingHandCursor)
        self.hide_button.clicked.connect(self.hide_requested.emit)
        top.addWidget(title)
        top.addWidget(self.count_label)
        top.addStretch(1)
        top.addWidget(self.hide_button)
        lay.addLayout(top)

        self.bar = _Bar()
        lay.addWidget(self.bar)
        self.note = QLabel()
        self.note.setStyleSheet(f"color: {PALETTE['muted']}; font-size: 9pt;")
        lay.addWidget(self.note)

        grid = QGridLayout()
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(6)
        rows = (len(ITEMS) + 1) // 2
        for i, (key, text, action) in enumerate(ITEMS):
            tick = _Tick()
            lab = QLabel(text)
            btn = QPushButton(action)
            btn.setProperty("link", True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self.action_requested.emit(k))
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(tick)
            row.addWidget(lab)
            row.addWidget(btn)
            row.addStretch(1)
            grid.addLayout(row, i % rows, i // rows)
            self._ticks[key], self._texts[key], self._actions[key] = tick, lab, btn
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        self._render()

    def set_flags(self, flags: dict) -> None:
        for key in self._flags:
            self._flags[key] = bool(flags.get(key))
        self._render()

    def mark(self, key: str) -> None:
        self._flags[key] = True
        self._render()

    def is_done(self, key: str) -> bool:
        return self._flags[key]

    def done_count(self) -> int:
        return sum(self._flags.values())

    def _render(self) -> None:
        done, total = self.done_count(), len(self._flags)
        self.count_label.setText(f"{done} of {total} done")
        self.bar.set_fraction(done / total if total else 0)
        self.note.setText(ALL_DONE if done == total else
                          "A few first steps. Each one ticks itself off as you go.")
        for key, flag in self._flags.items():
            self._ticks[key].set_done(flag)
            self._texts[key].setStyleSheet(
                f"color: {PALETTE['muted']};" if flag else f"color: {PALETTE['text']};")
            self._actions[key].setVisible(not flag)
