from __future__ import annotations
import threading
from reporting_suite.auth.broker import SignInCancelled
from reporting_suite.settings import secrets, store
from reporting_suite.settings.url_policy import check

CANCELLED = "Two-factor verification was cancelled."

class CredentialsMissing(RuntimeError):
    """No username/password saved for this portal \u2014 open Settings."""

def support_sign_in(code_provider):
    def run() -> dict:
        from wtr.portal.browser import PortalBrowser
        from wtr.portal.login import LoginFailed, login
        cfg = store.load()
        base = check("support", cfg["support_url"])
        user = cfg.get("support_username", "")
        pw = secrets.load_password("support", user)
        if not user or not pw:
            raise CredentialsMissing("Support portal sign-in is not set up. Open Settings.")
        def work() -> dict:
            with PortalBrowser(base, headless=True) as browser:
                try:
                    login(browser, user, pw, code_provider=code_provider)
                except LoginFailed as e:
                    if str(e).strip() == CANCELLED:
                        raise SignInCancelled(str(e)) from None
                    raise
                return browser.context.storage_state()
        # Dedicated thread: the caller may already be inside a running sync
        # Playwright (the app's own PortalBrowser), which forbids a second one.
        box: dict = {}
        def target():
            try: box["ok"] = work()
            except BaseException as e: box["err"] = e
        t = threading.Thread(target=target, name="support-sign-in", daemon=True)
        t.start(); t.join()
        if "err" in box:
            raise box["err"]
        return box["ok"]
    return run
