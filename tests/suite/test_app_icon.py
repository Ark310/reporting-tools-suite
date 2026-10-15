import sys
import types

import pytest

from reporting_suite.shell import app_icon


def test_apply_sets_logo(qapp):
    app_icon.apply(qapp)
    icon = qapp.windowIcon()
    assert not icon.isNull()
    sizes = {s.width() for s in icon.availableSizes()}
    assert {16, 32} <= sizes


def _fake_ctypes(monkeypatch, fn):
    shell32 = types.SimpleNamespace(SetCurrentProcessExplicitAppUserModelID=fn)
    fake = types.SimpleNamespace(windll=types.SimpleNamespace(shell32=shell32))
    monkeypatch.setitem(sys.modules, "ctypes", fake)


def test_app_user_model_id_exact(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    calls = []
    _fake_ctypes(monkeypatch, calls.append)
    app_icon.set_app_user_model_id()
    assert calls == ["Contoso.ReportingToolsSuite.2"]


def test_app_user_model_id_failure_swallowed(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")

    def boom(_):
        raise OSError("nope")
    _fake_ctypes(monkeypatch, boom)
    app_icon.set_app_user_model_id()
