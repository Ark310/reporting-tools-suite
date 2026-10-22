"""Settings tab: portal sign-in (keyring-backed), legacy import, per-app settings.

Passwords go straight from the password field to Windows Credential Manager and
the field is cleared. They are never written to a file, logged, shown, or put
into an on-screen message. Sign-in tests run on a worker thread; results come
back to the GUI thread through a queued signal.
"""
from __future__ import annotations

import tempfile
import threading
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from reporting_suite.auth import progress
from reporting_suite.settings import migrate, secrets, store
from reporting_suite.settings.url_policy import UrlRejected, check
from reporting_suite.shell.signin_status import SignInStatus
from reporting_suite.shell.theme import PALETTE

TITLES = {"support": "Support portal", "reports": "Reports portal"}
ACCENT = {"support": PALETTE["brand"], "reports": PALETTE["warm"]}
SAVED_TEXT = "Password saved in Windows Credential Manager"
SAVED_PLACEHOLDER = "•••••••• saved"
ERROR_RED = "#c0392b"
REDACTED = "••••"


def has_credentials(portal: str) -> bool:
    user = store.load().get(f"{portal}_username", "") or ""
    return bool(user) and bool(secrets.load_password(portal, user))


class RedirectRejected(RuntimeError):
    """The Reports portal redirected off the allowed host before sign-in."""


def _scrub(text: str, password: str) -> str:
    return text.replace(password, REDACTED) if password else text


def friendly_error(exc: BaseException, password: str = "") -> str:
    """Operator-facing text for a failed sign-in. Never carries the password."""
    from reporting_suite.auth.broker import SignInCancelled
    from reporting_suite.auth.portals import CredentialsMissing
    name = type(exc).__name__
    if isinstance(exc, CredentialsMissing):
        msg = "No sign-in is saved for this portal. Enter your username and password, then press Save."
    elif isinstance(exc, SignInCancelled):
        msg = "Sign-in was cancelled: no verification code was entered."
    elif isinstance(exc, RedirectRejected):
        msg = "The Reports portal redirected to an address that is not allowed."
    elif isinstance(exc, UrlRejected):
        msg = str(exc)                       # our own fixed text: "Not an allowed … address."
    elif name == "LoginFailed":
        detail = str(exc).strip()
        msg = "The portal did not accept the sign-in." + (f" {detail}" if detail else "")
    elif name == "SessionRejected":
        msg = str(exc)
    else:
        msg = f"Sign-in failed ({name}). Check the address and your connection, then try again."
    return _scrub(msg, password)


def _muted(text: str, size: str = "9pt") -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet(f"color: {PALETTE['muted']}; font-size: {size};")
    return lab


def _card() -> QFrame:
    f = QFrame()
    f.setProperty("card", True)
    return f


class _Chip(QFrame):
    def __init__(self, color: str):
        super().__init__()
        self.setFixedSize(10, 10)
        self.setStyleSheet(f"background: {color}; border-radius: 5px; border: none;")


class _Relay(QObject):
    """Lives on the GUI thread; workers emit, the section's slot runs on the GUI thread."""
    finished = Signal(bool, str)
    signed_out = Signal()


class PortalSection(QFrame):
    saved = Signal(str)

    def __init__(self, portal: str, cfg: dict, broker: Callable[[], object], parent=None):
        super().__init__(parent)
        self.setProperty("card", True)
        self.portal = portal
        self._broker = broker
        self._busy = False
        self._relay = _Relay(self)
        self._relay.finished.connect(self._on_finished)
        self._relay.signed_out.connect(self._on_signed_out)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(_Chip(ACCENT[portal]), 0, Qt.AlignVCenter)
        self.title = QLabel(TITLES[portal])
        self.title.setStyleSheet(f"font-size: 12pt; font-weight: 600; color: {PALETTE['brand_deep']};")
        head.addWidget(self.title)
        head.addStretch(1)
        self.session = QLabel()
        self.session.setProperty("pill", True)
        head.addWidget(self.session)
        lay.addLayout(head)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.url = QLineEdit(cfg.get(f"{portal}_url", ""))
        self.username = QLineEdit(cfg.get(f"{portal}_username", ""))
        self.username.setProperty("pii", True)  # blurred in user-guide screenshots
        self.username.setPlaceholderText("Your own portal username")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        for w in (self.url, self.username, self.password):
            w.setMinimumHeight(32)
        for text, w in (("Address", self.url), ("Username", self.username),
                        ("Password", self.password)):
            lab = QLabel(text)
            lab.setStyleSheet(f"color: {PALETTE['muted']}; font-weight: 600;")
            form.addRow(lab, w)
        lay.addLayout(form)

        self.status = QLabel()
        lay.addWidget(self.status)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.save_button = QPushButton("Save")
        self.test_button = QPushButton("Test sign-in")
        self.test_button.setProperty("secondary", True)
        self.signout_button = QPushButton("Sign out of this session")
        self.signout_button.setProperty("secondary", True)
        for b in self.buttons():
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(32)
            row.addWidget(b)
        lay.addLayout(row)
        self.signin_status = SignInStatus(portal)
        lay.addWidget(self.signin_status)

        self.result = QLabel()
        self.result.setWordWrap(True)
        self.result.setStyleSheet(f"color: {PALETTE['ok']}; font-weight: 600;")
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet(f"color: {ERROR_RED};")
        lay.addWidget(self.result)
        lay.addWidget(self.error)
        lay.addStretch(1)

        self.save_button.clicked.connect(self.save)
        self.test_button.clicked.connect(self.test_sign_in)
        self.signout_button.clicked.connect(self.sign_out)
        self.password.returnPressed.connect(self.save)
        self._clear_messages()
        self.refresh()
        self.set_session(False)

    # -- display ----------------------------------------------------------
    def buttons(self) -> list[QPushButton]:
        return [self.save_button, self.test_button, self.signout_button]

    def _clear_messages(self) -> None:
        for lab in (self.result, self.error):
            lab.clear()
            lab.hide()

    def _fail(self, text: str) -> None:
        self.result.clear(); self.result.hide()
        self.error.setText(text); self.error.show()

    def _ok(self, text: str) -> None:
        self.error.clear(); self.error.hide()
        self.result.setText(text); self.result.show()

    def refresh(self) -> None:
        """Status line and placeholder from the vault; the password field stays empty."""
        user = self.username.text().strip()
        saved = bool(user) and bool(secrets.load_password(self.portal, user))
        if saved:
            self.status.setText(SAVED_TEXT)
            self.status.setStyleSheet(f"color: {PALETTE['ok']}; font-size: 9pt;")
            self.password.setPlaceholderText(SAVED_PLACEHOLDER)
        else:
            self.status.setText("No password saved on this PC yet")
            self.status.setStyleSheet(f"color: {PALETTE['muted']}; font-size: 9pt;")
            self.password.setPlaceholderText("Enter your password")

    def load_from(self, cfg: dict) -> None:
        self.url.setText(cfg.get(f"{self.portal}_url", ""))
        self.username.setText(cfg.get(f"{self.portal}_username", ""))
        self.password.clear()
        self.refresh()

    def set_session(self, signed_in: bool) -> None:
        self.session.setText("Signed in this session" if signed_in else "Not signed in")
        self.session.setStyleSheet(
            f"color: {PALETTE['ok'] if signed_in else PALETTE['muted']};")

    # -- actions ----------------------------------------------------------
    def _dirty(self) -> bool:
        cfg = store.load()
        return (self.url.text().strip() != cfg.get(f"{self.portal}_url", "")
                or self.username.text().strip() != cfg.get(f"{self.portal}_username", ""))

    def save(self) -> bool:
        self._clear_messages()
        p = self.portal
        try:
            url = check(p, self.url.text())
        except UrlRejected as e:
            self._fail(str(e))
            return False
        user = self.username.text().strip()
        if not user:
            self._fail("Enter your username.")
            return False
        typed = self.password.text()
        if typed:
            ok = secrets.save_password(p, user, typed)
            self.password.clear()
            del typed
            if not ok:
                self._fail("Windows Credential Manager did not accept the password. Nothing was saved.")
                self.refresh()
                return False
            changed_secret = True
        elif secrets.load_password(p, user):
            changed_secret = False
        else:
            self._fail("Enter the password for this username.")
            return False
        cfg = store.load()
        cfg.pop("_load_error", None)
        old_user, old_url = cfg.get(f"{p}_username", ""), cfg.get(f"{p}_url", "")
        if old_user and old_user != user:
            secrets.forget(p, old_user)
        cfg[f"{p}_url"], cfg[f"{p}_username"] = url, user
        store.save(cfg)
        self.url.setText(url)
        self.username.setText(user)
        self.refresh()
        if changed_secret or old_user != user or old_url != url:
            self._drop_session()
        self._ok("Saved.")
        self.saved.emit(p)
        return True

    def _drop_session(self) -> None:
        b = self._broker()
        if b is None:
            return
        def work():
            try:
                st = b.peek(self.portal)
                if st is not None:
                    b.invalidate(self.portal, st)
            except Exception:
                pass
        threading.Thread(target=work, name=f"{self.portal}-drop", daemon=True).start()

    def test_sign_in(self) -> None:
        if self._busy:
            return
        if self.password.text() or self._dirty():
            if not self.save():
                return
        self._clear_messages()
        self._busy = True
        self.test_button.setEnabled(False)
        self.test_button.setText("Signing in…")
        broker = self._broker()
        portal = self.portal
        relay = self._relay

        def work():
            try:
                if portal == "support":
                    _test_support(broker)       # the broker reports its own progress
                else:
                    progress.emit(portal, "signing_in")
                    _test_reports(broker)
                    progress.emit(portal, "signed_in")
                relay.finished.emit(True, "Signed in ✓")
            except BaseException as e:      # noqa: BLE001 - every failure is reported
                cfg = store.load()
                pw = secrets.load_password(portal, cfg.get(f"{portal}_username", ""))
                msg = friendly_error(e, pw)
                del pw
                if portal != "support":
                    progress.emit(portal, "failed", msg)
                relay.finished.emit(False, msg)

        threading.Thread(target=work, name=f"{portal}-test-sign-in", daemon=True).start()

    def _on_finished(self, ok: bool, msg: str) -> None:
        self._busy = False
        self.test_button.setEnabled(True)
        self.test_button.setText("Test sign-in")
        (self._ok if ok else self._fail)(msg)

    def sign_out(self) -> None:
        self._clear_messages()
        b = self._broker()
        if b is None:
            self._ok("Signed out of this session.")
            return
        relay = self._relay

        def work():
            try:
                st = b.peek(self.portal)
                if st is not None:
                    b.invalidate(self.portal, st)
            finally:
                relay.signed_out.emit()
        threading.Thread(target=work, name=f"{self.portal}-sign-out", daemon=True).start()

    def _on_signed_out(self) -> None:
        self._ok("Signed out of this session.")


def _test_support(broker) -> None:
    if broker is None:
        raise RuntimeError("sign-in is not available")
    st = broker.peek("support")
    if st is not None:
        broker.invalidate("support", st)
    broker.get_state("support")


def _test_reports(broker) -> None:
    from reporting_suite.auth import hooks
    from reporting_suite.auth.portals import CredentialsMissing
    from report_downloader.automation import browser as rb
    cfg = store.load()
    base = check("reports", cfg["reports_url"])
    user = cfg.get("reports_username", "")
    pw = secrets.load_password("reports", user)
    if not user or not pw:
        raise CredentialsMissing("Reports portal sign-in is not set up. Open Settings.")
    if broker is not None:
        st = broker.peek("reports")
        if st is not None:
            broker.invalidate("reports", st)
    with tempfile.TemporaryDirectory(prefix="suite-signin-") as tmp:
        with rb.launch(headless=True, downloads_dir=Path(tmp)) as (_browser, context, page):
            page.goto(base, wait_until="load")
            try:
                check("reports", page.url)      # a redirect must not carry the password off-host
            except UrlRejected:
                raise RedirectRejected() from None
            if not rb.is_login_screen(page, wait_ms=15_000):
                raise rb.LoginFailed("The Reports portal did not show its sign-in page.")
            rb.login(page, username=user, password=pw)
            del pw
            hooks.capture("reports", context)


class ImportDialog(QDialog):
    """Confirmation listing what would be imported: sources and usernames only."""

    def __init__(self, items: list, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import sign-in")
        self.setMinimumWidth(460)
        self._items = list(items)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)
        h = QLabel("Import sign-in from the old separate apps")
        h.setStyleSheet(f"font-size: 12pt; font-weight: 600; color: {PALETTE['brand_deep']};")
        lay.addWidget(h)
        lay.addWidget(_muted("These sign-ins were found on this PC. The ticked ones will be copied "
                             "into the suite's own Windows Credential Manager entries. One sign-in "
                             "per portal.", "10pt"))
        self.checks: list[QCheckBox] = []
        taken = set()
        for it in self._items:
            cb = QCheckBox(f"{it.source}  →  {TITLES[it.portal]}, username {it.username}")
            cb.setChecked(it.portal not in taken)
            taken.add(it.portal)
            cb.toggled.connect(lambda on, c=cb: self._exclusive(c, on))
            self.checks.append(cb)
            lay.addWidget(cb)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("secondary", True)
        ok = QPushButton("Import")
        ok.setDefault(True)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addSpacing(6)
        lay.addLayout(row)

    def _exclusive(self, cb: QCheckBox, on: bool) -> None:
        if not on:
            return
        portal = self._items[self.checks.index(cb)].portal
        for other, it in zip(self.checks, self._items):
            if other is not cb and it.portal == portal:
                other.setChecked(False)

    def selected(self) -> list:
        return [it for cb, it in zip(self.checks, self._items) if cb.isChecked()]


class SettingsTab(QWidget):
    def __init__(self, broker=None, cfg: Optional[dict] = None, parent=None):
        super().__init__(parent)
        self.broker = broker
        cfg = cfg if cfg is not None else store.load()
        self.app_sections: dict[str, QFrame] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)
        body = QWidget()
        body.setObjectName("settingsRoot")
        body.setStyleSheet(f"QWidget#settingsRoot {{ background: {PALETTE['surface']}; }}")
        scroll.setStyleSheet(f"QScrollArea#settingsScroll {{ background: {PALETTE['surface']}; border: none; }}")
        scroll.setWidget(body)
        center = QHBoxLayout(body)
        center.setContentsMargins(24, 24, 24, 24)
        column = QWidget()
        column.setMaximumWidth(1120)
        column.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        center.addStretch(0)
        center.addWidget(column, 1)
        center.addStretch(0)
        lay = QVBoxLayout(column)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        h = QLabel("Settings")
        h.setStyleSheet(f"font-size: 16pt; font-weight: 600; color: {PALETTE['brand_deep']};")
        lay.addWidget(h)
        lay.addWidget(_muted("Your own sign-in for each portal. Passwords are kept in Windows "
                             "Credential Manager on this PC, never in a file.", "10pt"))

        lay.addWidget(self._build_banner())

        row = QHBoxLayout()
        row.setSpacing(16)
        self.support = PortalSection("support", cfg, lambda: self.broker)
        self.reports = PortalSection("reports", cfg, lambda: self.broker)
        self.sections = {"support": self.support, "reports": self.reports}
        for sec in (self.support, self.reports):
            sec.saved.connect(lambda _p: self.banner.hide())
        row.addWidget(self.support, 1)
        row.addWidget(self.reports, 1)
        lay.addLayout(row)

        lay.addWidget(self._build_import())

        lay.addWidget(self._heading("App settings"))
        self._apps_box = QVBoxLayout()
        self._apps_box.setSpacing(12)
        self._apps_empty = _muted("Each app's own settings appear here.", "10pt")
        self._apps_box.addWidget(self._apps_empty)
        lay.addLayout(self._apps_box)
        lay.addStretch(1)

    @staticmethod
    def _heading(text: str) -> QLabel:
        lab = QLabel(text)
        lab.setStyleSheet(f"font-size: 12pt; font-weight: 600; color: {PALETTE['brand_deep']};")
        return lab

    def _build_banner(self) -> QFrame:
        b = QFrame()
        b.setObjectName("welcomeBanner")
        b.setStyleSheet(
            f"QFrame#welcomeBanner {{ background: #fbf1ea; border: 1px solid {PALETTE['warm']};"
            " border-radius: 12px; } QFrame#welcomeBanner QLabel { background: transparent; border: none; }")
        lay = QVBoxLayout(b)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(4)
        self.banner_title = QLabel("Welcome — set up sign-in")
        self.banner_title.setStyleSheet(f"font-size: 12pt; font-weight: 600; color: {PALETTE['brand_deep']};")
        text = QLabel("Enter your own Support portal and Reports portal sign-in below and press "
                      "Save. If you used the old separate apps on this PC, you can import their "
                      "sign-in instead.")
        text.setWordWrap(True)
        self.banner_error = QLabel()
        self.banner_error.setWordWrap(True)
        self.banner_error.setStyleSheet(f"color: {ERROR_RED};")
        self.banner_error.hide()
        lay.addWidget(self.banner_title)
        lay.addWidget(text)
        lay.addWidget(self.banner_error)
        self.banner = b
        b.hide()
        return b

    def _build_import(self) -> QFrame:
        card = _card()
        lay = QHBoxLayout(card)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(16)
        col = QVBoxLayout()
        col.setSpacing(4)
        t = QLabel("Moving from the old separate apps?")
        t.setStyleSheet("font-weight: 600; font-size: 11pt;")
        col.addWidget(t)
        col.addWidget(_muted("Copies the sign-in saved by Weekly Time Ledger, Incident Reports, "
                             "Resource Matrix or Report Downloader. You confirm what is copied first.",
                             "9pt"))
        self.import_result = QLabel()
        self.import_result.setWordWrap(True)
        self.import_result.hide()
        col.addWidget(self.import_result)
        lay.addLayout(col, 1)
        self.import_button = QPushButton("Import sign-in from the old separate apps…")
        self.import_button.setProperty("secondary", True)
        self.import_button.setCursor(Qt.PointingHandCursor)
        self.import_button.setMinimumHeight(32)
        self.import_button.clicked.connect(lambda: self.run_import())
        lay.addWidget(self.import_button, 0, Qt.AlignVCenter)
        return card

    # -- public -------------------------------------------------------------
    def set_broker(self, broker) -> None:
        self.broker = broker

    def section(self, portal: str) -> PortalSection:
        return self.sections[portal]

    def show_welcome(self, error: str = "") -> None:
        self.banner_error.setText(error)
        self.banner_error.setVisible(bool(error))
        self.banner.show()

    def add_app_section(self, title: str, widget: QWidget) -> None:
        card = _card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)
        t = QLabel(title)
        t.setStyleSheet(f"font-weight: 600; font-size: 11pt; color: {PALETTE['brand_deep']};")
        lay.addWidget(t)
        lay.addWidget(widget)
        self._apps_empty.hide()
        self._apps_box.addWidget(card)
        self.app_sections[title] = card

    def run_import(self, confirm: Optional[Callable[[list], list]] = None) -> None:
        self.import_result.hide()
        items = migrate.find_legacy()
        if not items:
            self._import_note("No sign-in from the old apps was found on this PC.", ok=False)
            return
        if confirm is None:
            dlg = ImportDialog(items, self)
            chosen = dlg.selected() if dlg.exec() == QDialog.Accepted else []
        else:
            chosen = confirm(items)
        if not chosen:
            self._import_note("Nothing was imported.", ok=False)
            return
        done, failed = [], []
        for it in chosen:
            (done if migrate.import_legacy(it) else failed).append(it)
        cfg = store.load()
        for it in done:
            sec = self.sections[it.portal]
            sec.load_from(cfg)
            sec._drop_session()
        parts = [f"{TITLES[i.portal]} ({i.username})" for i in done]
        msg = ("Imported: " + ", ".join(parts) + "." if parts else "")
        if failed:
            msg += (" " if msg else "") + "Could not import: " + ", ".join(
                f"{TITLES[i.portal]} ({i.username})" for i in failed) + "."
        self._import_note(msg, ok=not failed)
        if done:
            self.banner.hide()

    def _import_note(self, text: str, ok: bool) -> None:
        self.import_result.setText(text)
        self.import_result.setStyleSheet(
            f"color: {PALETTE['ok'] if ok else PALETTE['muted']}; font-weight: 600;")
        self.import_result.show()
