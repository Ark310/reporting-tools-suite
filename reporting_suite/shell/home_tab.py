"""Home tab: portal status cards, app cards and a static portal diagram."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from reporting_suite.shell.signin_status import SignInStatus
from reporting_suite.shell.theme import PALETTE

PORTALS = {"support": "Support portal", "reports": "Reports portal"}
APPS = [
    ("Incident Reports", "Collects every incident report from the Support portal and builds an Excel workbook and an interactive HTML dashboard."),
    ("Resource Matrix", "Shows monthly capacity, utilisation and sprint load for each department and person, using Support portal reports, holidays and leave."),
    ("Weekly Time Ledger", "Builds the weekly General Report of staff hours as Excel and PDF, and can email it through Outlook."),
    ("Report Downloader", "Runs the saved client reports (Total Effort and Momentum) on the Reports portal for each client, saves the PDF and Excel files, and builds the Litware billing CSV."),
]


def _card() -> QFrame:
    f = QFrame()
    f.setProperty("card", True)
    return f


class _Dot(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(12, 12)
        self._on = False

    def set_on(self, on: bool):
        self._on = on
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(PALETTE["ok"] if self._on else "#b0b6c3"))
        p.drawEllipse(1, 1, 10, 10)


class PortalDiagram(QWidget):
    """Which apps talk to which portal, drawn with QPainter."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(640, 216)

    @staticmethod
    def _box(p, rect, text, fill, fg):
        path = QPainterPath()
        path.addRoundedRect(rect, 10, 10)
        p.setPen(QPen(QColor(PALETTE["border"]), 1))
        p.setBrush(QColor(fill))
        p.drawPath(path)
        f = QFont("Segoe UI", 10)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(fg))
        p.drawText(rect, Qt.AlignCenter | Qt.TextWordWrap, text)

    @staticmethod
    def _arrow(p, x1, y1, x2, y2, color):
        p.setPen(QPen(QColor(color), 2))
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        ang = math.atan2(y2 - y1, x2 - x1)
        pts = [QPointF(x2, y2)]
        for d in (2.7, -2.7):
            pts.append(QPointF(x2 + 10 * math.cos(ang + d), y2 + 10 * math.sin(ang + d)))
        p.setBrush(QColor(color))
        p.drawPolygon(QPolygonF(pts))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bw, bh, pw = 192, 36, 280
        left = 8
        right = max(left + bw + 120, self.width() - 8 - pw)
        brand, deep, warm = PALETTE["brand"], PALETTE["brand_deep"], PALETTE["warm"]
        support = QRectF(right, 38, pw, 56)
        for y, n in zip((0, 48, 96), ("Incident Reports", "Resource Matrix",
                                              "Weekly Time Ledger")):
            self._box(p, QRectF(left, y, bw, bh), n, PALETTE["header"], deep)
            self._arrow(p, left + bw + 4, y + bh / 2, right - 4, support.center().y(), brand)
        self._box(p, support, "Support portal\n(portal.contoso.example)", brand, "#ffffff")
        ry = 160
        self._box(p, QRectF(left, ry, bw, bh), "Report Downloader", PALETTE["header"], deep)
        reports = QRectF(right, ry - 10, pw, 56)
        self._box(p, reports, "Reports portal\n(reports.contoso.example)", warm, "#ffffff")
        self._arrow(p, left + bw + 4, ry + bh / 2, right - 4, reports.center().y(), warm)


class HomeTab(QWidget):
    sign_in_requested = Signal(str)
    open_output_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._status: dict[str, QLabel] = {}
        self._dots: dict[str, _Dot] = {}
        self._signin: dict[str, SignInStatus] = {}
        self._last: dict[str, QLabel] = {}
        self._open: dict[str, QPushButton] = {}
        self._paths: dict[str, str | None] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName("homeScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)
        body = QWidget()
        body.setObjectName("homeRoot")
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(16)

        lay.addWidget(self._heading("Portal sessions"))
        row = QHBoxLayout()
        row.setSpacing(16)
        for key, title in PORTALS.items():
            row.addWidget(self._status_card(key, title))
        lay.addLayout(row)

        lay.addWidget(self._heading("Apps"))
        grid = QGridLayout()
        grid.setSpacing(16)
        for i, (name, desc) in enumerate(APPS):
            grid.addWidget(self._app_card(name, desc), i // 2, i % 2)
        lay.addLayout(grid)

        lay.addWidget(self._heading("How it connects"))
        lay.addWidget(PortalDiagram())
        lay.addStretch(1)

    @staticmethod
    def _heading(text):
        lab = QLabel(text)
        lab.setStyleSheet(f"font-size: 12pt; font-weight: 600; color: {PALETTE['brand_deep']};")
        return lab

    def _status_card(self, key, title):
        card = _card()
        lay = QHBoxLayout(card)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)
        dot = _Dot()
        col = QVBoxLayout()
        col.setSpacing(4)
        t = QLabel(title)
        t.setStyleSheet("font-weight: 600; font-size: 11pt;")
        s = QLabel("Not signed in")
        s.setStyleSheet(f"color: {PALETTE['muted']};")
        col.addWidget(t)
        col.addWidget(s)
        prog = SignInStatus(key)
        col.addWidget(prog)
        self._signin[key] = prog
        btn = QPushButton("Sign in now")
        btn.setProperty("secondary", True)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda: self.sign_in_requested.emit(key))
        lay.addWidget(dot, 0, Qt.AlignVCenter)
        lay.addLayout(col, 1)
        lay.addWidget(btn)
        self._status[key], self._dots[key] = s, dot
        return card

    def _app_card(self, name, desc):
        card = _card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(4)
        t = QLabel(name)
        t.setStyleSheet("font-weight: 600; font-size: 11pt;")
        d = QLabel(desc)
        d.setWordWrap(True)
        d.setStyleSheet(f"color: {PALETTE['muted']};")
        last = QLabel("Last run: never")
        last.setStyleSheet("font-size: 9pt;")
        link = QPushButton("Open output")
        link.setProperty("link", True)
        link.setCursor(Qt.PointingHandCursor)
        link.setEnabled(False)
        link.clicked.connect(lambda: self.open_output_requested.emit(self._paths.get(name) or ""))
        lay.addWidget(t)
        lay.addWidget(d)
        lay.addSpacing(8)
        lay.addWidget(last)
        lay.addWidget(link, 0, Qt.AlignLeft)
        self._last[name], self._open[name] = last, link
        return card

    def set_signed_in(self, portal: str, yes: bool) -> None:
        self._status[portal].setText("Signed in" if yes else "Not signed in")
        self._status[portal].setStyleSheet(
            f"color: {PALETTE['ok'] if yes else PALETTE['muted']};")
        self._dots[portal].set_on(yes)

    def set_last_run(self, app: str, when: str, path: str | None) -> None:
        self._last[app].setText(f"Last run: {when}")
        self._paths[app] = path
        self._open[app].setEnabled(bool(path))

    def signin_status(self, portal: str) -> SignInStatus:
        return self._signin[portal]

    def status_label(self, portal: str) -> QLabel:
        return self._status[portal]

    def last_run_label(self, app: str) -> QLabel:
        return self._last[app]
