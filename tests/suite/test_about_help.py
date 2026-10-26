from pathlib import Path
import pytest
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from reporting_suite import credit
from reporting_suite.shell import help as help_mod
from reporting_suite.shell.about import AboutDialog
from reporting_suite.shell.main_window import SuiteWindow


@pytest.fixture
def box(monkeypatch):
    msgs = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: msgs.append(a[-1]))
    return msgs


def test_help_missing_file_shows_message(qapp, tmp_appdata, monkeypatch, box):
    monkeypatch.setattr(help_mod, "bundle_root", lambda: tmp_appdata / "empty")
    assert help_mod.open_guide() is False
    assert box == ["The user guide isn't included in this build yet."]


def test_help_copies_then_opens_and_skips_identical(qapp, tmp_appdata, monkeypatch, box):
    root = tmp_appdata / "bundle"
    pdf = root / help_mod.GUIDE_REL
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF-1")
    opened = []
    monkeypatch.setattr(help_mod, "bundle_root", lambda: root)
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: opened.append(u.toLocalFile()) or True)
    assert help_mod.open_guide()
    dest = help_mod.local_copy_dir() / pdf.name
    assert dest.read_bytes() == b"%PDF-1" and [Path(o) for o in opened] == [dest]
    mtime = dest.stat().st_mtime_ns
    help_mod.open_guide()
    assert dest.stat().st_mtime_ns == mtime
    pdf.write_bytes(b"%PDF-22")
    help_mod.open_guide()
    assert dest.read_bytes() == b"%PDF-22"
    assert box == []


def test_help_button_calls_open_guide(qapp, memory_vault, tmp_appdata, monkeypatch):
    from reporting_suite import __main__ as entry
    calls = []
    monkeypatch.setattr(help_mod, "open_guide", lambda parent=None: calls.append(1))
    w = SuiteWindow()
    entry.wire_shell(w)
    w.header.guide_action.trigger()
    assert calls == [1]


def test_about_contents(qapp):
    import incident_scraper, report_downloader, rmx, wtr
    d = AboutDialog()
    text = " ".join(l.text() for l in d.findChildren(__import__("PySide6.QtWidgets", fromlist=["QLabel"]).QLabel))
    assert credit.CREDIT in text and "Version 2.0.0" in text
    for v in (incident_scraper.APP_VERSION, rmx.__version__, wtr.__version__,
              report_downloader.__version__):
        assert f"v{v}" in text
    assert wtr.__version__ == "1.0.2"


def test_about_security_report_missing(qapp, tmp_appdata, monkeypatch, box):
    monkeypatch.setattr(help_mod, "bundle_root", lambda: tmp_appdata / "empty")
    assert AboutDialog().open_security_report() is False
    assert box and "security report" in box[0]
