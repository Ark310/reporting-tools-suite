"""The suite's own log file, with portal passwords masked out of every record.

log_dir() is %LOCALAPPDATA%\\Contoso Reporting Suite\\logs: per user, never
synced, created with the user's default ACL. install() attaches a rotating file
handler there (2 MB per file, the current file plus four backups) and a filter
that masks the saved Support and Reports portal passwords, raw and encoded.

The passwords are read from Windows Credential Manager once, on the first record
that needs them, and cached in memory. Settings calls invalidate() whenever it
saves or forgets a sign-in, so the next record reloads them. Nothing here ever
logs a password or anything derived from one.

App code that writes its own logs keeps doing so where it always has (Incident's
run log under its output folder); their records also reach this file through
the root logger, masked.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
import threading
from pathlib import Path

from reporting_suite.security.redact import redact_all

LOG_NAME = "suite.log"
MAX_BYTES = 2 * 1024 * 1024
BACKUPS = 4                     # the current file plus four: at most 5 x 2 MB
_FMT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
PORTALS = ("support", "reports")

_lock = threading.Lock()
_cache: tuple[str, ...] | None = None
_busy = threading.local()       # set while this thread is reading the vault
_handler: logging.Handler | None = None
_suite_level: int | None = None  # the "reporting_suite" logger's level before install()


def log_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    d = Path(base) / "Contoso Reporting Suite" / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def invalidate() -> None:
    """Forget the cached passwords; the next record that is logged reloads them."""
    global _cache
    with _lock:
        _cache = None


def _usernames() -> dict:
    """Saved usernames, read without side effects (store.load() would set a
    corrupt settings file aside; a log record must never do that)."""
    try:
        from reporting_suite.settings import store
        data = json.loads(store.settings_path().read_text("utf-8"))
    except Exception:           # noqa: BLE001 - no file, unreadable: no usernames
        return {}
    if not isinstance(data, dict):
        return {}
    return {p: str(data.get(f"{p}_username") or "") for p in PORTALS}


def _load() -> tuple[str, ...]:
    from reporting_suite.settings import secrets
    users = _usernames()
    out = []
    for portal in PORTALS:
        user = users.get(portal, "")
        if user:
            pw = secrets.load_password(portal, user)
            if pw:
                out.append(pw)
    return tuple(out)


def current_secrets() -> tuple[str, ...]:
    """The cached passwords, loading them if Settings changed since the last load.
    A record logged while this thread is itself reading the vault (keyring's own
    logging) gets whatever was cached before, never a second vault read."""
    global _cache
    if getattr(_busy, "on", False):
        return _cache or ()
    with _lock:
        if _cache is not None:
            return _cache
        _busy.on = True
        try:
            _cache = _load()
        except Exception:       # noqa: BLE001 - a vault failure must not break logging
            _cache = ()
        finally:
            _busy.on = False
        return _cache


class RedactFilter(logging.Filter):
    """Masks the portal passwords in the message, its arguments and any traceback.
    Never drops a record."""

    def __init__(self, secrets_source=current_secrets):
        super().__init__()
        self._source = secrets_source

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            secrets = self._source()
            if not secrets:
                return True
            try:
                msg = record.getMessage()
            except Exception:   # noqa: BLE001 - a malformed record is left to logging
                return True
            masked = redact_all(msg, secrets)
            if masked != msg:
                record.msg, record.args = masked, None
            if record.exc_info and not record.exc_text:
                record.exc_text = logging.Formatter().formatException(record.exc_info)
            if record.exc_text:
                record.exc_text = redact_all(record.exc_text, secrets)
            if record.stack_info:
                record.stack_info = redact_all(record.stack_info, secrets)
        except Exception:       # noqa: BLE001 - logging must never raise into the app
            pass
        return True


def install(level: int = logging.INFO) -> logging.Handler | None:
    """Attach the suite's rotating, redacting log file to the root logger.
    Idempotent. Returns None (and logs nothing) if the folder cannot be created."""
    global _handler, _suite_level
    if _handler is not None:
        return _handler
    try:
        path = log_dir() / LOG_NAME
        handler = logging.handlers.RotatingFileHandler(
            path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8", delay=True)
    except OSError:
        return None
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(_FMT))
    handler.addFilter(RedactFilter())
    # The root level is left alone, so third-party libraries log exactly what they
    # did before (warnings and up). Only the suite's own logger is opened to INFO;
    # app loggers keep the levels they set themselves (Incident sets INFO per run).
    suite = logging.getLogger("reporting_suite")
    if suite.level == logging.NOTSET:
        _suite_level = suite.level
        suite.setLevel(level)
    logging.getLogger().addHandler(handler)
    _handler = handler
    return handler


def uninstall() -> None:
    """Remove the handler install() added and restore the suite logger's level (tests)."""
    global _handler, _suite_level
    if _handler is None:
        return
    logging.getLogger().removeHandler(_handler)
    if _suite_level is not None:
        logging.getLogger("reporting_suite").setLevel(_suite_level)
        _suite_level = None
    try:
        _handler.close()
    finally:
        _handler = None
