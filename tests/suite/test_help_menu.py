"""Help menu, Quick tips and the Security report link in About."""
import re
from pathlib import Path

import pytest
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from reporting_suite.shell import help as help_mod
from reporting_suite.shell import quick_tips
from reporting_suite.shell.about import AboutDialog
from reporting_suite.shell.main_window import SuiteWindow
from tests.suite.test_guide_labels import _in_source, _norm


def test_help_menu_has_three_entries(qapp, memory_vault, tmp_appdata):
    w = SuiteWindow()
    assert w.help_button.text() == "Help" and w.help_button.menu() is w.help_menu
    assert [a.text() for a in w.help_menu.actions()] == ["User guide (PDF)", "Quick tips", "About"]
    assert not hasattr(w, "about_button")


def test_menu_actions_are_wired(qapp, memory_vault, tmp_appdata, monkeypatch):
    from PySide6.QtWidgets import QDialog
    from reporting_suite import __main__ as entry
    calls = []
    monkeypatch.setattr(help_mod, "open_guide", lambda parent=None: calls.append("guide"))
    monkeypatch.setattr(QDialog, "exec", lambda self: calls.append(type(self).__name__))
    w = SuiteWindow()
    entry.wire_shell(w)
    for action in w.help_menu.actions():
        action.trigger()
    assert calls == ["guide", "QuickTipsDialog", "AboutDialog"]


def test_ten_tips_with_guide_button(qapp):
    assert len(quick_tips.TIPS) == 10
    opened = []
    d = quick_tips.QuickTipsDialog(open_guide=lambda: opened.append(1))
    assert len(d.tip_labels) == 10
    assert d.guide_button.text() == "Open the full user guide"
    d.guide_button.click()
    assert opened == [1]


def _bold(html: str) -> list[str]:
    return [_norm(re.sub(r"<[^>]+>", "", m).replace("&amp;", "&"))
            for m in re.findall(r"<b>(.*?)</b>", html)]


def _all_labels():
    return sorted({t for _, body in quick_tips.TIPS for t in _bold(body)})


@pytest.mark.parametrize("text", _all_labels())
def test_quick_tips_label_is_in_the_app(text):
    assert _in_source(text), f"Quick tips quotes a label the app does not have: {text!r}"


def test_tip_content_rules():
    body = {t: b for t, b in quick_tips.TIPS}
    for label in ("Open dashboard", "Open Excel", "Open last PDF", "Open last Excel",
                  "Open reports folder"):
        assert f"<b>{label}</b>" in body["Open your last reports"]
    assert "once each time you start" in body["Enter the 2FA code"]
    assert "30 seconds" in body["Enter the 2FA code"]
    s = body["Change app settings"]
    assert "<b>Settings</b>" in s and "own tab" in s and "in sync" in s
    assert all(1 <= len(re.findall(r"[.!?](?:\s|$)", re.sub(r"<[^>]+>", "", b))) <= 3
               for b in body.values())


def test_security_report_copies_then_opens_pdf(qapp, tmp_appdata, monkeypatch):
    root = tmp_appdata / "bundle"
    pdf = root / "docs" / "SECURITY-REPORT.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF-sec")
    opened = []
    monkeypatch.setattr(help_mod, "bundle_root", lambda: root)
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: opened.append(u.toLocalFile()) or True)
    d = AboutDialog()
    assert d.security_button.text() == "Security report"
    assert d.open_security_report() is True
    dest = help_mod.local_copy_dir() / "SECURITY-REPORT.pdf"
    assert dest.read_bytes() == b"%PDF-sec" and [Path(o) for o in opened] == [dest]


def test_security_report_missing_message(qapp, tmp_appdata, monkeypatch):
    msgs = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: msgs.append(a[-1]))
    monkeypatch.setattr(help_mod, "bundle_root", lambda: tmp_appdata / "empty")
    assert AboutDialog().open_security_report() is False
    assert msgs == ["The security report isn't included in this build yet."]
