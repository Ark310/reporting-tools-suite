"""PlaywrightAutomation that shares the suite's Reports-portal session.

Everything the worker drives is the parent class unchanged. Three things differ:

* launch() applies the session the suite already holds for the Reports portal,
  so a second run in the same launch skips the sign-in.
* login() hands the fresh session to the suite after the parent signs in.
* disconnect() keeps the session for the rest of this launch; the adapter's
  shutdown hook disconnects it when the suite closes.

Runs on the worker thread only. It imports Playwright, so the panel imports it
lazily at Start, after validation.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from reporting_suite.auth import hooks, progress
from reporting_suite.auth import state as auth_state
from report_downloader.automation import PlaywrightAutomation

PORTAL = "reports"


def _stored_state():
    try:
        return hooks.state_for(PORTAL)
    except RuntimeError:            # hooks not installed (app used outside the suite)
        return None


class SuiteAutomation(PlaywrightAutomation):
    @contextmanager
    def launch(self, *, headless: bool, downloads_dir: Path):
        with super().launch(headless=headless, downloads_dir=downloads_dir) as (browser, context, page):
            state = _stored_state()
            if state:
                auth_state.apply_sync(context, state)
            yield browser, context, page

    def login(self, page, *, username: str, password: str) -> None:
        progress.emit(PORTAL, "signing_in")
        try:
            super().login(page, username=username, password=password)
        except BaseException as e:      # noqa: BLE001 - reported, then re-raised
            from reporting_suite.settings.settings_tab import friendly_error
            progress.emit(PORTAL, "failed", friendly_error(e, password))
            raise
        progress.emit(PORTAL, "signed_in")
        try:
            hooks.capture(PORTAL, page.context)
        except Exception:           # noqa: BLE001 - a cache miss next run, never a failed run
            pass

    def disconnect(self, page) -> bool:
        return True
