"""Load portal credentials from the Contoso Reporting Suite.

The portal address and username come from the suite's Settings tab
(reporting_suite.settings.store); the password from Windows Credential Manager under
the suite's Support-portal entry (reporting_suite.settings.secrets). Nothing is read
from another app's files. Password is never written anywhere.

Sign-in itself goes through the suite's shared session (run._LiveOps); this is
still the up-front check that a sign-in has been set up at all."""
from __future__ import annotations

DEFAULT_BASE = "https://portal.contoso.example"
_MISSING = "No portal username found; configure credentials first."
# The original's text, verbatim (ruling R18); it names no keyring service.
_NO_PASSWORD = "No portal password in keyring for this username."


def load_credentials(settings_path: str | None = None) -> tuple[str, str, str]:
    """Return (base, username, password). `settings_path` is accepted for the
    callers that still pass it and is not used."""
    from reporting_suite.settings import secrets, store
    cfg = store.load()
    base = (cfg.get("support_url") or DEFAULT_BASE).rstrip("/")
    username = cfg.get("support_username") or ""
    if not username:
        raise RuntimeError(_MISSING)
    password = secrets.load_password("support", username)
    if not password:
        raise RuntimeError(_NO_PASSWORD)
    return base, username, password
