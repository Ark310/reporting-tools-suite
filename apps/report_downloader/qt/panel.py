"""Report Downloader screens for the suite: the Qt port of gui.py.

One DownloaderPanel owns every widget and all the behaviour of the Tk
ReportDownloaderApp. Its three page containers (run_page, clients_page,
folders_page) are placed in sub-tabs by reporting_suite.adapters.downloader.

What changed from gui.py, and only this:
* Site URL, username and password come from the suite Settings and are shown
  read-only here. The password is read from Windows Credential Manager at
  Start and goes only into the JobSpec.
* The worker gets SuiteAutomation, which shares the suite's Reports-portal
  session, instead of PlaywrightAutomation.
Everything else (labels, defaults, validation messages, the JobSpec, the
100 ms event poll, the log format) is copied from gui.py.

Nothing here imports Playwright or openpyxl at module scope; Start imports
them after validation, as gui.py did.
"""
from __future__ import annotations

import queue
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QDate, QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QApplication, QCheckBox, QDateEdit, QFileDialog, QFormLayout,
                               QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from report_downloader import config as cfg_mod
from report_downloader import folders, roster
from report_downloader.branding import palette
from report_downloader.events import LogEvent, LogLevel, ProgressEvent, SummaryEvent, drain
from report_downloader.qt.client_list import ClientList
from report_downloader.qt.roster_dialog import RosterDialog
from report_downloader.validators import ValidationError, parse_reports, validate_inputs

POLL_MS = 100
NO_SIGNIN = "Set up your Reports portal sign-in in Settings first."
URL_HINT = "Change the Site URL in Settings."
# Stand-ins used only to run validate_inputs over this tab's own fields first,
# so a problem the user can fix right here is reported before sending them to
# Settings. The real sign-in is validated by the same function straight after.
_PLACEHOLDER_URL = "http://reports.contoso.example"
_PLACEHOLDER = "settings"


def _previous_month_range(today: date) -> tuple[date, date]:
    first_of_this = today.replace(day=1)
    last_of_prev = first_of_this - timedelta(days=1)
    first_of_prev = last_of_prev.replace(day=1)
    return first_of_prev, last_of_prev


def start_worker(spec, auto, events: "queue.Queue", stop_flag: threading.Event) -> threading.Thread:
    """Run worker.run_job in a daemon thread, exactly as gui.py:_on_start did."""
    from report_downloader.worker import run_job

    def _target() -> None:
        run_job(spec, auto, events, stop_flag)

    thread = threading.Thread(target=_target, daemon=True)
    thread.start()
    return thread


def _muted(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet(f"color: {palette.MUTED};")
    lab.setWordWrap(True)
    return lab


def _scroll_page(name: str, area: Optional[QScrollArea] = None) -> tuple[QScrollArea, QVBoxLayout]:
    """A sub-tab: a scroll area so a short screen still reaches every control
    (gui.py's scrolling canvas existed for exactly this)."""
    area = QScrollArea() if area is None else area
    area.setObjectName(name)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    body = QWidget()
    body.setObjectName(name + "Body")
    area.setStyleSheet(f"QScrollArea#{name}, QWidget#{name}Body {{ background: {palette.PAPER}; }}")
    area.setWidget(body)
    lay = QVBoxLayout(body)
    lay.setContentsMargins(20, 18, 20, 18)
    lay.setSpacing(14)
    return area, lay


class _ShowWatcher(QObject):
    def __init__(self, fn: Callable[[], None], parent: QObject):
        super().__init__(parent)
        self._fn = fn

    def eventFilter(self, obj, event):  # noqa: N802 - Qt API
        if event.type() == QEvent.Show:
            self._fn()
        return False


NOT_SAVED = ("Not saved: the Report Downloader settings file could not be read, "
             "so it was left as it is.")
UNSAVED_SETTINGS = "Unsaved changes — press Save"
UNSAVED_TAB = "Saved when a run starts"
FOLDER_KEYS = ("output_folder_effort_pdf", "output_folder_effort_excel",
               "output_folder_momentum", "output_folder_billing")


class FoldersPage(QScrollArea):
    """The "Save folders" page: the four save locations and the create-in-one-go helper.

    DownloaderPanel builds one for its sub-tab, and the suite's Settings tab shows a
    second one. Both are bound to the same settings model. The Settings copy has
    a Save button (`save_button=True`). The tab's copy is saved when Start is
    pressed, as before."""

    saved = Signal()

    def __init__(self, ask_directory: Optional[Callable[[str], str]] = None, *,
                 save_button: bool = False) -> None:
        super().__init__()
        _scroll_page("rdFoldersPage", self)
        lay = self.widget().layout()
        self._ask = ask_directory
        self.folder_status_kind = ""
        self.persist: Optional[Callable[[dict], object]] = None
        self._loaded: dict = {}

        self.save_locations_group = QGroupBox("Save locations")
        self.save_locations_group.setMaximumWidth(980)
        grid = QGridLayout(self.save_locations_group)
        grid.setContentsMargins(14, 20, 14, 14)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)

        # One folder picked here creates all four below, so starting a new
        # reporting month is one click instead of four Browse dialogs.
        grid.addWidget(self._right("Create folders in:"), 0, 0)
        self.output_parent_edit = QLineEdit()
        self.output_parent_edit.setProperty("pii", True)  # blurred in user-guide screenshots
        grid.addWidget(self.output_parent_edit, 0, 1)
        self.choose_parent_button = QPushButton("Choose folder…")
        self.choose_parent_button.clicked.connect(self._on_choose_output_parent)
        grid.addWidget(self.choose_parent_button, 0, 2)

        self.folder_status_label = QLabel("")
        self.folder_status_label.setWordWrap(True)
        grid.addWidget(self.folder_status_label, 1, 1, 1, 2)

        rule = QFrame()
        rule.setFrameShape(QFrame.HLine)
        rule.setStyleSheet(f"color: {palette.BORDER};")
        grid.addWidget(rule, 2, 0, 1, 3)

        self.output_effort_pdf_edit = QLineEdit()
        self.output_effort_excel_edit = QLineEdit()
        self.output_momentum_edit = QLineEdit()
        self.output_billing_edit = QLineEdit()
        self.output_effort_pdf_edit.setProperty("pii", True)  # blurred in user-guide screenshots
        self.output_effort_excel_edit.setProperty("pii", True)  # blurred in user-guide screenshots
        self.output_momentum_edit.setProperty("pii", True)  # blurred in user-guide screenshots
        self.output_billing_edit.setProperty("pii", True)  # blurred in user-guide screenshots
        self.browse_buttons: list[QPushButton] = []
        rows = [("Total Effort PDF:", self.output_effort_pdf_edit),
                ("Total Effort Excel:", self.output_effort_excel_edit),
                ("Momentum:", self.output_momentum_edit),
                ("Billing output:", self.output_billing_edit)]
        for offset, (label_text, edit) in enumerate(rows):
            r = offset + 3
            grid.addWidget(self._right(label_text), r, 0)
            grid.addWidget(edit, r, 1)
            browse = QPushButton("Browse…")
            browse.setProperty("secondary", True)
            browse.clicked.connect(lambda _c=False, e=edit: self._browse_for(e))
            grid.addWidget(browse, r, 2)
            self.browse_buttons.append(browse)
        self.save_button: Optional[QPushButton] = None
        if save_button:
            self.save_button = QPushButton("Save")
            self.save_button.clicked.connect(self.save)
            grid.addWidget(self.save_button, 7, 2)
        # Shown while the fields differ from the saved file.
        self._unsaved_text = UNSAVED_SETTINGS if save_button else UNSAVED_TAB
        self.unsaved_label = QLabel("")
        self.unsaved_label.setStyleSheet(f"color: {palette.MUTED};")
        grid.addWidget(self.unsaved_label, 7, 1)
        for edit in self._edits():
            edit.textChanged.connect(self._update_unsaved)
        lay.addWidget(self.save_locations_group)
        lay.addWidget(_muted("Save folders and the client list are kept on this PC, as before."))
        lay.addStretch(1)

    @staticmethod
    def _right(text: str) -> QLabel:
        lab = QLabel(text)
        lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        return lab

    def _edits(self) -> tuple[QLineEdit, QLineEdit, QLineEdit, QLineEdit]:
        return (self.output_effort_pdf_edit, self.output_effort_excel_edit,
                self.output_momentum_edit, self.output_billing_edit)

    # --- values and sync ---------------------------------------------------

    def values(self) -> dict:
        """The four folders, under their config.json keys."""
        return {k: e.text() for k, e in zip(FOLDER_KEYS, self._edits())}

    def mark_loaded(self) -> None:
        """Record the fields as matching the saved file."""
        self._loaded = self.values()
        self._update_unsaved()

    def has_unsaved(self) -> bool:
        return self.values() != self._loaded

    def _update_unsaved(self, *_a) -> None:
        self.unsaved_label.setText(self._unsaved_text if self.has_unsaved() else "")

    def reload(self, cfg: dict) -> None:
        """Show the saved folders again. A field whose saved value has not
        changed since this page last loaded or saved keeps any unsaved edit."""
        for key, edit in zip(FOLDER_KEYS, self._edits()):
            new = cfg.get(key, "") or ""
            if new != self._loaded.get(key):
                edit.setText(new)
        self._loaded = {k: cfg.get(k, "") or "" for k in FOLDER_KEYS}
        self._update_unsaved()

    def save(self) -> bool:
        if self.persist is None:
            return False
        vals = self.values()
        try:
            ok = self.persist(vals)
        except OSError as exc:
            self._set_folder_status("error", f"Could not save the folder settings: {exc}")
            return False
        if ok is False:
            self._set_folder_status("error", NOT_SAVED)
            return False
        self._loaded = vals                     # only once it is really on disk
        self._update_unsaved()
        self._set_folder_status("ok", "✓ Saved")
        self.saved.emit()
        return True

    # --- folder pickers ------------------------------------------------------

    def _ask_directory(self, initial: str) -> str:
        if self._ask is not None:
            return self._ask(initial)
        return QFileDialog.getExistingDirectory(self, "Choose folder", initial)

    def _set_folder_status(self, kind: str, text: str) -> None:
        self.folder_status_kind = kind
        colour = palette.OK if kind == "ok" else palette.ERROR
        self.folder_status_label.setStyleSheet(f"color: {colour};")
        self.folder_status_label.setText(text)

    def _on_choose_output_parent(self) -> None:
        """Create the four save locations inside a folder the user picks.

        Overwrites whatever the four fields held; existing folders are reused.
        A failure leaves every field untouched and says why."""
        chosen = self._ask_directory(self.output_parent_edit.text() or str(Path.home()))
        if not chosen:
            return
        try:
            created = folders.create_output_folders(chosen)
        except folders.FolderCreationFailed as exc:
            self._set_folder_status("error", str(exc))
            return
        self.output_parent_edit.setText(chosen)
        for edit, path in zip(self._edits(), created):
            edit.setText(str(path))
        self._set_folder_status("ok", f"✓ Ready — {len(created)} folders created or reused in {chosen}")

    def _browse_for(self, edit: QLineEdit) -> None:
        folder = self._ask_directory(edit.text() or str(Path.home()))
        if folder:
            edit.setText(folder)


class DownloaderPanel(QWidget):
    def __init__(self, parent: Optional[QWidget] = None, *,
                 on_open_settings: Optional[Callable[[], None]] = None) -> None:
        super().__init__(parent)
        self._on_open_settings = on_open_settings
        self.events: queue.Queue = queue.Queue()
        self.stop_flag = threading.Event()
        self.worker_thread: threading.Thread | None = None
        # Suite binding: when set, _save_config hands the four folders to this
        # (the shared settings model, which keeps the read_failed rule).
        self.persist_folders: Optional[Callable[[dict], object]] = None

        self._build_run_page()
        self._build_clients_page()
        self._build_folders_page()
        self._load_config()
        self.refresh_signin()
        self._show_watcher = _ShowWatcher(self.refresh_signin, self)
        self.run_page.installEventFilter(self._show_watcher)

        self.timer = QTimer(self)
        self.timer.setInterval(POLL_MS)
        self.timer.timeout.connect(self._poll_events)
        self.timer.start()

    # --- building --------------------------------------------------------

    def _build_run_page(self) -> None:
        self.run_page, lay = _scroll_page("rdRunPage")

        self.banner = QLabel()
        self.banner.setObjectName("rdBanner")
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(
            f"QLabel#rdBanner {{ background: {palette.NOTICE_BG}; border: 1px solid {palette.WARM};"
            f" border-radius: 8px; padding: 8px 12px; color: {palette.ERROR}; }}")
        self.banner.hide()
        lay.addWidget(self.banner)

        cols = QHBoxLayout()
        cols.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(14)

        # Sign-in: shown, not edited. It lives in Settings now.
        signin = QGroupBox("Reports portal")
        form = QFormLayout(signin)
        form.setContentsMargins(12, 18, 12, 12)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.url_display = QLineEdit()
        self.username_display = QLineEdit()
        self.username_display.setProperty("pii", True)  # blurred in user-guide screenshots
        self.password_display = QLineEdit()
        for w in (self.url_display, self.username_display, self.password_display):
            w.setReadOnly(True)
            w.setFocusPolicy(Qt.NoFocus)
        form.addRow("Site URL", self.url_display)
        form.addRow("Username", self.username_display)
        form.addRow("Password", self.password_display)
        self.open_settings_button = QPushButton("Change in Settings")
        self.open_settings_button.setProperty("link", True)
        self.open_settings_button.setCursor(Qt.PointingHandCursor)
        self.open_settings_button.clicked.connect(self._open_settings)
        form.addRow("", self.open_settings_button)
        left.addWidget(signin)

        self.reports_group = QGroupBox("Reports")
        rl = QVBoxLayout(self.reports_group)
        rl.setContentsMargins(12, 18, 12, 12)
        self.total_effort_check = QCheckBox("Total Effort  (Client Time Dashboard V5)")
        self.momentum_check = QCheckBox("Momentum  (Client Momentum Dashboard V4)")
        self.total_effort_check.setChecked(True)
        self.momentum_check.setChecked(True)
        rl.addWidget(self.total_effort_check)
        rl.addWidget(self.momentum_check)
        left.addWidget(self.reports_group)

        dates = QGroupBox("Dates")
        dl = QFormLayout(dates)
        dl.setContentsMargins(12, 18, 12, 12)
        dl.setVerticalSpacing(8)
        start_default, end_default = _previous_month_range(date.today())
        self.start_picker = self._date_edit(start_default)
        self.end_picker = self._date_edit(end_default)
        dl.addRow("Start date", self.start_picker)
        dl.addRow("End date", self.end_picker)
        left.addWidget(dates)

        self.show_browser_check = QCheckBox("Show browser window")
        self.show_browser_check.setChecked(True)
        left.addWidget(self.show_browser_check)
        left.addStretch(1)

        left_box = QWidget()
        left_box.setLayout(left)
        left_box.setFixedWidth(400)
        left.setContentsMargins(0, 0, 0, 0)
        cols.addWidget(left_box, 0)

        right = QVBoxLayout()
        right.setSpacing(10)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.start_button = QPushButton("Start")
        self.stop_button = QPushButton("Stop")
        # Primary style on purpose: the theme greys a disabled primary button but
        # not a secondary one, and Stop must look unavailable while idle.
        self.stop_button.setEnabled(False)
        for b in (self.start_button, self.stop_button):
            b.setMinimumWidth(110)
            b.setMinimumHeight(34)
        self.start_button.clicked.connect(self._on_start)
        self.stop_button.clicked.connect(self._on_stop)
        actions.addWidget(self.start_button)
        actions.addWidget(self.stop_button)
        actions.addStretch(1)
        right.addLayout(actions)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(f"color: {palette.ERROR};")
        self.error_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        right.addWidget(self.error_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(12)
        right.addWidget(self.progress_bar)
        self.progress_report_label = QLabel("")
        self.progress_client_label = QLabel("Idle")
        self.progress_client_label.setProperty("pii", True)  # blurred in user-guide screenshots
        self.progress_client_label.setStyleSheet(f"color: {palette.MUTED};")
        right.addWidget(self.progress_report_label)
        right.addWidget(self.progress_client_label)

        self.log_group = QGroupBox("Progress log")
        ll = QVBoxLayout(self.log_group)
        ll.setContentsMargins(12, 18, 12, 12)
        ll.setSpacing(8)
        self.log_text = QPlainTextEdit()
        self.log_text.setProperty("pii", True)  # blurred in user-guide screenshots
        self.log_text.setReadOnly(True)
        self.log_text.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.log_text.setMinimumHeight(260)
        ll.addWidget(self.log_text, 1)
        log_buttons = QHBoxLayout()
        log_buttons.setSpacing(8)
        self.copy_button = QPushButton("Copy log")
        self.save_log_button = QPushButton("Save log…")
        self.clear_log_button = QPushButton("Clear log")
        for b, fn in ((self.copy_button, self._copy_log), (self.save_log_button, self._save_log),
                      (self.clear_log_button, self._clear_log)):
            b.setProperty("secondary", True)
            b.clicked.connect(lambda _c=False, f=fn: f())
            log_buttons.addWidget(b)
        log_buttons.addStretch(1)
        ll.addLayout(log_buttons)
        right.addWidget(self.log_group, 1)

        cols.addLayout(right, 1)
        lay.addLayout(cols, 1)

    @staticmethod
    def _date_edit(value: date) -> QDateEdit:
        edit = QDateEdit()
        edit.setCalendarPopup(True)
        edit.setDisplayFormat("yyyy-MM-dd")
        edit.setDate(QDate(value.year, value.month, value.day))
        edit.setMinimumWidth(140)
        return edit

    def _build_clients_page(self) -> None:
        self.clients_page, lay = _scroll_page("rdClientsPage")
        self.client_list = ClientList(on_manage=self._on_manage_clients, rows=14)
        self.client_list.setMaximumWidth(760)
        lay.addWidget(self.client_list, 1)

    def _build_folders_page(self) -> None:
        # The page is its own class so the suite's Settings tab can show a second
        # one. The panel keeps its old attribute names for the same widgets, and
        # the folder dialog still goes through self._ask_directory.
        page = FoldersPage(ask_directory=lambda initial: self._ask_directory(initial))
        self.folders_page = page
        self.save_locations_group = page.save_locations_group
        self.output_parent_edit = page.output_parent_edit
        self.choose_parent_button = page.choose_parent_button
        self.folder_status_label = page.folder_status_label
        self.output_effort_pdf_edit = page.output_effort_pdf_edit
        self.output_effort_excel_edit = page.output_effort_excel_edit
        self.output_momentum_edit = page.output_momentum_edit
        self.output_billing_edit = page.output_billing_edit
        self.browse_buttons = page.browse_buttons


    # --- settings-backed sign-in display ---------------------------------

    def refresh_signin(self) -> None:
        from reporting_suite.settings import secrets, store
        cfg = store.load()
        user = cfg.get("reports_username", "") or ""
        self.url_display.setText(cfg.get("reports_url", "") or "")
        self.username_display.setText(user or "Not set")
        has_pw = bool(user) and bool(secrets.load_password("reports", user))
        self.password_display.setText("From Settings" if has_pw else "Not set")

    def _open_settings(self) -> None:
        if self._on_open_settings is not None:
            self._on_open_settings()

    # --- config ------------------------------------------------------------

    def _load_config(self) -> None:
        try:
            cfg = cfg_mod.load()
        except Exception:                       # noqa: BLE001 - as gui.py: never fatal
            cfg = cfg_mod.Config()
        self.output_effort_pdf_edit.setText(cfg.output_folder_effort_pdf)
        self.output_effort_excel_edit.setText(cfg.output_folder_effort_excel)
        self.output_momentum_edit.setText(cfg.output_folder_momentum)
        self.output_billing_edit.setText(cfg.output_folder_billing)
        self.folders_page.mark_loaded()
        if cfg.load_error:
            self.banner.setText(cfg.load_error)
            self.banner.show()

    def _save_config(self) -> None:
        """Same file as before (%LOCALAPPDATA%\\ReportDownloader\\config.json).

        Only the four folders are this screen's to change. url, username, the
        encrypted password and remember are re-read and written back as they
        were, so the file still reads the way the old app left it."""
        if self.persist_folders is not None:    # the suite: same rules, via the model
            if self.persist_folders(self.folders_page.values()) is False:
                self._set_folder_status("error", NOT_SAVED)     # read_failed: left as it is
            else:
                self.folders_page.mark_loaded()
            return
        try:
            cfg = cfg_mod.load()
        except Exception:                       # noqa: BLE001
            cfg = cfg_mod.Config()
        if cfg.read_failed:     # locked, not corrupt: rewriting would blank the legacy sign-in
            return
        cfg.output_folder_effort_pdf = self.output_effort_pdf_edit.text()
        cfg.output_folder_effort_excel = self.output_effort_excel_edit.text()
        cfg.output_folder_momentum = self.output_momentum_edit.text()
        cfg.output_folder_billing = self.output_billing_edit.text()
        cfg_mod.save(cfg)

    # --- save locations ----------------------------------------------------

    def _ask_directory(self, initial: str) -> str:
        return QFileDialog.getExistingDirectory(self.folders_page, "Choose folder", initial)

    def _ask_save_path(self, default_name: str) -> str:
        path, _filter = QFileDialog.getSaveFileName(
            self.run_page, "Save log", default_name,
            "Log files (*.log);;Text files (*.txt);;All files (*.*)")
        return path

    @property
    def folder_status_kind(self) -> str:
        return self.folders_page.folder_status_kind

    def _set_folder_status(self, kind: str, text: str) -> None:
        self.folders_page._set_folder_status(kind, text)

    def _on_choose_output_parent(self) -> None:
        self.folders_page._on_choose_output_parent()

    def _browse_for(self, edit: QLineEdit) -> None:
        self.folders_page._browse_for(edit)

    def _on_manage_clients(self) -> None:
        dialog = RosterDialog(self.clients_page.window())
        dialog.exec()
        self.client_list.reload()

    # --- Start / Stop ------------------------------------------------------

    @property
    def last_error(self) -> str:
        return self.error_label.text()

    def _set_error(self, text: str) -> None:
        self.error_label.setText(text)

    def _form_values(self) -> dict:
        return dict(
            clients=self.client_list.selected_names(),
            start_date=self.start_picker.date().toPython(),
            end_date=self.end_picker.date().toPython(),
            output_folder_effort_pdf=self.output_effort_pdf_edit.text(),
            output_folder_effort_excel=self.output_effort_excel_edit.text(),
            output_folder_momentum=self.output_momentum_edit.text(),
            output_folder_billing=self.output_billing_edit.text(),
            total_effort=self.total_effort_check.isChecked(),
            momentum=self.momentum_check.isChecked(),
        )

    def _on_start(self) -> None:
        from reporting_suite.settings import secrets, store
        from reporting_suite.settings.url_policy import UrlRejected, check

        self._set_error("")

        if self.client_list._load_error is not None:
            # With an unreadable roster, selected_names() is always [], which
            # validate_clients() cannot tell from an empty selection; the
            # roster's own explanation is the message that helps.
            self._set_error(self.client_list._load_error)
            return

        form = self._form_values()
        reports_kw = dict(total_effort=form["total_effort"], momentum=form["momentum"])
        try:
            validate_inputs(url=_PLACEHOLDER_URL, username=_PLACEHOLDER, password=_PLACEHOLDER, **form)
            parse_reports(**reports_kw)
        except ValidationError as e:
            self._set_error(e.message)
            return

        cfg = store.load()
        self.refresh_signin()
        try:
            url = check("reports", cfg.get("reports_url", ""))
        except UrlRejected as e:
            self._set_error(f"{e} {URL_HINT}")
            self._open_settings()
            return
        username = cfg.get("reports_username", "") or ""
        password = secrets.load_password("reports", username)
        if not username or not password:
            self._set_error(NO_SIGNIN)
            self._open_settings()
            return

        try:
            clients = validate_inputs(url=url, username=username, password=password, **form)
            reports = parse_reports(**reports_kw)
        except ValidationError as e:
            self._set_error(e.message)
            return

        # Playwright and openpyxl are the slowest imports; they are deferred to
        # here, after validation, and the status line explains the pause.
        self.progress_client_label.setText("Starting browser engine…")
        self.progress_client_label.repaint()
        from report_downloader.qt.suite_automation import SuiteAutomation
        from report_downloader.worker import JobSpec

        try:
            self._save_config()
        except OSError as exc:
            self.progress_client_label.setText("Idle")
            self._set_error(f"Could not save the folder settings: {exc}")
            return
        self.stop_flag.clear()
        self._clear_log()
        self.progress_bar.setRange(0, max(len(clients), 1))
        self.progress_bar.setValue(0)

        spec = JobSpec(
            url=url,
            username=username,
            password=password,
            clients=clients,
            reports=reports,
            start_date=form["start_date"],
            end_date=form["end_date"],
            output_dir_effort_pdf=Path(form["output_folder_effort_pdf"]),
            output_dir_effort_excel=Path(form["output_folder_effort_excel"]),
            output_dir_momentum=Path(form["output_folder_momentum"]),
            output_dir_billing=Path(form["output_folder_billing"]),
            headless=not self.show_browser_check.isChecked(),
        )
        del password

        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.worker_thread = start_worker(spec, SuiteAutomation(), self.events, self.stop_flag)

    def _on_stop(self) -> None:
        self.stop_flag.set()
        self.stop_button.setEnabled(False)

    def _poll_events(self) -> None:
        for ev in drain(self.events):
            if isinstance(ev, LogEvent):
                self._append_log(ev.message, level=ev.level)
            elif isinstance(ev, ProgressEvent):
                self.progress_bar.setMaximum(ev.total)
                self.progress_bar.setValue(ev.current)
                if ev.report_total > 1:
                    self.progress_report_label.setText(
                        f"Report {ev.report_current} of {ev.report_total} — {ev.report_label}")
                else:
                    self.progress_report_label.setText(ev.report_label)
                self.progress_client_label.setText(f"Org {ev.current} of {ev.total} — {ev.label}")
            elif isinstance(ev, SummaryEvent):
                self._on_done()

    def _on_done(self) -> None:
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.progress_report_label.setText("")
        self.progress_client_label.setText("Idle")

    # --- log -----------------------------------------------------------------

    def _clear_log(self) -> None:
        self.log_text.clear()

    def _append_log(self, msg: str, *, level: LogLevel = LogLevel.INFO) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] {msg}\n"
        fmt = QTextCharFormat()
        if level == LogLevel.ERROR:
            fmt.setForeground(QColor(palette.LOG_ERROR))
        elif level == LogLevel.WARNING:
            fmt.setForeground(QColor(palette.LOG_WARNING))
        cursor = QTextCursor(self.log_text.document())
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(line, fmt)
        bar = self.log_text.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _copy_log(self) -> None:
        QApplication.clipboard().setText(self.log_text.toPlainText())

    def _save_log(self) -> None:
        default_name = f"report_downloader_{datetime.now():%Y%m%d_%H%M%S}.log"
        path = self._ask_save_path(default_name)
        if not path:
            return
        target = Path(path)
        if not target.suffix:
            target = target.with_suffix(".log")         # Tk's defaultextension=".log"
        target.write_text(self.log_text.toPlainText(), encoding="utf-8")

    # --- test seam -----------------------------------------------------------

    def set_test_state(self, *, clients: list[str], parent_dir) -> None:
        """Tests only: a roster of `clients` (all ticked) and the four folders in parent_dir."""
        roster.save_roster([roster.ClientEntry(n, True) for n in clients])
        self.client_list.reload()
        for edit, path in zip((self.output_effort_pdf_edit, self.output_effort_excel_edit,
                               self.output_momentum_edit, self.output_billing_edit),
                              folders.create_output_folders(parent_dir)):
            edit.setText(str(path))
