"""Refresh from the portal, without freezing the window.

The scrape runs on a worker thread. Doing it on the UI thread would leave the
app unpainted for the duration, which Windows reports as "not responding" — a
working app that looks crashed is worse than a slow one that looks busy.

Two-factor makes that threading arrangement do real work. The portal's code
expires in 30 seconds, so it has to be asked for at the moment the portal wants
it, mid-scrape, from a background thread — and Qt forbids touching a dialog
from anywhere but the UI thread. The worker therefore emits a signal and waits;
the UI thread shows the prompt and hands the answer back.

When it finishes the window reloads and says so, listing anything that went
wrong. A refresh that changes every number on screen without a word is how
someone ends up reading last week's figures believing they are today's.
"""
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox,
                               QFormLayout, QInputDialog, QLabel, QLineEdit,
                               QMessageBox, QProgressDialog, QVBoxLayout)

from rmx.portal.scrape import TEAM_WISE_V2
from rmx.store import creds

# The corrected copy, not the original. It holds a rolling year with one row
# per person per month, which is what makes past and future months answerable;
# the original is hardcoded to the current month and carries three arithmetic
# faults (Onshore holidays charged to everyone, LateIn/EarlyOut counted as a
# full day off, and duplicate leave rows inflating the working-day count).
#
# These are free text handed to the portal's own search box, and the first
# name here shares a prefix with the ORIGINAL "Team wise report" that sits in
# the same list. A loose match there would export the wrong report under the
# right filename and the app would read it as truth, so the guard lives at the
# other end: rmx/portal/scrape.export_report now refuses unless exactly one
# row matches AND that row's text names the report.
REPORTS = [
    # v2: same figures as v1 in a quarter of the time. v1 is downloaded
    # instead if v2 fails (rmx/portal/scrape.FALLBACKS).
    TEAM_WISE_V2,
    "Time Ledger Review (YTD)",
]


class SignInDialog(QDialog):
    """Username and password, pre-filled from the vault when remembered."""

    def __init__(self, username: str = "", password: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sign in to the portal")
        self.setMinimumWidth(400)

        self.username = QLineEdit(username)
        self.password = QLineEdit(password)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.remember = QCheckBox("Remember this sign-in on this computer")
        self.remember.setChecked(bool(password))

        note = QLabel(
            "Saved in the Windows Credential Manager, encrypted against your "
            "Windows account. It is never written to a file or included in "
            "any log. You will still be asked for your authenticator code.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #6b7280;")

        form = QFormLayout(self)
        form.addRow("Username", self.username)
        form.addRow("Password", self.password)
        form.addRow("", self.remember)
        form.addRow(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

        # Straight to the password when the username is already known.
        (self.password if username else self.username).setFocus()


class PortalWorker(QThread):
    """Runs the scrape off the UI thread, asking for a code when the portal does."""

    step = Signal(str)
    # Carries why the last code was refused as well as the attempt number.
    # Without it the prompt could only guess, and told someone who had simply
    # been slow that they had mistyped.
    needs_code = Signal(int, str)
    done = Signal(object)

    def __init__(self, username: str, password: str, into: Path, parent=None):
        super().__init__(parent)
        self._username = username
        self._password = password
        self._into = into
        self._code: str | None = None
        self._code_ready = threading.Event()

    def supply_code(self, code: str | None) -> None:
        """Called from the UI thread once the operator has answered."""
        self._code = code
        self._code_ready.set()

    def _ask_for_code(self, attempt: int, reason: str = "") -> str | None:
        """Block this worker until the UI thread returns a code.

        The wait is bounded. Without a timeout a dialog that never gets
        answered would leave this thread parked forever and the app unable to
        close cleanly.
        """
        self._code_ready.clear()
        self.needs_code.emit(attempt, reason)
        if not self._code_ready.wait(timeout=300):
            return None
        return self._code

    def run(self) -> None:
        # Runs on this QThread, never the UI thread: attach_support can block
        # for minutes while the suite's sign-in waits for a two-factor code.
        from rmx.portal.browser import PortalBrowser
        from rmx.portal.scrape import ScrapeResult, fetch_all
        from reporting_suite.auth.hooks import attach_support
        from reporting_suite.settings import store
        from reporting_suite.settings.url_policy import check

        result = ScrapeResult()
        try:
            self.step.emit("Starting Chrome…")
            with PortalBrowser(base=store.load()["support_url"],
                               headless=True) as browser:
                self.step.emit("Signing in…")
                # The suite's shared Support-portal session (Settings tab).
                attach_support(browser.context, check("support", browser.base))

                self.step.emit("Reading holidays, leave and the user list…")
                result = fetch_all(browser, REPORTS, self._into)
        except Exception as problem:
            # The password must never reach a message box or a log.
            result.problems.append(f"{type(problem).__name__}: {problem}")
        self.done.emit(result)


def refresh_from_portal(window) -> None:
    """Sign in, fetch, reload, then say what happened."""
    # Sign-in is the suite's shared Support-portal session, set up once in
    # Settings; this app no longer asks for its own username and password.
    from reporting_suite.settings.settings_tab import has_credentials
    if not has_credentials("support"):
        QMessageBox.information(
            window, "Sign in",
            "Set up your support portal sign-in in Settings first.")
        getattr(window, "suite_show_settings", lambda: None)()
        return

    progress = QProgressDialog("Connecting to the portal…", None, 0, 0, window)
    progress.setWindowTitle("Refreshing from the portal")
    progress.setMinimumDuration(0)
    progress.setCancelButton(None)
    progress.setMinimumWidth(440)
    progress.show()

    worker = PortalWorker("", "", Path(window.settings.resolved_data_folder()), window)

    def on_step(message: str) -> None:
        progress.setLabelText(message)

    def on_needs_code(attempt: int, reason: str = "") -> None:
        """Ask for the authenticator code, on the UI thread where it is legal."""
        progress.setLabelText("Waiting for your authenticator code…")
        prompt = ("Enter the 6-digit code from your authenticator app."
                  if attempt == 1 else
                  f"That code was not accepted (attempt {attempt}): {reason}.\n"
                  f"Codes expire after 30 seconds — enter the newest one.")
        code, said_ok = QInputDialog.getText(
            window, "Two-factor verification", prompt, QLineEdit.EchoMode.Normal)
        worker.supply_code(code.strip() if said_ok else None)
        progress.setLabelText("Verifying…")

    def on_done(result) -> None:
        progress.close()
        window._portal_worker = None
        if result.ok:
            window.apply_portal_result(result)
        _report(window, result)

    worker.step.connect(on_step)
    # Queued so the dialog is built on the UI thread, never the worker's.
    worker.needs_code.connect(on_needs_code, Qt.ConnectionType.QueuedConnection)
    worker.done.connect(on_done)
    window._portal_worker = worker      # a running QThread must not be collected
    worker.start()


def forget_sign_in(window) -> None:
    """Drop the saved credentials, on request."""
    username = creds.load_username()
    if not creds.is_remembered(username):
        QMessageBox.information(window, "Saved sign-in",
                                "There is no saved sign-in on this computer.")
        return
    creds.forget(username)
    QMessageBox.information(
        window, "Saved sign-in",
        f"The saved sign-in for {username} has been removed from this "
        f"computer. You will be asked for it on the next refresh.")


def _report(window, result) -> None:
    """One message, whatever happened. Success is stated, not implied."""
    if not result.ok:
        QMessageBox.critical(
            window, "Refresh failed",
            "Nothing was fetched from the portal.\n\n"
            + "\n".join(result.problems[:8] or ["No detail was reported."]))
        return

    lines = [
        f"Holidays: {len(result.holidays)} calendar entries",
        f"Leave: {len(result.leave)} records",
        f"People: {len(result.users)} on the portal",
        f"Reports downloaded: {len(result.exports)}",
    ]
    for name, path in result.exports.items():
        lines.append(f"   {name} → {Path(path).name}")

    box = QMessageBox(window)
    box.setWindowTitle("Refresh complete")
    if result.problems:
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText("The latest data is loaded, but some things need a look.")
        box.setDetailedText("\n".join(result.problems))
    else:
        box.setIcon(QMessageBox.Icon.Information)
        box.setText("The latest data is loaded and the matrix has been filled in.")
    box.setInformativeText("\n".join(lines))
    box.exec()
