"""The client checklist: the roster, rendered as checkboxes (Qt port of client_list.py).

Ticking a client writes the roster immediately, because the tick IS the
roster's `included` flag: what the user last chose is what they see the next
time they open the app, with no second piece of state to drift out of sync.
"""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QFrame, QGroupBox, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from report_downloader import roster
from report_downloader.branding import palette

ROW_HEIGHT = 26          # px per checkbox row, for sizing the scroll area


class ClientList(QGroupBox):
    def __init__(self, parent: QWidget | None = None, *, on_manage: Callable[[], None],
                 rows: int = 8) -> None:
        super().__init__("Clients", parent)
        self._on_manage = on_manage
        self._entries: list[roster.ClientEntry] = []
        self._checks: list[QCheckBox] = []
        # Set by reload() when the roster file exists but load_roster() refuses
        # to parse it. While set, _sync_and_save() must not reach
        # roster.save_roster(): saving the empty in-memory list would overwrite
        # the very file load_roster() refused to destroy.
        self._load_error: str | None = None
        # Set while set_all() runs, so one "Select all" click is one save, not
        # one atomic temp-file-plus-replace per checkbox.
        self._suspend_save = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 16, 12, 12)
        lay.setSpacing(8)

        self.error_label = QLabel()
        self.error_label.setWordWrap(True)          # the message names a full file path
        self.error_label.setStyleSheet(f"color: {palette.ERROR};")
        self.error_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.error_label.hide()                     # shown only when there is something to say
        lay.addWidget(self.error_label)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setMinimumHeight(rows * ROW_HEIGHT)
        self._rows_widget = QWidget()
        self._rows_widget.setProperty("pii", True)  # blurred in user-guide screenshots
        self._rows_widget.setObjectName("rdClientRows")
        # Without an explicit ground the viewport takes the OS palette, which is
        # black under Windows dark mode (the suite QSS does not cover it).
        self._scroll.setObjectName("rdClientScroll")
        self._scroll.setStyleSheet(f"QScrollArea#rdClientScroll, QWidget#rdClientRows "
                                   f"{{ background: {palette.PAPER}; }}")
        self._rows = QVBoxLayout(self._rows_widget)
        self._rows.setContentsMargins(4, 4, 4, 4)
        self._rows.setSpacing(2)
        self._rows.addStretch(1)
        self._scroll.setWidget(self._rows_widget)
        lay.addWidget(self._scroll, 1)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        self.select_all_button = QPushButton("Select all")
        self.select_none_button = QPushButton("Select none")
        self.manage_button = QPushButton("Manage clients…")
        for b in (self.select_all_button, self.select_none_button):
            b.setProperty("secondary", True)
        self.select_all_button.clicked.connect(lambda: self.set_all(True))
        self.select_none_button.clicked.connect(lambda: self.set_all(False))
        self.manage_button.clicked.connect(lambda: self._on_manage())
        controls.addWidget(self.select_all_button)
        controls.addWidget(self.select_none_button)
        controls.addSpacing(12)
        controls.addWidget(self.manage_button)
        controls.addStretch(1)
        self.count_label = QLabel("")
        self.count_label.setStyleSheet(f"color: {palette.MUTED};")
        controls.addWidget(self.count_label)
        lay.addLayout(controls)

        self.reload()

    # --- public surface ----------------------------------------------------

    @property
    def entries(self) -> list[roster.ClientEntry]:
        return self._entries

    def selected_names(self) -> list[str]:
        return [e.name for e in self._entries if e.included]

    checked = selected_names

    def reload(self) -> None:
        """Re-read the roster from disk and rebuild the rows.

        A corrupt roster must not take the window down: the failure is caught,
        the checklist is left empty, roster.py's own explanation is shown, and
        Select all / Select none are disabled so they cannot overwrite the file.
        """
        self._hide_error()
        self._load_error = None
        try:
            self._entries = roster.load_roster()
        except roster.RosterFileUnreadable as exc:
            self._entries = []
            self._load_error = str(exc)
            self._show_error(str(exc))
        self._rebuild()
        self._update_bulk_buttons()

    def set_all(self, included: bool) -> None:
        self._suspend_save = True
        try:
            for check in self._checks:
                check.setChecked(included)
        finally:
            self._suspend_save = False
        self._sync_and_save()

    # --- internals ---------------------------------------------------------

    def _rebuild(self) -> None:
        for check in self._checks:
            self._rows.removeWidget(check)
            check.deleteLater()
        self._checks = []
        for entry in self._entries:
            check = QCheckBox(entry.name)
            check.setChecked(entry.included)
            check.toggled.connect(lambda _on: self._on_var_written())
            self._rows.insertWidget(self._rows.count() - 1, check)
            self._checks.append(check)
        self._update_count()

    def _on_var_written(self) -> None:
        if self._suspend_save:
            return
        self._sync_and_save()

    def _sync_and_save(self) -> None:
        # Load-bearing: refuse to write while the roster failed to load.
        if self._load_error is not None:
            return
        for entry, check in zip(self._entries, self._checks):
            entry.included = check.isChecked()
        self._update_count()
        try:
            roster.save_roster(self._entries)
        except OSError as exc:
            # The checkbox already shows the new state; the banner is the only
            # way this widget can say the tick did not stick.
            self._show_error(f"Could not save — your change was not written: {exc}")
            return
        self._hide_error()

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()

    def _hide_error(self) -> None:
        self.error_label.setText("")
        self.error_label.hide()

    def _update_bulk_buttons(self) -> None:
        enabled = self._load_error is None
        self.select_all_button.setEnabled(enabled)
        self.select_none_button.setEnabled(enabled)

    def _update_count(self) -> None:
        self.count_label.setText(f"{len(self.selected_names())} of {len(self._entries)} selected")
