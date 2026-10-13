"""The Manage clients dialog — add, rename and remove, with confirmations (Qt port).

Two kinds of confirmation, deliberately (unchanged from the Tk dialog):

* Add, rename and save confirm INLINE, in a status line under the list.
* Remove asks in a REAL modal first, because it destroys a name that exists
  nowhere else.

`confirm` and `prompt` are injected so the tests can drive the dialog without
opening a modal. An unreadable roster file opens the dialog empty with the
reason shown, and Save refuses to write for the rest of the dialog's life.
"""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QMessageBox, QPushButton, QVBoxLayout, QWidget)

from report_downloader import roster
from report_downloader.branding import palette


def _ask_yes_no(title: str, message: str, *, parent: QWidget | None = None) -> bool:
    answer = QMessageBox.question(parent, title, message,
                                  QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    return answer == QMessageBox.Yes


def _ask_string(title: str, label: str, *, initialvalue: str = "",
                parent: QWidget | None = None) -> str | None:
    text, ok = QInputDialog.getText(parent, title, label, QLineEdit.Normal, initialvalue)
    return text if ok else None


class RosterDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, *,
                 confirm: Callable[..., bool] | None = None,
                 prompt: Callable[..., str | None] | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Manage clients")
        self.setModal(True)

        self._confirm = confirm or _ask_yes_no
        self._prompt = prompt or _ask_string
        self.dirty = False
        self.closed = False
        self.status_kind = "ok"

        self._load_error: str | None = None
        try:
            self.entries: list[roster.ClientEntry] = roster.load_roster()
        except roster.RosterFileUnreadable as exc:
            self.entries = []
            self._load_error = str(exc)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 12)
        outer.setSpacing(12)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.listbox = QListWidget()
        self.listbox.setMinimumSize(280, 340)
        body.addWidget(self.listbox, 1)

        buttons = QVBoxLayout()
        buttons.setSpacing(8)
        self.add_button = QPushButton("Add…")
        self.rename_button = QPushButton("Rename…")
        self.remove_button = QPushButton("Remove")
        self.save_button = QPushButton("Save")
        self.close_button = QPushButton("Close")
        for b, fn in ((self.add_button, self.do_add), (self.rename_button, self.do_rename),
                      (self.remove_button, self.do_remove)):
            b.setProperty("secondary", True)
            b.setMinimumWidth(110)
            b.clicked.connect(lambda _c=False, f=fn: f())
            buttons.addWidget(b)
        rule = QFrame()
        rule.setFrameShape(QFrame.HLine)
        rule.setStyleSheet(f"color: {palette.BORDER};")
        buttons.addWidget(rule)
        self.save_button.clicked.connect(lambda: self.do_save())
        self.close_button.setProperty("secondary", True)
        self.close_button.clicked.connect(lambda: self.do_close())
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.close_button)
        buttons.addStretch(1)
        body.addLayout(buttons)
        outer.addLayout(body, 1)

        self.action_buttons = [self.add_button, self.rename_button, self.remove_button,
                               self.save_button, self.close_button]

        self.status_label = QLabel("")
        # Wraps to its own width: the load-error message names a full file path.
        self.status_label.setWordWrap(True)
        self.status_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        outer.addWidget(self.status_label)
        self._ok("")

        self._refresh()
        if self._load_error is not None:
            self._error(self._load_error)

    # --- actions -----------------------------------------------------------

    def do_add(self) -> None:
        name = self._prompt("Add client", "Client name:", parent=self)
        if name is None:
            self._clear_status()
            return
        try:
            self.entries = roster.add_client(self.entries, name)
        except roster.RosterError as exc:
            self._error(str(exc))
            return
        self._changed(f'✓ Added "{name.strip()}"')

    def do_rename(self) -> None:
        current = self.selected_name()
        if current is None:
            self._error("Select a client to rename.")
            return
        new = self._prompt("Rename client", "New name:", initialvalue=current, parent=self)
        if new is None:
            self._clear_status()
            return
        try:
            self.entries = roster.rename_client(self.entries, current, new)
        except roster.RosterError as exc:
            self._error(str(exc))
            return
        self._changed(f'✓ Renamed "{current}" → "{new.strip()}"')

    def do_remove(self) -> None:
        current = self.selected_name()
        if current is None:
            self._error("Select a client to remove.")
            return
        # A real modal, unlike the other actions: this destroys a name that
        # exists nowhere else.
        if not self._confirm("Remove client", f'Remove "{current}" from the roster?', parent=self):
            self._clear_status()
            return
        self.entries = roster.remove_client(self.entries, current)
        self._changed(f'✓ Removed "{current}"')

    def do_save(self) -> None:
        if self._load_error is not None:
            self._error(f"Save refused — {self._load_error}")
            return
        try:
            roster.save_roster(self.entries)
        except OSError as exc:
            # Left dirty, so closing still asks before discarding the edit.
            self._error(f"Could not save — your changes were not written: {exc}")
            return
        self.dirty = False
        self._ok(f"✓ Saved — {len(self.entries)} clients")

    def do_close(self) -> None:
        self.reject()

    def reject(self) -> None:
        """Close, Esc and the window's X all pass the unsaved-changes gate."""
        if self.dirty and not self._confirm(
                "Discard changes", "You have unsaved changes. Discard them?", parent=self):
            return
        self.closed = True
        super().reject()

    # --- selection ---------------------------------------------------------

    def selected_name(self) -> str | None:
        row = self.listbox.currentRow()
        selected = self.listbox.selectedItems()
        if row < 0 or not selected:
            return None
        return self.entries[row].name

    def select(self, name: str) -> None:
        """Select by name — the handle the tests and keyboard users need."""
        for index, entry in enumerate(self.entries):
            if entry.name == name:
                self.listbox.setCurrentRow(index)
                return

    # --- internals ---------------------------------------------------------

    def _refresh(self) -> None:
        remembered = self.selected_name()
        self.listbox.clear()
        for entry in self.entries:
            self.listbox.addItem(entry.name)
        if remembered is not None:
            self.select(remembered)

    def _changed(self, message: str) -> None:
        self.dirty = True
        self._refresh()
        self._ok(message)

    def _set_status(self, kind: str, message: str) -> None:
        self.status_kind = kind
        colour = palette.OK if kind == "ok" else palette.ERROR
        self.status_label.setStyleSheet(f"color: {colour};")
        self.status_label.setText(message)

    def _ok(self, message: str) -> None:
        self._set_status("ok", message)

    def _error(self, message: str) -> None:
        self._set_status("error", message)

    def _clear_status(self) -> None:
        """A stale '✓ Saved' must never sit beneath unsaved edits — except the
        load error, which is the only on-screen reason Save is locked."""
        if self._load_error is not None:
            self._error(self._load_error)
        else:
            self.status_label.setText("")
