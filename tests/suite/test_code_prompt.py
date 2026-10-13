import threading
import time

from PySide6.QtCore import QCoreApplication


def _pump(t, seconds=3):
    end = time.time() + seconds
    while t.is_alive() and time.time() < end:
        QCoreApplication.processEvents()


def test_code_prompt_timeout_returns_none(qtbot_like, monkeypatch):
    from reporting_suite.auth import code_prompt
    monkeypatch.setattr(code_prompt, "WAIT_SECONDS", 0.2)
    p = code_prompt.GuiCodeProvider(auto_answer=lambda *a: None, show=False)
    assert p(1) is None


def test_code_prompt_returns_code_from_worker_thread(qtbot_like):
    from reporting_suite.auth.code_prompt import GuiCodeProvider
    p = GuiCodeProvider(auto_answer=lambda attempt, reason: "123456", show=False)
    out = []
    t = threading.Thread(target=lambda: out.append(p(1)))
    t.start()
    _pump(t)
    assert out == ["123456"]


def test_worker_times_out_when_nobody_answers(qtbot_like, monkeypatch):
    from reporting_suite.auth import code_prompt
    monkeypatch.setattr(code_prompt, "WAIT_SECONDS", 0.2)
    p = code_prompt.GuiCodeProvider(auto_answer=lambda *a: "111111", show=False)
    out = []
    t = threading.Thread(target=lambda: out.append(p(1)))
    t.start()
    t.join(3)          # no event processing: the GUI never answers
    assert out == [None]
    QCoreApplication.processEvents()   # a late answer must not crash anything


def test_called_on_gui_thread_does_not_deadlock(qtbot_like):
    from reporting_suite.auth.code_prompt import GuiCodeProvider
    seen = []
    p = GuiCodeProvider(auto_answer=lambda a, r: seen.append((a, r)) or "654321", show=False)
    assert p(2, "Code refused") == "654321"
    assert seen == [(2, "Code refused")]


def test_dialog_validator_and_reason(qtbot_like):
    from PySide6.QtGui import QValidator
    from reporting_suite.auth.code_prompt import CodeDialog
    d = CodeDialog(attempt=1, reason="ignored on first attempt")
    assert d.heading.text() == "Two-factor verification"
    assert d.prompt.text() == "Enter the 6-digit code from your authenticator app."
    assert d.reason.isHidden()
    v = d.code.validator()
    assert v.validate("12345a", 0)[0] == QValidator.Invalid
    assert v.validate("123456", 0)[0] == QValidator.Acceptable
    assert v.validate("1234567", 0)[0] == QValidator.Invalid
    assert not d.verify_button.isEnabled()
    d.code.setText("123456")
    assert d.verify_button.isEnabled() and d.value() == "123456"
    d2 = CodeDialog(attempt=2, reason="That code was not accepted")
    assert not d2.reason.isHidden() and "not accepted" in d2.reason.text()
    assert "color" in d2.reason.styleSheet()
    assert d2.cancel_button.text() == "Cancel" and d2.verify_button.text() == "Verify"
