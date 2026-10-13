"""SuiteAutomation: the worker's Automation, sharing the suite's reports-portal session."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path


def test_suite_automation_reuses_and_captures(monkeypatch):
    from report_downloader.qt.suite_automation import SuiteAutomation
    stored = {}
    monkeypatch.setattr("reporting_suite.auth.hooks.capture", lambda portal, ctx: stored.setdefault(portal, ctx))
    monkeypatch.setattr("report_downloader.automation.browser.login", lambda page, **k: None)
    class P: context = "CTX"
    SuiteAutomation().login(P(), username="u", password="p")
    assert stored == {"reports": "CTX"}
    assert SuiteAutomation().disconnect(object()) is True


def test_login_failure_is_not_captured(monkeypatch):
    import pytest
    from report_downloader.automation.browser import LoginFailed
    from report_downloader.qt.suite_automation import SuiteAutomation
    stored = {}
    monkeypatch.setattr("reporting_suite.auth.hooks.capture", lambda portal, ctx: stored.setdefault(portal, ctx))

    def fail(page, **k):
        raise LoginFailed("nope")
    monkeypatch.setattr("report_downloader.automation.browser.login", fail)
    class P: context = "CTX"
    with pytest.raises(LoginFailed):
        SuiteAutomation().login(P(), username="u", password="p")
    assert stored == {}


def test_a_capture_failure_does_not_fail_the_run(monkeypatch):
    from report_downloader.qt.suite_automation import SuiteAutomation

    def boom(portal, ctx):
        raise RuntimeError("hooks not installed")
    monkeypatch.setattr("reporting_suite.auth.hooks.capture", boom)
    monkeypatch.setattr("report_downloader.automation.browser.login", lambda page, **k: None)
    class P: context = "CTX"
    SuiteAutomation().login(P(), username="u", password="p")     # must not raise


def test_disconnect_never_clicks(monkeypatch):
    from report_downloader.qt.suite_automation import SuiteAutomation
    clicked = []
    monkeypatch.setattr("report_downloader.automation.browser.disconnect", lambda page, **k: clicked.append(1))
    assert SuiteAutomation().disconnect(object()) is True
    assert clicked == []


class _Ctx:
    def __init__(self):
        self.cookies, self.scripts = [], []

    def add_cookies(self, c):
        self.cookies.extend(c)

    def add_init_script(self, script=None, **k):
        self.scripts.append(script)


def _fake_launch(ctx):
    @contextmanager
    def launch(*, headless, downloads_dir):
        launch.args = (headless, downloads_dir)
        yield "BROWSER", ctx, "PAGE"
    return launch


def test_launch_applies_the_stored_reports_state(monkeypatch, tmp_path):
    from report_downloader.qt.suite_automation import SuiteAutomation
    ctx = _Ctx()
    launch = _fake_launch(ctx)
    monkeypatch.setattr("report_downloader.automation.browser.launch", launch)
    state = {"cookies": [{"name": "s", "value": "v", "domain": "reports.contoso.example", "path": "/"}],
             "origins": []}
    asked = []
    monkeypatch.setattr("reporting_suite.auth.hooks.state_for", lambda portal: asked.append(portal) or state)
    with SuiteAutomation().launch(headless=True, downloads_dir=tmp_path) as (b, c, p):
        assert (b, c, p) == ("BROWSER", ctx, "PAGE")
    assert asked == ["reports"]
    assert ctx.cookies == state["cookies"] and len(ctx.scripts) == 1
    assert launch.args == (True, tmp_path)


def test_launch_without_a_stored_state_is_the_plain_launch(monkeypatch, tmp_path):
    from report_downloader.qt.suite_automation import SuiteAutomation
    ctx = _Ctx()
    monkeypatch.setattr("report_downloader.automation.browser.launch", _fake_launch(ctx))
    monkeypatch.setattr("reporting_suite.auth.hooks.state_for", lambda portal: None)
    with SuiteAutomation().launch(headless=False, downloads_dir=tmp_path):
        pass
    assert ctx.cookies == [] and ctx.scripts == []


def test_launch_without_installed_hooks_still_runs(monkeypatch, tmp_path):
    from report_downloader.qt.suite_automation import SuiteAutomation
    ctx = _Ctx()
    monkeypatch.setattr("report_downloader.automation.browser.launch", _fake_launch(ctx))

    def not_installed(portal):
        raise RuntimeError("reporting_suite.auth.hooks.install() was not called")
    monkeypatch.setattr("reporting_suite.auth.hooks.state_for", not_installed)
    with SuiteAutomation().launch(headless=False, downloads_dir=tmp_path):
        pass
    assert ctx.cookies == []


def test_the_worker_logs_the_kept_session(monkeypatch):
    """The one worker.py change: the disconnect log line."""
    import inspect
    from report_downloader import worker
    src = inspect.getsource(worker)
    assert "Session kept for this launch; it disconnects when the suite closes." in src
    assert "Disconnected cleanly." not in src


def test_browser_launch_args_unchanged():
    import inspect
    from report_downloader.automation import browser
    assert '"--incognito", "--disable-blink-features=AutomationControlled"' in inspect.getsource(browser.launch)
