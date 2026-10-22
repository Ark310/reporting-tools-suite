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
    held = {}
    def cb(portal, state, detail):
        lk = b._lock(portal)
        got = lk.acquire(blocking=False)    # free only if the broker is not holding it
        if got:
            lk.release()
        held[state] = not got
    b.on_progress.append(cb)
    b.get_state("support")
    assert held == {"signing_in": True, "signed_in": False}   # outcome is after unlock


def test_shared_progress_helper_reaches_listeners():
    got = []
    good = lambda p, s, d: got.append((p, s, d))
    def bad(*a):
        raise ZeroDivisionError
    progress.on_progress.extend([bad, good])
    try:
        progress.emit("reports", "signing_in")
        progress.emit("reports", "failed", "nope")
    finally:
        progress.on_progress.remove(bad)
        progress.on_progress.remove(good)
    assert got == [("reports", "signing_in", ""), ("reports", "failed", "nope")]


def test_waiter_does_not_announce_and_shares_failure():
    started, release = threading.Event(), threading.Event()
    def slow():
        started.set(); release.wait(2); raise CredentialsMissing("x")
    b = SessionBroker({"support": slow})
    ev = _events(b)
    errs = []
    def call():
        try: b.get_state("support")
        except CredentialsMissing as e: errs.append(e)
    t1 = threading.Thread(target=call); t1.start()
    assert started.wait(2)
    t2 = threading.Thread(target=call); t2.start()
    time.sleep(0.2)
    release.set(); t1.join(); t2.join()
    states = [e[1] for e in ev]
    assert states.count("signing_in") == 1          # the waiter stayed quiet
    assert states.count("failed") == 2 and len(errs) == 2


def test_base_exception_reports_failed():
    def boom(): raise KeyboardInterrupt()
    b = SessionBroker({"support": boom})
    ev = _events(b)
    with pytest.raises(KeyboardInterrupt):
        b.get_state("support")
    assert ev[-1][1] == "failed"


def test_failed_is_sent_even_if_friendly_text_breaks(monkeypatch):
    import reporting_suite.auth.errors as errors
    monkeypatch.setattr(errors, "friendly_error", lambda *a, **k: 1 / 0)
    def bad(): raise RuntimeError("orig")
    b = SessionBroker({"support": bad})
    ev = _events(b)
    with pytest.raises(RuntimeError, match="orig"):
        b.get_state("support")
    assert ev[-1][1] == "failed"


def test_auth_errors_module_is_qt_free():
    import subprocess, sys
    r = subprocess.run([sys.executable, "-c",
        "import sys, reporting_suite.auth.errors, reporting_suite.auth.broker; "
        "sys.exit(any(m.startswith('PySide6') for m in sys.modules))"], capture_output=True)
    assert r.returncode == 0


def test_suite_automation_login_failure_emits_failed_without_password(monkeypatch):
    from report_downloader.automation.browser import LoginFailed
    from report_downloader.qt.suite_automation import SuiteAutomation
    def bad(page, **k): raise LoginFailed("wrong dummy-pass-2")
    monkeypatch.setattr("report_downloader.automation.browser.login", bad)
    got = []
    cb = lambda p, s, d: got.append((p, s, d))
    progress.on_progress.append(cb)
    try:
        with pytest.raises(LoginFailed):
            SuiteAutomation().login(object(), username="u", password="dummy-pass-2")
    finally:
        progress.on_progress.remove(cb)
    assert [g[1] for g in got] == ["signing_in", "failed"]
    assert "dummy-pass-2" not in got[-1][2] and got[-1][0] == "reports"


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


def test_signing_in_follows_a_failure_still_exiting():
    """A second caller gets signing_in before its sign_in runs, even if the first
    attempt's failure is still being reported."""
    calls = []
    def fn():
        calls.append("run")
        if len(calls) == 1: raise CredentialsMissing("x")
        return {"cookies": [], "origins": []}
    b = SessionBroker({"support": fn})
    order = []
    b.on_progress.append(lambda p, s, d: order.append(s))
    with pytest.raises(CredentialsMissing):
        b.get_state("support")
    b.get_state("support")
    assert order == ["signing_in", "failed", "signing_in", "signed_in"]


def test_signing_in_emitted_before_sign_in_runs():
    order = []
    b = SessionBroker({"support": lambda: order.append("run") or {"cookies": [], "origins": []}})
    b.on_progress.append(lambda p, s, d: order.append(s))
    b.get_state("support")
    assert order == ["signing_in", "run", "signed_in"]


def test_signing_in_after_invalidate():
    b = SessionBroker({"support": lambda: {"cookies": [], "origins": []}})
    ev = _events(b)
    st = b.get_state("support")
    b.invalidate("support", st)
    ev.clear()
    b.get_state("support")
    assert [e[1] for e in ev] == ["signing_in", "signed_in"]


def test_cached_caller_emits_nothing():
    b = SessionBroker({"support": lambda: {"cookies": [], "origins": []}})
    b.get_state("support")
    ev = _events(b)
    b.get_state("support")
    assert ev == []


def test_two_concurrent_callers_one_signing_in_before_waiting_code():
    started, release = threading.Event(), threading.Event()
    box = {}
    def fn():
        started.set()
        box["b"]._progress("support", "waiting_code")   # what the code provider does
        release.wait(2)
        return {"cookies": [], "origins": []}
    b = box["b"] = SessionBroker({"support": fn})
    order = []
    b.on_progress.append(lambda p, s, d: order.append(s))
    ts = [threading.Thread(target=lambda: b.get_state("support")) for _ in range(2)]
    ts[0].start(); assert started.wait(2)
    ts[1].start(); time.sleep(0.2); release.set()
    [t.join() for t in ts]
    assert order.count("signing_in") == 1
    assert order.index("signing_in") < order.index("waiting_code")


def test_bridge_listener_does_not_touch_the_broker(qapp):
    """signing_in is delivered under the portal lock: the bridge must only emit a signal."""
    from reporting_suite.__main__ import _SessionBridge
    from PySide6.QtWidgets import QWidget
    w = QWidget()
    bridge = _SessionBridge(w)
    b = SessionBroker({"support": lambda: {"cookies": [], "origins": []}})
    b.peek = b.invalidate = lambda *a, **k: pytest.fail("listener touched the broker")
    b.on_progress.append(bridge.progress)
    b.get_state("support")      # would deadlock or fail if the listener re-entered the broker
