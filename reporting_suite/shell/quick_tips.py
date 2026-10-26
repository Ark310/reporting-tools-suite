"""Quick tips: ten short how-tos in the guide's plain style.

Every button, tab or box name in bold is a real on-screen label; the label test
(tests/suite/test_help_menu.py) checks each one against the app's source.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from reporting_suite.shell.theme import PALETTE

TIPS: list[tuple[str, str]] = [
    ("Set up your sign-in",
     "Open the <b>Settings</b> tab. Under <b>Support portal</b>, type your <b>Username</b> and "
     "<b>Password</b>, then click <b>Save</b>. Do the same under <b>Reports portal</b>, "
     "then click <b>Test sign-in</b> to check."),
    ("Enter the 2FA code",
     "When the <b>Two-factor verification</b> box opens, type the 6 numbers from your "
     "authenticator app and click <b>Verify</b>. You type the code once each time you start "
     "the suite. It expires after 30 seconds, so always type the newest one."),
    ("Refresh Resource Matrix",
     "Click the <b>Resource Matrix</b> tab, then <b>Refresh from portal</b>. Type your code if "
     "asked. When the <b>Refresh complete</b> box appears, the table is up to date."),
    ("Run the weekly ledger",
     "Click the <b>Weekly Time Ledger</b> tab, then <b>Last complete week</b>. Check who is "
     "ticked under <b>People</b> and click <b>Run report</b>. When it finishes, click "
     "<b>Save Excel</b> or <b>Save PDF</b>."),
    ("Run incidents",
     "Click the <b>Incident Reports</b> tab, then <b>Run & report</b> and "
     "<b>Run scrape + report</b>. When the status says <b>Done</b>, click <b>Open dashboard</b>."),
    ("Download client reports",
     "Click the <b>Report Downloader</b> tab, then the <b>Run</b> tab. Check <b>Reports</b> and "
     "<b>Dates</b>, then click <b>Start</b>. The first time, set <b>Save folders</b> and tick "
     "your <b>Clients</b> first."),
    ("Open your last reports",
     "Incident Reports has <b>Open dashboard</b> and <b>Open Excel</b>; Resource Matrix has "
     "<b>Open last PDF</b>; Weekly Time Ledger has <b>Open last Excel</b> and <b>Open last PDF</b>; "
     "Report Downloader has <b>Open reports folder</b>. "
     "The same shortcuts are on <b>Home</b>."),
    ("Change app settings",
     "Each app's settings appear in two places: on the <b>Settings</b> tab under "
     "<b>App settings</b>, and inside the app's own tab. Change them in either place. "
     "They stay in sync."),
    ("Find where files are saved",
     "Incident Reports saves to Documents\\Contoso Reports\\Incident Reports. Change it with "
     "<b>Output folder</b> on <b>Weights & settings</b>. Report Downloader uses the folders "
     "you chose under <b>Save folders</b>; the others ask when you click <b>Save PDF</b> or "
     "<b>Save Excel</b>."),
    ("If sign-in fails",
     "Check your username and password by signing in to the portal in a web browser. Fix them "
     "on the <b>Settings</b> tab, click <b>Save</b>, then <b>Test sign-in</b>. If a code is "
     "refused, wait for the next one; <b>Sign out of this session</b> forgets today's sign-in."),
]


class QuickTipsDialog(QDialog):
    def __init__(self, parent=None, open_guide=None):
        super().__init__(parent)
        self.setWindowTitle("Quick tips")
        self.setModal(True)
        self.resize(560, 640)
        self._open_guide = open_guide
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)
        head = QLabel("Quick tips")
        head.setStyleSheet(f"font-size: 16pt; font-weight: 600; color: {PALETTE['brand_deep']};")
        sub = QLabel("Ten short how-tos. The full guide has the details.")
        sub.setStyleSheet(f"color: {PALETTE['muted']};")
        lay.addWidget(head)
        lay.addWidget(sub)

        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 8, 0)
        col.setSpacing(12)
        self.tip_labels: list[QLabel] = []
        for n, (title, body) in enumerate(TIPS, 1):
            card = QFrame()
            card.setProperty("card", True)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 10, 14, 12)
            cl.setSpacing(4)
            t = QLabel(f"{n}. {title}")
            t.setStyleSheet(f"font-weight: 600; color: {PALETTE['brand_deep']};")
            b = QLabel(body)
            b.setTextFormat(Qt.RichText)
            b.setWordWrap(True)
            cl.addWidget(t)
            cl.addWidget(b)
            col.addWidget(card)
            self.tip_labels.append(b)
        col.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)

        row = QHBoxLayout()
        self.guide_button = QPushButton("Open the full user guide")
        self.guide_button.clicked.connect(self._guide)
        close = QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        row.addWidget(self.guide_button)
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)

    def _guide(self) -> None:
        if self._open_guide:
            self._open_guide()
