from __future__ import annotations
from reporting_suite.auth.broker import SignInCancelled
from reporting_suite.settings import secrets, store
from reporting_suite.settings.url_policy import check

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
        with PortalBrowser(base, headless=True) as browser:
            try:
                login(browser, user, pw, code_provider=code_provider)
            except LoginFailed as e:
                if "cancelled" in str(e).lower():
                    raise SignInCancelled(str(e)) from None
                raise
            return browser.context.storage_state()
    return run
