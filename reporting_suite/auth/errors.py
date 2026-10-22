"""Operator-facing sign-in error text. Qt-free; settings_tab re-exports it."""
from __future__ import annotations

REDACTED = "••••"


class RedirectRejected(RuntimeError):
    """The Reports portal redirected off the allowed host before sign-in."""


def _scrub(text: str, password: str) -> str:
    return text.replace(password, REDACTED) if password else text


def friendly_error(exc: BaseException, password: str = "") -> str:
    """Operator-facing text for a failed sign-in. Never carries the password."""
    from reporting_suite.auth.broker import SignInCancelled
    from reporting_suite.auth.portals import CredentialsMissing
    from reporting_suite.settings.url_policy import UrlRejected
    name = type(exc).__name__
    if isinstance(exc, CredentialsMissing):
        msg = "No sign-in is saved for this portal. Enter your username and password, then press Save."
    elif isinstance(exc, SignInCancelled):
        msg = "Sign-in was cancelled: no verification code was entered."
    elif isinstance(exc, RedirectRejected):
        msg = "The Reports portal redirected to an address that is not allowed."
    elif isinstance(exc, UrlRejected):
        msg = str(exc)                       # our own fixed text: "Not an allowed … address."
    elif name == "LoginFailed":
        detail = str(exc).strip()
        msg = "The portal did not accept the sign-in." + (f" {detail}" if detail else "")
    elif name == "SessionRejected":
        msg = str(exc)
    else:
        msg = f"Sign-in failed ({name}). Check the address and your connection, then try again."
    return _scrub(msg, password)
