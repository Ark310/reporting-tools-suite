"""Non-secret settings at ~/.contoso/wtr_settings.json.

Follows the pattern the Incident Report Scraper established. No password ever
lands here -- that lives in the Windows keyring (wtr.store.creds).

In the Contoso Reporting Tools Suite two values are resolved on load and never
written back: `portal_url` is the Support portal address from the suite's
Settings tab, and an unset `output_root` defaults to
Documents/Contoso Reports/Weekly Time Ledger. `username` is no longer needed
(sign-in is the suite's shared session) but is left in the file as it was.
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULTS: dict = {
    "portal_url": "https://portal.contoso.example",
    "username": None,
    "output_root": None,
    "headless": True,
    "regular_days_baseline": 4.86,
    "standard_hours": 7.0,
    "half_day_weight": 0.5,
    "red_threshold": 6.9,
    "holiday_locations": ["Offshore", "Karachi"],
    # Email. Recipients are ordinary config, not secrets -- no password is ever
    # stored for email, because Outlook sends through the user's own authenticated
    # profile.
    "email_recipients": [],
    # A SECOND list, on purpose. The weekly task and the test button must not share
    # one: with a single list every test send goes to the whole team, and testing
    # safely means editing the saved list and remembering to put it back.
    "email_schedule_recipients": [],
    "email_subject": None,
    "email_sender": None,
    "email_schedule_day": "MON",
    "email_schedule_time": "09:00",
}
_SECRET_HINTS = ("password", "pass", "secret", "token", "key")


def config_path() -> Path:
    return Path.home() / ".contoso" / "wtr_settings.json"


def _is_secret(name: str) -> bool:
    return any(hint in name.lower() for hint in _SECRET_HINTS)


def suite_portal_url() -> str:
    """The Support portal address from the suite's Settings tab.

    Policy-checked when saved there, and again where the browser uses it
    (wtr.cli's fetchers).
    """
    from reporting_suite.settings import store
    return store.load()["support_url"]


def _documents_dir() -> Path:
    """The user's Documents folder (follows OneDrive/known-folder redirection)."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    except Exception:                      # noqa: BLE001 - not Windows, or no shell
        pass
    return Path.home() / "Documents"


def default_output_root() -> str:
    return str(_documents_dir() / "Contoso Reports" / "Weekly Time Ledger")


def load(path: Path | None = None) -> dict:
    """Stored settings with the suite-resolved values filled in (see module doc)."""
    cfg = _load_stored(path)
    cfg["portal_url"] = suite_portal_url()
    if not cfg.get("output_root"):
        cfg["output_root"] = default_output_root()
    return cfg


def _load_stored(path: Path | None = None) -> dict:
    """Return settings, defaults filled in. A corrupt file falls back silently.

    Any key that looks like a secret is dropped on the way in too -- a save()
    written by an older version, or a hand-edited file, must not resurrect a
    secret into the running config.
    """
    target = Path(path) if path else config_path()
    cfg = dict(DEFAULTS)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return cfg
    cfg.update({k: v for k, v in data.items() if not _is_secret(k)})
    return cfg


def save(cfg: dict, path: Path | None = None) -> Path:
    """Write settings, dropping anything that looks like a secret."""
    target = Path(path) if path else config_path()
    stored = _load_stored(target)
    merged = {**DEFAULTS, **cfg}
    # The suite-resolved values are not written back: the file keeps its own.
    merged["portal_url"] = stored["portal_url"]
    if not stored.get("output_root") and merged.get("output_root") == default_output_root():
        merged["output_root"] = stored.get("output_root")
    target.parent.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in merged.items() if not _is_secret(k)}
    target.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n",
                       encoding="utf-8")
    return target
