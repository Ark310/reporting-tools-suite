import threading
import time

from PySide6.QtCore import QCoreApplication


def test_missing_credentials_routes_to_settings(memory_vault, tmp_appdata, qapp):
    from reporting_suite.__main__ import build_window
    w = build_window(show_splash=False)
    assert w.tabs.tabText(w.tabs.currentIndex()) == "Settings"
    assert w.tabs.widget(w.tabs.currentIndex()) is w.settings
    assert not w.settings.banner.isHidden()


def test_with_credentials_opens_on_home(memory_vault, tmp_appdata, qapp):
    from reporting_suite.settings import secrets, store
    d = store.load(); d["support_username"] = "u"; store.save(d)
    secrets.save_password("support", "u", "p")
    from reporting_suite.__main__ import build_window
    w = build_window(show_splash=False)
    assert w.tabs.tabText(w.tabs.currentIndex()) == "Home"
    assert w.settings.banner.isHidden()


def test_corrupt_settings_shown_in_banner(memory_vault, tmp_appdata, qapp):
    from reporting_suite.settings import store
    p = store.settings_path(); p.parent.mkdir(parents=True); p.write_text("{nope", "utf-8")
    from reporting_suite.__main__ import build_window
    w = build_window(show_splash=False)
    assert "unreadable" in w.settings.banner_error.text()


def test_hooks_installed_and_broker_change_reaches_home(memory_vault, tmp_appdata, qapp):
    from reporting_suite.__main__ import build_window
    from reporting_suite.auth import hooks
    w = build_window(show_splash=False)
    assert hooks._broker is w.broker
    t = threading.Thread(target=lambda: w.broker.store("support", {"cookies": []}))
    t.start(); t.join()
    end = time.time() + 2
    while "Signed in" != w.home.status_label("support").text() and time.time() < end:
        QCoreApplication.processEvents()
    assert w.home.status_label("support").text() == "Signed in"


def test_home_sign_in_routes_to_settings_test(memory_vault, tmp_appdata, qapp, monkeypatch):
    from reporting_suite.__main__ import build_window
    w = build_window(show_splash=False)
    calls = []
    monkeypatch.setattr(w.settings.reports, "test_sign_in", lambda: calls.append("reports"))
    w.tabs.setCurrentIndex(0)
    w.home.sign_in_requested.emit("reports")
    assert calls == ["reports"]
    assert w.tabs.tabText(w.tabs.currentIndex()) == "Settings"   # no credentials yet


def test_main_exits_3_on_tamper(memory_vault, tmp_appdata, qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from reporting_suite import __main__ as m, credit
    from reporting_suite.shell import tamper
    def bad():
        raise credit.TamperError("x")
    monkeypatch.setattr(credit, "verify", bad)
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: shown.append(a)))
    built = []
    monkeypatch.setattr(m, "build_window", lambda *a, **k: built.append(1))
    from reporting_suite.security import logs
    tamper._reset()
    try:
        assert m.main() == 3            # tamper.check_or_quit (R10) exits the loop with 3
        assert logs._handler is not None    # the redacting log file is installed first
        assert (tmp_appdata / "Contoso Reporting Suite" / "logs").is_dir()
    finally:
        tamper._reset()
        logs.uninstall()
        logs.invalidate()
        import gc
        from PySide6.QtWidgets import QApplication
        guard = getattr(QApplication.instance(), "_suite_gc_guard", None)
        if guard is not None:
            guard.timer.stop()          # main() moved GC onto its timer; hand it back
        gc.enable()
    assert len(shown) == 1 and shown[0][1] == tamper.TITLE
    assert shown[0][2] == tamper.MESSAGE.format(code=tamper.CODES["startup"])
    assert built == []                  # no window is built for a tampered copy


def test_apps_on_sys_path():
    import sys
    from pathlib import Path
    from reporting_suite import __main__ as m
    m.ensure_apps_on_path()
    assert any(Path(p).name == "apps" for p in sys.path)
