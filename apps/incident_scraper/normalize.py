"""Pure helpers: date normalization, text cleaning, content hashing."""
from __future__ import annotations
import hashlib
import json
import re
from datetime import datetime

_VOLATILE = {
    "scraped_at", "first_seen", "last_seen", "last_changed",
    "observed_closed_at", "content_hash", "sentiment",
}

def clean(raw: str | None) -> str:
    if not raw:
        return ""
    return re.sub(r"\s+", " ", str(raw)).strip()

def blank_if_placeholder(raw: str | None) -> str | None:
    val = clean(raw)
    if not val or val.lower().startswith("select "):
        return None
    return val

def parse_date(raw: str | None) -> str | None:
    val = clean(raw)
    if not val:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y"):
        try:
            return datetime.strptime(val, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None

def content_hash(record: dict) -> str:
    meaningful = {k: v for k, v in record.items()
                  if k not in _VOLATILE and not k.startswith("_")}
    blob = json.dumps(meaningful, sort_keys=True, ensure_ascii=False, default=str)
    digest = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    return f"sha256:{digest}"
