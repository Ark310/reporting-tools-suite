"""56px header bar: logo, title, version pill, About and Help buttons."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from reporting_suite import PRODUCT_NAME, SUITE_VERSION
from reporting_suite.shell.theme import PALETTE

LOGO_PATH = Path(__file__).resolve().parent.parent / "assets" / "Contoso-logo.png"


class Header(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("header")
        self.setFixedHeight(56)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 16, 0)
        lay.setSpacing(12)
        self.logo = QLabel()
        pm = QPixmap(str(LOGO_PATH))
        if not pm.isNull():
            self.logo.setPixmap(pm.scaledToHeight(28, Qt.SmoothTransformation))
        self.title = QLabel(PRODUCT_NAME)
        self.title.setStyleSheet(f"font-size: 13pt; font-weight: 600; color: {PALETTE['brand_deep']};")
        self.pill = QLabel(f"v{SUITE_VERSION}")
        self.pill.setProperty("pill", True)
        self.pill.setFixedHeight(20)
        self.help_button = QPushButton("Help")
        self.help_button.setProperty("secondary", True)
        self.help_button.setCursor(Qt.PointingHandCursor)
        self.about_button = QPushButton("About")
        self.about_button.setProperty("secondary", True)
        self.about_button.setCursor(Qt.PointingHandCursor)
        lay.addWidget(self.logo)
        lay.addWidget(self.title)
        lay.addWidget(self.pill, 0, Qt.AlignVCenter)
        lay.addStretch(1)
        lay.addWidget(self.about_button)
        lay.addWidget(self.help_button)
