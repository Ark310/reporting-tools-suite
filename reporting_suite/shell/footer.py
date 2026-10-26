"""Footer strip with the credit line; re-verifies the credit on every paint."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from reporting_suite.shell import tamper
from reporting_suite.shell.theme import PALETTE


class Footer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(28)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 16, 0)
        from reporting_suite import credit
        self.label = QLabel(credit.FOOTER)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet(f"color: {PALETTE['muted']}; font-size: 9pt; background: transparent;")
        lay.addWidget(self.label)

    def paintEvent(self, event):
        if not tamper.check_or_quit(self.window(), site="footer"):
            self.label.setText("")
            return
        super().paintEvent(event)
