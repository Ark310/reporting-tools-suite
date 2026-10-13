"""Footer strip with the credit line; re-verifies the credit on every paint."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from reporting_suite import credit
from reporting_suite.shell.theme import PALETTE


class Footer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(28)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 16, 0)
        self.label = QLabel(credit.FOOTER)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet(f"color: {PALETTE['muted']}; font-size: 9pt; background: transparent;")
        lay.addWidget(self.label)

    def paintEvent(self, event):
        credit.verify()
        super().paintEvent(event)
