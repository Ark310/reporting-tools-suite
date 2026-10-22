"""Email settings: sender, recipients, the test send, validation.

No password is collected here and none is stored. Outlook sends through the
profile the user is already signed into, so the only thing this panel needs is
*who to send to*.

The weekly scheduler was removed in the Contoso Reporting Tools Suite (spec
11.3). Its saved keys (`email_schedule_*`) are left in the config untouched.

Every outbound action takes an injected seam (`dispatcher`, `probe`), so a test can
drive this panel without sending mail or starting Outlook.

In the suite the panel is shown twice (the tab's Email page and the Settings tab);
`values()` is what a save writes and `reload()` shows what the other one saved.
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:                       # pragma: no cover - typing only
    from wtr.gui.state import AppState

RECIPIENT_HINT = ("These are ordinary settings, not secrets — no password is stored "
                  "for email. Outlook sends through the account you are already "
                  "signed into.")
TEST_HINT = ("One address per line. Used only by the button below.")


class EmailPanel(QWidget):
    """Sender, the test recipients, and the outbound actions."""

    settings_changed = Signal()
    send_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: AppState | None = None
        self._config: dict = {}
        self._applying = False

        # --- shared settings
        self.sender = QLineEdit()
        self.sender.setProperty("pii", True)  # blurred in user-guide screenshots
        self.sender.setPlaceholderText("leave blank to send as your default account")
        self.sender.editingFinished.connect(self._on_changed)

        self.subject = QLineEdit()
        self.subject.setPlaceholderText("leave blank for the default subject")
        self.subject.editingFinished.connect(self._on_changed)

        settings_form = QFormLayout()
        settings_form.addRow("Send as", self.sender)
        settings_form.addRow("Subject", self.subject)
        settings_form.addRow("", _hint(RECIPIENT_HINT))
        settings_box = QGroupBox("Email settings")
        settings_box.setLayout(settings_form)

        # --- test send
        self.recipients = QPlainTextEdit()
        self.recipients.setProperty("pii", True)  # blurred in user-guide screenshots
        self.recipients.setPlaceholderText("user@contoso.example")
        # Fixed is safe now the panel scrolls: a minimum let the box expand to
        # fill the scroll area and a single address sat in a 280px void.
        self.recipients.setFixedHeight(78)
        self.recipients.textChanged.connect(self._on_changed)

        self.send_button = QPushButton("Send a test email now")
        self.send_button.setEnabled(False)          # nothing to send until a run
        self.send_button.clicked.connect(self.send_requested.emit)

        test_form = QFormLayout()
        test_form.addRow("Test recipients", self.recipients)
        test_form.addRow("", _hint(TEST_HINT))
        test_form.addRow("", _row(_left(self.send_button)))
        test_box = QGroupBox("Test send")
        test_box.setLayout(test_form)

        # --- validation (the email checks; the scheduler's went with it)
        self.validation_status = QLabel("")
        self.validation_status.setWordWrap(True)
        self.validation_status.setObjectName("headerSubtitle")

        self.validate_button = QPushButton("Validate setup")
        self.validate_button.clicked.connect(self.validate_setup)

        checks_form = QFormLayout()
        checks_form.addRow("", _row(_left(self.validate_button)))
        checks_form.addRow("Checks", self.validation_status)

        checks_box = QGroupBox("Validate setup")
        checks_box.setLayout(checks_form)

        # Scrolled, because the three sections are taller than a short window:
        # unscrolled, Qt compressed the last group box and the validation results
        # fell off the bottom of the page where nobody could read them.
        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        inner_layout.setContentsMargins(0, 0, 0, 0)
        inner_layout.addWidget(settings_box)
        inner_layout.addWidget(test_box)
        inner_layout.addWidget(checks_box)
        inner_layout.addStretch(1)

        self.scroll = QScrollArea()
        self.scroll.setWidget(inner)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scroll)

    # ------------------------------------------------------------------ state

    def set_config(self, config: dict) -> None:
        self._config = config
        self._applying = True
        try:
            self.sender.setText(config.get("email_sender") or "")
            self.recipients.setPlainText(
                "\n".join(config.get("email_recipients") or []))
            self.subject.setText(config.get("email_subject") or "")
        finally:
            self._applying = False

    def values(self) -> dict:
        """The three keys this panel edits, as `_on_changed` stores them."""
        return {"email_sender": self.sender.text().strip() or None,
                "email_recipients": self.recipient_list(),
                "email_subject": self.subject.text().strip() or None}

    def reload(self, config: dict) -> None:
        """Show `config`'s email keys, updating `self._config` in place.

        A field already showing the saved value is left alone, so the view
        being typed in keeps its cursor."""
        self._applying = True
        try:
            for key in ("email_sender", "email_recipients", "email_subject"):
                self._config[key] = config.get(key)
            if (self.sender.text().strip() or None) != config.get("email_sender"):
                self.sender.setText(config.get("email_sender") or "")
            if self.recipient_list() != list(config.get("email_recipients") or []):
                self.recipients.setPlainText(
                    "\n".join(config.get("email_recipients") or []))
            if (self.subject.text().strip() or None) != config.get("email_subject"):
                self.subject.setText(config.get("email_subject") or "")
        finally:
            self._applying = False

    def recipient_list(self) -> list[str]:
        """The TEST recipients. One address per line, blanks dropped."""
        return _addresses(self.recipients.toPlainText())

    def set_report_available(self, available: bool) -> None:
        self.send_button.setEnabled(available)

    # ------------------------------------------------------------------ events

    def _on_changed(self) -> None:
        if self._applying:
            return
        self._config["email_sender"] = self.sender.text().strip() or None
        self._config["email_recipients"] = self.recipient_list()
        self._config["email_subject"] = self.subject.text().strip() or None
        self.settings_changed.emit()

    # ------------------------------------------------------------- validation

    def validate_setup(self, *, probe=None, now=None) -> list[tuple[bool, str]]:
        """Check the email chain and report each check.

        Do the addresses look like addresses, and can Outlook actually be
        driven. (The weekly-task checks went with the scheduler.)

        Returns [(ok, message)] and also renders it, so a test reads the same
        result the user sees. `probe` is the Outlook seam -- the default creates a
        draft and deletes it without sending.
        """
        results: list[tuple[bool, str]] = []

        bad = [a for a in self.recipient_list() if "@" not in a]
        results.append((not bad,
                        "every address contains @" if not bad
                        else f"does not look like an address: {', '.join(bad)}"))

        ok, detail = _probe_outlook(probe)
        results.append((ok, detail))

        stamp = (now or datetime.now)().strftime("%H:%M:%S")
        lines = [f"{'OK  ' if ok else 'FAIL'} {message}" for ok, message in results]
        self.validation_status.setText(f"checked {stamp}\n" + "\n".join(lines))
        return results


def _probe_outlook(probe=None) -> tuple[bool, str]:
    """Can Outlook actually be driven? Creates a draft and deletes it, sending nothing.

    Worth doing for real rather than assuming: Outlook COM needs an interactive
    session, and the failure mode this catches is a weekly task that registers
    happily and then cannot send.
    """
    if probe is not None:
        return probe()
    try:                                            # pragma: no cover - needs Outlook
        import win32com.client

        outlook = win32com.client.Dispatch("Outlook.Application")
        item = outlook.CreateItem(0)
        item.Delete()
        return True, "Outlook responded (a draft was created and discarded)"
    except Exception as exc:                        # pragma: no cover - env-specific
        return False, f"Outlook could not be started: {type(exc).__name__}: {exc}"


def _addresses(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName("headerSubtitle")
    return label


def _left(widget: QWidget) -> QHBoxLayout:
    """A button at its natural width instead of stretched across the window."""
    row = QHBoxLayout()
    row.addWidget(widget)
    row.addStretch(1)
    return row


def _row(layout) -> QWidget:
    holder = QWidget()
    holder.setLayout(layout)
    return holder


def _wrapped(text: str) -> QLabel:
    """Kept for callers outside this module."""
    return _hint(text)
