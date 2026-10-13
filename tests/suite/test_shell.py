import pytest
from PySide6.QtWidgets import QLabel
from reporting_suite import credit


def test_tabs_in_order(qapp):
    from reporting_suite.shell.main_window import SuiteWindow
    w = SuiteWindow()
    assert [w.tabs.tabText(i) for i in range(w.tabs.count())] == [
        "Home", "Incident Reports", "Resource Matrix", "Weekly Time Ledger",
        "Report Downloader", "Settings"]


def test_footer_text_exact(qapp):
    from reporting_suite.shell.main_window import SuiteWindow
    assert SuiteWindow().footer.label.text() == credit.FOOTER


def test_set_app_widget_replaces_placeholder(qapp):
    from reporting_suite.shell.main_window import SuiteWindow
    w = SuiteWindow(); lab = QLabel("x")
    w.set_app_widget("Resource Matrix", lab)
    assert w.tabs.widget(2) is lab
    assert w.tabs.count() == 6


def test_show_settings_and_help_button(qapp):
    from reporting_suite.shell.main_window import SuiteWindow
    w = SuiteWindow()
    w.show_settings()
    assert w.tabs.tabText(w.tabs.currentIndex()) == "Settings"
    assert w.help_button.text() == "Help"


def test_home_status(qapp):
    from reporting_suite.shell.home_tab import HomeTab
    h = HomeTab()
    assert "Not signed in" in h.status_label("support").text()
    h.set_signed_in("support", True)
    assert "Signed in" in h.status_label("support").text()
    assert "Not signed in" in h.status_label("reports").text()
    h.set_signed_in("support", False)
    assert "Not signed in" in h.status_label("support").text()


def test_home_last_run(qapp):
    from reporting_suite.shell.home_tab import HomeTab
    h = HomeTab()
    h.set_last_run("Resource Matrix", "2026-10-13 09:00", None)
    assert "2026-10-13 09:00" in h.last_run_label("Resource Matrix").text()


def test_footer_paint_verifies(qapp, monkeypatch):
    from reporting_suite.shell.footer import Footer
    from reporting_suite.shell import tamper
    tamper._reset()
    calls = []
    monkeypatch.setattr(credit, "verify", lambda: calls.append(1))
    f = Footer(); f.resize(400, 28); f.grab()
    assert calls


def test_stylesheet_uses_brand(qapp):
    from reporting_suite.shell import theme
    assert "#51639e" in theme.stylesheet().lower()


def test_logo_asset_exists():
    from reporting_suite.shell.header import LOGO_PATH
    assert LOGO_PATH.is_file()


@pytest.fixture
def fresh_tamper():
    from reporting_suite.shell import tamper
    tamper._reset()
    yield tamper
    tamper._reset()


def test_tamper_notice_and_exit_once(qapp, monkeypatch, fresh_tamper):
    from PySide6.QtWidgets import QApplication, QMessageBox
    from reporting_suite import _sig
    shown, exits = [], []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **k: shown.append(a))
    monkeypatch.setattr(QApplication, "exit", lambda *a, **k: exits.append(a))
    monkeypatch.setattr(_sig, "NAME", "Someone Else")
    assert fresh_tamper.check_or_quit() is False
    assert fresh_tamper._tampered is True
    assert fresh_tamper.check_or_quit() is False
    qapp.processEvents()
    import time
    time.sleep(0.05); qapp.processEvents()
    assert len(shown) == 1 and len(exits) == 1
    assert exits[0] == (3,)


def test_intact_credit_cached(qapp, monkeypatch, fresh_tamper):
    calls = []
    real = credit.verify
    monkeypatch.setattr(credit, "verify", lambda: (calls.append(1), real())[1])
    assert fresh_tamper.check_or_quit() and fresh_tamper.check_or_quit()
    assert len(calls) == 1
