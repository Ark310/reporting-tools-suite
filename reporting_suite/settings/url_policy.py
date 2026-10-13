from __future__ import annotations
from urllib.parse import urlsplit

class UrlRejected(ValueError):
    pass

_RULES = {"support": ({"https"}, "portal.contoso.example"),
          "reports": ({"http", "https"}, "contoso.example")}

def check(portal: str, url: str) -> str:
    schemes, domain = _RULES[portal]
    parts = urlsplit((url or "").strip())
    host = (parts.hostname or "").lower()
    if (parts.scheme not in schemes or not host or parts.username or parts.password
            or not (host == domain or host.endswith("." + domain))):
        raise UrlRejected(f"Not an allowed {portal} portal address: {url!r}")
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{host}{port}{parts.path.rstrip('/')}"
