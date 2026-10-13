"""Portal passwords — Windows Credential Manager only, never a file or a log."""
from __future__ import annotations

SERVICES = {"support": "ContosoReportingSuite/SupportPortal",
            "reports": "ContosoReportingSuite/ReportsPortal"}


def _vault():
    import keyring
    return keyring


def save_password(portal: str, username: str, password: str) -> bool:
    service = SERVICES[portal]
    try:
        _vault().set_password(service, username, password)
        return True
    except Exception:
        return False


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
