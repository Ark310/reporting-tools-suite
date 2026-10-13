import threading
import time
import pytest
from reporting_suite.auth.broker import SessionBroker, SignInCancelled

def test_signs_in_once_then_reuses():
    calls = []
    b = SessionBroker({"support": lambda: calls.append(1) or {"cookies": [1], "origins": []}})
    assert b.get_state("support") == b.get_state("support")
    assert calls == [1]

def test_concurrent_get_state_signs_in_once():
    calls = []
    def slow():
        calls.append(1); time.sleep(0.3); return {"cookies": [], "origins": []}
    b = SessionBroker({"support": slow})
    results = []
    ts = [threading.Thread(target=lambda: results.append(b.get_state("support"))) for _ in range(5)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert len(calls) == 1 and len(results) == 5

def test_invalidate_then_resigns():
    n = iter(range(10))
    b = SessionBroker({"support": lambda: {"cookies": [next(n)], "origins": []}})
    s1 = b.get_state("support"); b.invalidate("support", s1)
    assert b.get_state("support") != s1

def test_invalidate_ignores_already_replaced_state():
    n = iter(range(10))
    b = SessionBroker({"support": lambda: {"cookies": [next(n)], "origins": []}})
    s1 = b.get_state("support"); b.invalidate("support", s1); s2 = b.get_state("support")
    b.invalidate("support", s1)
    assert b.peek("support") == s2

def test_cancel_raises_signin_cancelled():
    def cancel(): raise SignInCancelled()
    b = SessionBroker({"support": cancel})
    with pytest.raises(SignInCancelled):
        b.get_state("support")
    assert b.peek("support") is None

def test_store_only_portal_has_no_signin():
    b = SessionBroker({})
    assert b.peek("reports") is None
    b.store("reports", {"cookies": [], "origins": []})
    assert b.peek("reports") is not None

def test_on_change_notified():
    seen = []
    b = SessionBroker({"support": lambda: {"cookies": [], "origins": []}})
    b.on_change.append(lambda p, s: seen.append((p, s)))
    s = b.get_state("support"); b.invalidate("support", s)
    assert seen == [("support", True), ("support", False)]

def test_nothing_written_to_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for k in ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "TEMP", "TMP"):
        monkeypatch.setenv(k, str(tmp_path))
    b = SessionBroker({"support": lambda: {"cookies": [{"name": "s", "value": "v"}], "origins": []}})
    b.get_state("support")
    assert list(tmp_path.rglob("*")) == []

def test_failed_signin_shared_with_waiters():
    calls = []
    def cancel():
        calls.append(1); time.sleep(0.3); raise SignInCancelled()
    b = SessionBroker({"support": cancel})
    errs = []
    def run():
        try: b.get_state("support")
        except SignInCancelled as e: errs.append(e)
    ts = [threading.Thread(target=run) for _ in range(5)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert len(calls) == 1 and len(errs) == 5

def test_fresh_call_after_failure_signs_in_again():
    calls = []
    def cancel(): calls.append(1); raise SignInCancelled()
    b = SessionBroker({"support": cancel})
    for _ in range(2):
        with pytest.raises(SignInCancelled):
            b.get_state("support")
    assert len(calls) == 2
