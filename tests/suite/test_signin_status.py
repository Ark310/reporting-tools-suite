import threading
import time

import pytest
from PySide6.QtCore import QObject, Signal

from reporting_suite.auth import progress
from reporting_suite.auth.broker import SessionBroker, SignInCancelled
from reporting_suite.auth.code_prompt import GuiCodeProvider
from reporting_suite.auth.portals import CredentialsMissing
from reporting_suite.shell.signin_status import SignInStatus


def _events(b):
    ev = []
    b.on_progress.append(lambda p, s, d: ev.append((p, s, d)))
    return ev


def test_broker_emits_signing_in_then_signed_in():
    b = SessionBroker({"support": lambda: {"cookies": [], "origins": []}})
    ev = _events(b)
    b.get_state("support")
    assert ev == [("support", "signing_in", ""), ("support", "signed_in", "")]
    b.get_state("support")
    assert len(ev) == 2                       # cached: nothing new


def test_broker_emits_cancelled():
    def cancel(): raise SignInCancelled()
    b = SessionBroker({"support": cancel})
    ev = _events(b)
    with pytest.raises(SignInCancelled):
        b.get_state("support")
    assert [e[1] for e in ev] == ["signing_in", "cancelled"]


def test_broker_emits_failed_with_friendly_text():
    def bad(): raise CredentialsMissing("x")
    b = SessionBroker({"support": bad})
    ev = _events(b)
    with pytest.raises(CredentialsMissing):
        b.get_state("support")
    assert ev[-1][1] == "failed" and "No sign-in is saved" in ev[-1][2]


def test_callbacks_run_without_the_lock():
    b = SessionBroker({"support": lambda: {"cookies": [], "origins": []}})
    seen = []

    def cb(portal, state, detail):
        done = threading.Event()
        def other():                       # needs the portal lock if it were held
            b._lock(portal).acquire(); b._lock(portal).release(); done.set()
        threading.Thread(target=other, daemon=True).start()
        seen.append(done.wait(2) and b.peek(portal) is None or state == "signed_in")
    b.on_progress.append(cb)
    b.get_state("support")
    assert seen and all(seen)


def test_shared_progress_helper_reaches_listeners():
    got = []
    cb = lambda p, s, d: got.append((p, s, d))
    progress.on_progress.append(cb)
    try:
        progress.emit("reports", "signing_in")
        progress.on_progress.insert(0, lambda *a: 1 / 0)    # a bad listener is harmless
        progress.emit("reports", "failed", "nope")
    finally:
        progress.on_progress[:] = [c for c in progress.on_progress if c is not cb and c.__name__ != "<lambda>"]
    assert got == [("reports", "signing_in", ""), ("reports", "failed", "nope")]


def test_code_provider_reports_waiting_and_submitted(qapp):
    seen = []
    p = GuiCodeProvider(auto_answer=lambda a, r: "123456", progress=seen.append)
    assert p(1) == "123456"
    assert seen == ["waiting_code", "code_submitted"]
    seen.clear()
    p2 = GuiCodeProvider(auto_answer=lambda a, r: None, progress=seen.append)
    assert p2(1) is None and seen == ["waiting_code"]


def test_status_texts(qapp):
    w = SignInStatus("support")
    w.set_state("signing_in")
    assert w.text() == "Signing in to Support portal…" and w.spinner.running and not w.isHidden()
    w.set_state("waiting_code")
    assert w.text() == "Waiting for your 2-factor code…" and w.spinner.running
    w.set_state("code_submitted")
    assert w.text() == "Checking your code…" and w.spinner.running
    w.set_state("signed_in")
    assert w.text() == "Signed in ✓" and not w.spinner.running
    w.set_state("failed", "bad password")
    assert w.text() == "Sign-in failed: bad password" and not w.spinner.running
    assert SignInStatus("reports").label is not None
    r = SignInStatus("reports"); r.set_state("signing_in")
    assert r.text() == "Signing in to Reports portal…"


def test_status_returns_to_idle_on_cancel(qapp):
    w = SignInStatus("support")
    w.set_state("signing_in")
    w.set_state("cancelled")
    assert w.text() == "Sign-in cancelled" and not w.spinner.running
    w._hide_timer.timeout.emit()
    assert w.isHidden() and w.text() == ""


def test_signed_in_hides_after_timer(qapp):
    w = SignInStatus("support")
    w.set_state("signed_in")
    assert w._hide_timer.isActive() and w._hide_timer.interval() == 3000


def test_worker_thread_progress_reaches_widget_via_bridge(qapp):
    from reporting_suite.__main__ import _SessionBridge
    from PySide6.QtWidgets import QWidget
    from reporting_suite.shell.home_tab import HomeTab

    class Win(QWidget):
        def __init__(self):
            super().__init__()
            self.home = HomeTab()
            from types import SimpleNamespace
            self.settings = SimpleNamespace(sections={})
    win = Win()
    bridge = _SessionBridge(win)
    t = threading.Thread(target=lambda: bridge.progress("support", "waiting_code", ""))
    t.start(); t.join()
    qapp.processEvents()
    assert win.home.signin_status("support").text() == "Waiting for your 2-factor code…"
