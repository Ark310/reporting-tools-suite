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
