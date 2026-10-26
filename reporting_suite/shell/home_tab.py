"""Home tab: getting-started checklist, portal status cards, app cards (Open, key
numbers from each app's last run, view-last-report buttons) and a static portal
diagram.

Nothing here reads files. The Home refresher in __main__ reads home_summary.json,
the saved sign-ins and the report targets on a worker thread and calls
apply_summary() on the GUI thread."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from reporting_suite.shell.checklist import Checklist
from reporting_suite.shell.report_links import LABELS, ReportLinks
from reporting_suite.shell.signin_status import SignInStatus
from reporting_suite.shell.theme import PALETTE

PORTALS = {"support": "Support portal", "reports": "Reports portal"}
APPS = [
    ("Incident Reports", "Collects every incident report from the Support portal and builds an Excel workbook and an interactive HTML dashboard."),
    ("Resource Matrix", "Shows monthly capacity, utilisation and sprint load for each department and person, using Support portal reports, holidays and leave."),
    ("Weekly Time Ledger", "Builds the weekly General Report of staff hours as Excel and PDF, and can email it through Outlook."),
    ("Report Downloader", "Runs the saved client reports (Total Effort and Momentum) on the Reports portal for each client, saves the PDF and Excel files, and builds the Litware billing CSV."),
]

# Display name -> the key used by home_summary.json, report_links and the adapters.
APP_KEYS = {"Incident Reports": "incident", "Resource Matrix": "rmx",
            "Weekly Time Ledger": "wtr", "Report Downloader": "downloader"}
# Home shows the same buttons as each app tab; Incident's are its own last-report bar's.
HOME_LINKS = {"incident": ["Open dashboard", "Open Excel"], **LABELS}
NO_FIGURES = "No figures yet. Run it once and its headline numbers show here."


def _num(value, fmt: str) -> str | None:
    if isinstance(value, bool):
        return None
    try:
        return format(float(value) if "f" in fmt else int(value), fmt)
    except (TypeError, ValueError):
        return None


def key_numbers(key: str, section) -> tuple[list[tuple[str, str]], str]:
    """([(value, caption)], detail line) for an app card, from its home_summary
    section. Only formats the values the app recorded; computes nothing."""
    s = section if isinstance(section, dict) else {}
    stats: list[tuple[str, str]] = []
    detail = ""
    if key == "incident":
        for field, caption in (("total", "Incidents"), ("open", "Open")):
            v = _num(s.get(field), ",d")
            if v is not None:
                stats.append((v, caption))
        if stats and s.get("scope"):
            detail = f"Scope: {s['scope']}"
    elif key == "wtr":
        for field, caption in (("total_hours", "Total hours"),
                               ("billable_hours", "Billable hours")):
            v = _num(s.get(field), ",.2f")
            if v is not None:
                stats.append((v, caption))
        if stats:
            bits = [f"Week {s['week']}" if s.get("week") else "", str(s.get("scope") or "")]
            detail = " · ".join(b for b in bits if b)
    elif key == "rmx":
        label = s.get("utilisation_label")
        if not label:
            v = _num(s.get("utilisation_pct"), ".1f")
            label = f"{v}%" if v is not None else None
        if label:
            stats.append((str(label), "Utilisation, all departments shown"))
            if s.get("period"):
                detail = str(s["period"])
    elif key == "downloader":
        for field, caption in (("done", "Reports done"), ("failed", "Failed")):
            v = _num(s.get(field), ",d")
            if v is not None:
                stats.append((v, caption))
    return stats, detail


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
    open_app_requested = Signal(str)        # an app tab name, e.g. "Resource Matrix"
    settings_requested = Signal()
    guide_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._status: dict[str, QLabel] = {}
        self._dots: dict[str, _Dot] = {}
        self._signin: dict[str, SignInStatus] = {}
        self._last: dict[str, QLabel] = {}
        self._open: dict[str, QPushButton] = {}
        self._paths: dict[str, str | None] = {}
        self._go: dict[str, QPushButton] = {}
        self._numbers: dict[str, QFrame] = {}
        self._links: dict[str, ReportLinks] = {}
        self._numbers_text: dict[str, str] = {}
        self._checklist_write = None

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
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(14)

        self.checklist = Checklist()
        self.checklist.hide_requested.connect(self._hide_checklist)
        self.checklist.action_requested.connect(self._checklist_action)
        self.checklist.setVisible(False)    # shown once the summary says it isn't hidden
        lay.addWidget(self.checklist)

        lay.addWidget(self._heading("Portal sessions"))
        row = QHBoxLayout()
        row.setSpacing(16)
        for key, title in PORTALS.items():
            row.addWidget(self._status_card(key, title))
        lay.addLayout(row)

        lay.addSpacing(4)
        lay.addWidget(self._heading("Apps"))
        grid = QGridLayout()
        grid.setSpacing(16)
        for i, (name, desc) in enumerate(APPS):
            grid.addWidget(self._app_card(name, desc), i // 2, i % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)

        lay.addSpacing(4)
        lay.addWidget(self._heading("How it connects"))
        lay.addWidget(PortalDiagram())
        lay.addStretch(1)

    def showEvent(self, e):
        super().showEvent(e)
        from reporting_suite.shell import tamper
        tamper.check_or_quit(self.window(), site="home")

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
        key = APP_KEYS[name]
        card = _card()
        card.setObjectName(f"appCard_{key}")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(12)
        t = QLabel(name)
        t.setStyleSheet(f"font-weight: 600; font-size: 12pt; color: {PALETTE['brand_deep']};")
        go = QPushButton("Open")
        go.setCursor(Qt.PointingHandCursor)
        go.setToolTip(f"Go to the {name} tab")
        go.clicked.connect(lambda _=False, n=name: self.open_app_requested.emit(n))
        top.addWidget(t, 1)
        top.addWidget(go, 0, Qt.AlignTop)
        lay.addLayout(top)

        d = QLabel(desc)
        d.setWordWrap(True)
        d.setStyleSheet(f"color: {PALETTE['muted']};")
        lay.addWidget(d)
        lay.addStretch(1)                   # numbers and footer line up across a row
        lay.addSpacing(6)

        numbers = QFrame()
        numbers.setObjectName("keyNumbers")
        numbers.setStyleSheet(
            f"QFrame#keyNumbers {{ background: {PALETTE['stripe']}; border: 1px solid "
            f"{PALETTE['header']}; border-radius: 10px; }}"
            "QFrame#keyNumbers QLabel { background: transparent; border: none; }")
        numbers.setMinimumHeight(74)
        QHBoxLayout(numbers).setContentsMargins(16, 10, 16, 10)
        lay.addWidget(numbers)
        lay.addSpacing(4)

        foot = QHBoxLayout()
        foot.setSpacing(10)
        info = QVBoxLayout()
        info.setSpacing(0)
        last = QLabel("Last run: never")
        last.setStyleSheet(f"font-size: 9pt; color: {PALETTE['muted']};")
        link = QPushButton("Open output folder")
        link.setProperty("link", True)
        link.setCursor(Qt.PointingHandCursor)
        link.setEnabled(False)
        link.clicked.connect(lambda: self.open_output_requested.emit(self._paths.get(name) or ""))
        info.addWidget(last)
        info.addWidget(link, 0, Qt.AlignLeft)
        links = ReportLinks(HOME_LINKS.get(key, []))
        for b in links.findChildren(QPushButton):
            b.setCursor(Qt.PointingHandCursor)
        foot.addLayout(info, 1)
        foot.addWidget(links, 0, Qt.AlignBottom)
        lay.addLayout(foot)

        self._last[name], self._open[name] = last, link
        self._go[name], self._numbers[name], self._links[name] = go, numbers, links
        self._fill_numbers(name, {})
        return card

    def _fill_numbers(self, name: str, section) -> None:
        frame = self._numbers[name]
        lay = frame.layout()
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        stats, detail = key_numbers(APP_KEYS[name], section)
        if not stats:
            empty = QLabel(NO_FIGURES)
            empty.setWordWrap(True)
            empty.setStyleSheet(f"color: {PALETTE['muted']}; font-style: italic;")
            lay.addWidget(empty, 1)
            self._numbers_text[name] = NO_FIGURES
            return
        lay.setSpacing(32)
        for value, caption in stats:
            col = QWidget()
            cl = QVBoxLayout(col)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setSpacing(0)
            v = QLabel(value)
            v.setStyleSheet(f"font-size: 18pt; font-weight: 600; color: {PALETTE['text']};")
            c = QLabel(caption)
            c.setStyleSheet(f"font-size: 9pt; color: {PALETTE['muted']};")
            cl.addWidget(v)
            cl.addWidget(c)
            lay.addWidget(col, 0, Qt.AlignVCenter)
        lay.addStretch(1)
        if detail:
            d = QLabel(detail)
            d.setObjectName("keyDetail")
            d.setStyleSheet(
                f"QLabel#keyDetail {{ background: {PALETTE['header']}; color: {PALETTE['brand_deep']};"
                " border-radius: 11px; padding: 3px 12px; font-size: 9pt; font-weight: 600; }")
            lay.addWidget(d, 0, Qt.AlignVCenter)
        self._numbers_text[name] = " · ".join(f"{v} {c}" for v, c in stats) + (
            f" · {detail}" if detail else "")

    # ------------------------------------------------------------- checklist

    def _hide_checklist(self) -> None:
        from reporting_suite.shell import home_summary
        self.checklist.setVisible(False)
        self._checklist_write = home_summary.update_async("_checklist", hidden=True)

    def _checklist_action(self, key: str) -> None:
        if key in ("support", "reports"):
            self.settings_requested.emit()
        elif key == "guide":
            self.guide_requested.emit()
        else:
            name = next(n for n, k in APP_KEYS.items() if k == key)
            self.open_app_requested.emit(name)

    def mark_guide_opened(self) -> None:
        self.checklist.mark("guide")

    # ---------------------------------------------------------------- updates

    def apply_summary(self, summary: dict, creds: dict, targets: dict,
                      ran: dict | None = None) -> None:
        """GUI thread. `summary` is home_summary.read(), `creds` {portal: bool},
        `targets` {app key: last_reports(app)}, `ran` {app key: last_run() not never}."""
        from reporting_suite.shell import checklist as ck
        summary = summary if isinstance(summary, dict) else {}
        for name, key in APP_KEYS.items():
            self._fill_numbers(name, summary.get(key))
            self._links[name].set_targets(targets.get(key) or {})
        flags = ck.flags_from(summary, creds, ran)
        if self.checklist.is_done("guide"):
            flags["guide"] = True           # marked this session; the write may still be pending
        self.checklist.set_flags(flags)
        hidden = ck.is_hidden(summary) or self._checklist_write is not None
        self.checklist.setVisible(not hidden)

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

    def open_button(self, app: str) -> QPushButton:
        return self._go[app]

    def key_numbers_text(self, app: str) -> str:
        return self._numbers_text[app]

    def report_links(self, app: str) -> ReportLinks:
        return self._links[app]
