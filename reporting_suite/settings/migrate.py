"""Find sign-ins saved by the old standalone apps and copy one into the suite.

find_legacy() only reads. Nothing is imported until the operator confirms in
Settings and import_legacy() is called for that item. Passwords stay behind a
getter so a Legacy can be listed, logged or shown without carrying a secret.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from reporting_suite.settings import secrets, store
from reporting_suite.settings.url_policy import UrlRejected, check

KB_SERVICE = "ContosoKBScraper-TicketPortal"       # Weekly Time Ledger + Incident Reports
RMX_SERVICE = "ContosoResourceMatrix"
RMX_USERNAME_KEY = "portal-username"


@dataclass
class Legacy:
    portal: str                      # "support" or "reports"
    source: str                      # the old app's name, shown to the operator
    username: str
    password_getter: Callable[[], str] = field(repr=False, compare=False)
    url: str = ""                    # the old app's portal address, if it had one


def _vault_get(service: str, key: str) -> str:
    try:
        import keyring
        return keyring.get_password(service, key) or ""
    except Exception:
        return ""


def _json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _kb_items() -> list[Legacy]:
    # Same file names and "username" key as apps/wtr/store/config.py and
    # apps/incident_scraper/appconfig.py.
    base = Path.home() / ".contoso"
    by_user: dict[str, Legacy] = {}
    for source, name in (("Weekly Time Ledger", "wtr_settings.json"),
                         ("Incident Reports", "incident_settings.json")):
        cfg = _json(base / name)
        raw = cfg.get("username")
        user = str(raw).strip() if raw is not None else ""
        if not user or not _vault_get(KB_SERVICE, user):
            continue
        if user in by_user:
            by_user[user].source += " and " + source
            continue
        by_user[user] = Legacy("support", source, user,
                               lambda u=user: _vault_get(KB_SERVICE, u),
                               url=cfg.get("portal_url") or "")
    return list(by_user.values())


def _rmx_items() -> list[Legacy]:
    user = _vault_get(RMX_SERVICE, RMX_USERNAME_KEY).strip()
    if not user or not _vault_get(RMX_SERVICE, user):
        return []
    return [Legacy("support", "Resource Matrix", user,
                   lambda u=user: _vault_get(RMX_SERVICE, u))]


def _rd_items() -> list[Legacy]:
    try:
        from report_downloader import config as rd
        path = rd.default_config_path()
        if not path.exists():
            return []
        cfg = rd.load(path)
    except Exception:
        return []
    if not cfg.username or not cfg.password:
        return []

    def getter(p=path) -> str:
        try:
            return rd.load(p).password
        except Exception:
            return ""
    return [Legacy("reports", "Report Downloader", cfg.username, getter, url=cfg.url or "")]


def find_legacy() -> list[Legacy]:
    found: list[Legacy] = []
    for finder in (_kb_items, _rmx_items, _rd_items):
        try:
            found.extend(finder())
        except Exception:
            pass
    # The same account saved by two apps is offered once.
    out, seen = [], {}
    for item in found:
        item.username = str(item.username).strip() if item.username is not None else ""
        if not item.username:
            continue                 # a malformed legacy config is skipped, never fatal
        key = (item.portal, item.username.lower())
        if key in seen:
            seen[key].source += " and " + item.source
        else:
            seen[key] = item
            out.append(item)
    return out


def import_legacy(item: Legacy) -> bool:
    """Copy one confirmed sign-in into the suite's vault entry and settings."""
    password = item.password_getter()
    if not item.username or not password:
        return False
    cfg = store.load()
    cfg.pop("_load_error", None)
    old_user = cfg.get(f"{item.portal}_username", "")
    if not secrets.save_password(item.portal, item.username, password):
        return False
    del password
    if old_user and old_user != item.username:
        secrets.forget(item.portal, old_user)
    cfg[f"{item.portal}_username"] = item.username
    if item.url:
        try:
            cfg[f"{item.portal}_url"] = check(item.portal, item.url)
        except UrlRejected:
            pass                     # keep the suite's own address
    store.save(cfg)
    return True
