"""Portal passwords — Windows Credential Manager only, never a file or a log."""
from __future__ import annotations

SERVICES = {"support": "ContosoReportingSuite/SupportPortal",
            "reports": "ContosoReportingSuite/ReportsPortal"}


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
    service = SERVICES[portal]
    try:
        _vault().set_password(service, username, password)
        return True
    except Exception:
        return False
    finally:
        _changed()


def load_password(portal: str, username: str) -> str:
    service = SERVICES[portal]
    if not username:
        return ""
    try:
        return _vault().get_password(service, username) or ""
    except Exception:
        return ""


def forget(portal: str, username: str) -> None:
    try:
        _vault().delete_password(SERVICES[portal], username)
    except Exception:
        pass
    finally:
        _changed()
