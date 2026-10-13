from __future__ import annotations
import re
from urllib.parse import urlsplit

class UrlRejected(ValueError):
    pass

_RULES = {"support": ({"https"}, "portal.contoso.example"),
          "reports": ({"http", "https"}, "contoso.example")}
_HOST_RE = re.compile(r"[a-z0-9.-]+")


def _bad_char(c: str) -> bool:
    return c.isspace() or ord(c) < 32 or ord(c) == 127


def check(portal: str, url: str) -> str:
    schemes, domain = _RULES[portal]
    # Only plain spaces are trimmed; a tab or newline at either end is rejected below.
    raw = (url or "").strip(" ")
    fail = UrlRejected(f"Not an allowed {portal} portal address.")
    # A backslash is treated as "/" by browsers, which would send credentials elsewhere.
    if not raw or "\\" in raw or any(_bad_char(c) for c in raw):
        raise fail
    try:
        parts = urlsplit(raw)
        host = (parts.hostname or "").lower()
        port = parts.port  # raises ValueError for out-of-range or non-numeric ports
    except ValueError:
        raise fail from None
    if (parts.scheme not in schemes or not host or parts.username is not None
            or parts.password is not None or not _HOST_RE.fullmatch(host)
            or ".." in host or host.startswith(".") or host.endswith(".")
            or not (host == domain or host.endswith("." + domain))):
        raise fail
    port_part = f":{port}" if port else ""
    return f"{parts.scheme}://{host}{port_part}{parts.path.rstrip('/')}"
