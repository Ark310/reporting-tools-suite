"""Portal passwords — Windows Credential Manager only, never a file or a log."""
from __future__ import annotations

import os

SERVICES = {"support": "ContosoReportingSuite/SupportPortal",
            "reports": "ContosoReportingSuite/ReportsPortal"}

# TEST AND PROBE USE ONLY. When this environment variable is set, every service
# name becomes "<prefix>/SupportPortal" / "<prefix>/ReportsPortal", so a test or
# a frozen-build probe never reads, writes or deletes the user's real entries.
# (keyring's Windows backend may also MOVE an existing entry for another user
# name to a compound target on write, so even a "unique user name" probe under
# the real service alters the user's vault.) Never set it in production.
SERVICES_OVERRIDE_ENV = "SUITE_KEYRING_SERVICE_PREFIX"


def service(portal: str) -> str:
    """The Credential Manager service name for a portal (see SERVICES_OVERRIDE_ENV).

    The override is for tests and probes only. A shipped (frozen) app ignores it
    outright, so no environment variable can ever redirect a real user's vault
    lookups to another service name.
    """
    from reporting_suite.shell.paths import is_frozen
    prefix = "" if is_frozen() else os.environ.get(SERVICES_OVERRIDE_ENV, "").strip()
    if prefix:
        return f"{prefix}/{SERVICES[portal].split('/', 1)[1]}"
    return SERVICES[portal]


def _vault():
    import keyring
    return keyring


def _changed() -> None:
    """Tell the redacting log filter to reload the passwords it masks."""
    try:
        from reporting_suite.security import logs
        logs.invalidate()
    except Exception:
        pass


def save_password(portal: str, username: str, password: str) -> bool:
    service_name = service(portal)
    try:
        _vault().set_password(service_name, username, password)
        return True
    except Exception:
        return False
    finally:
        _changed()


def load_password(portal: str, username: str) -> str:
    service_name = service(portal)
    if not username:
        return ""
    try:
        return _vault().get_password(service_name, username) or ""
    except Exception:
        return ""


def forget(portal: str, username: str) -> None:
    try:
        _vault().delete_password(service(portal), username)
    except Exception:
        pass
    finally:
        _changed()
