"""About dialog: logo, suite version, credit and the four apps with their versions."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout)

from reporting_suite import PRODUCT_NAME, SUITE_VERSION, credit
from reporting_suite.shell import help as help_mod
from reporting_suite.shell import tamper
from reporting_suite.shell.header import LOGO_PATH
from reporting_suite.shell.theme import PALETTE

SECURITY_REL = "docs/SECURITY-REPORT.pdf"
SECURITY_MISSING = "The security report isn't included in this build yet."


def app_versions() -> list[tuple[str, str]]:
    import incident_scraper
    import report_downloader
    import rmx
    import wtr
    return [("Incident Report Scraper", incident_scraper.APP_VERSION),
            ("Resource Matrix", rmx.__version__),
            ("Weekly Time Ledger", wtr.__version__),
            ("Report Downloader", report_downloader.__version__)]


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {PRODUCT_NAME}")
        self.setModal(True)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 28, 32, 24)
        lay.setSpacing(6)

        self.logo = QLabel()
        pm = QPixmap(str(LOGO_PATH))
        if not pm.isNull():
            self.logo.setPixmap(pm.scaledToHeight(44, Qt.SmoothTransformation))
        self.logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.logo)
        lay.addSpacing(8)

        title = QLabel(PRODUCT_NAME)
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(f"font-size: 17pt; font-weight: 600; color: {PALETTE['brand_deep']};")
        self.version_label = QLabel(f"Version {SUITE_VERSION}")
        self.version_label.setAlignment(Qt.AlignCenter)
        self.version_label.setStyleSheet(f"color: {PALETTE['muted']};")
        self.credit_label = QLabel(credit.CREDIT)
        self.credit_label.setAlignment(Qt.AlignCenter)
        self.credit_label.setWordWrap(True)
        lay.addWidget(title)
        lay.addWidget(self.version_label)
        lay.addSpacing(4)
        lay.addWidget(self.credit_label)
        lay.addSpacing(14)

        card = QFrame()
        card.setProperty("card", True)
        grid = QGridLayout(card)
        grid.setContentsMargins(20, 14, 20, 14)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(8)
        self.app_labels: dict[str, QLabel] = {}
        for row, (name, ver) in enumerate(app_versions()):
            n = QLabel(name)
            n.setStyleSheet("font-weight: 600;")
            v = QLabel(f"v{ver}")
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            v.setStyleSheet(f"color: {PALETTE['muted']};")
            grid.addWidget(n, row, 0)
            grid.addWidget(v, row, 1)
            self.app_labels[name] = v
        grid.setColumnStretch(0, 1)
        lay.addWidget(card)
        lay.addSpacing(10)

        buttons = QHBoxLayout()
        self.security_button = QPushButton("Security report")
        self.security_button.setProperty("link", True)
        self.security_button.setCursor(Qt.PointingHandCursor)
        self.security_button.clicked.connect(self.open_security_report)
        close = QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        buttons.addWidget(self.security_button)
        buttons.addStretch(1)
        buttons.addWidget(close)
        lay.addLayout(buttons)

    def open_security_report(self) -> bool:
        return help_mod.open_bundled(SECURITY_REL, SECURITY_MISSING, self, copy=True)

    def showEvent(self, e):
        super().showEvent(e)
        tamper.check_or_quit(self, site="about")
