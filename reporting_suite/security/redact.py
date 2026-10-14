"""Mask a secret in text, in every form it is likely to appear in.

A password typed into a browser form can come back in an error message raw, URL
encoded (a failed request's URL or form body), HTML escaped (a page snippet) or
JSON escaped (a driver protocol message). Replacing only the raw string leaves the
other forms readable, so all of them are masked.

Secrets shorter than MIN_LEN are only masked when they are the whole text: masking
every "ab" in a log line would garble it and reveal the secret by where the gaps
are. Callers that must also mask short raw secrets (Report Downloader's worker
keeps its original raw replace) do that themselves.
"""
from __future__ import annotations

import html
import json
import re
from urllib.parse import quote, quote_plus

MASK = "***"
MIN_LEN = 4


def forms(secret: str) -> list[str]:
    """Every distinct encoded form of `secret`, longest first."""
    if not secret:
        return []
    found = {
        secret,
        quote(secret),
        quote(secret, safe=""),
        quote_plus(secret),
        quote_plus(secret, safe=""),
        html.escape(secret, quote=True),
        html.escape(secret, quote=False),
        # Other common spellings of an escaped apostrophe.
        html.escape(secret, quote=True).replace("&#x27;", "&#39;"),
        html.escape(secret, quote=True).replace("&#x27;", "&apos;"),
        json.dumps(secret)[1:-1],
        json.dumps(secret, ensure_ascii=False)[1:-1],
    }
    found.discard("")
    return sorted(found, key=len, reverse=True)


_PCT = re.compile(r"%([0-9A-Fa-f]{2})")


def _hexdigit(c: str) -> str:
    return f"[{c.upper()}{c.lower()}]" if c.isalpha() else c


def _pattern(form: str) -> str:
    """Regex for one form. Percent escapes match in either hex case (%2F and %2f);
    every other character matches exactly."""
    out, pos = [], 0
    for m in _PCT.finditer(form):
        out.append(re.escape(form[pos:m.start()]))
        out.append("%" + "".join(_hexdigit(c) for c in m.group(1)))
        pos = m.end()
    out.append(re.escape(form[pos:]))
    return "".join(out)


def redact(text: str, secret: str) -> str:
    """`text` with the raw secret and its URL, HTML and JSON encoded forms masked."""
    if not text or not secret:
        return text
    if len(secret) < MIN_LEN:
        return MASK if text == secret else text
    pattern = "|".join(_pattern(f) for f in forms(secret))
    return re.sub(pattern, MASK, text)


def redact_all(text: str, secrets) -> str:
    """`redact` for several secrets at once (empty ones are skipped)."""
    for s in secrets:
        if s:
            text = redact(text, s)
    return text
