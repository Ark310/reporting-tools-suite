"""Client-name pseudonymization for shareable outputs (toggle).

Replaces every real client name with a stable ``Client-###`` code across the
structured ``client_name`` field AND all free text where the name can appear
verbatim (titles like ``"TKT 3531 - <Client> - ..."``, descriptions, review /
resolution text, fault comments) AND the change log's old/new diff values.
Scrubbing only the structured field would leak the real name through those paths.
"""
from __future__ import annotations
import json
from pathlib import Path

# Free-text record fields where a client name can appear verbatim.
_TEXT_FIELDS = ("title", "description", "initial_review_results",
                "resolution_immediate_actions")

def build_map(records) -> dict[str, str]:
    names = sorted({r.get("client_name") for r in records if r.get("client_name")})
    return {name: f"Client-{i:03d}" for i, name in enumerate(names, start=1)}

def _ordered(mapping) -> list[str]:
    # Longest real name first so a name that is a substring of another
    # (e.g. "Bank" vs "Bank of Acme") can't partially replace the longer one.
    return sorted((k for k in mapping if k), key=len, reverse=True)

def _scrub(value, mapping, order):
    """Recursively replace mapped client names inside strings / lists / dicts."""
    if isinstance(value, str):
        for real in order:
            if real in value:
                value = value.replace(real, mapping[real])
        return value
    if isinstance(value, list):
        return [_scrub(v, mapping, order) for v in value]
    if isinstance(value, dict):
        return {k: _scrub(v, mapping, order) for k, v in value.items()}
    return value

def apply(records, mapping) -> list[dict]:
    """Return copies of records with client names pseudonymized (non-mutating)."""
    order = _ordered(mapping)
    out = []
    for r in records:
        c = dict(r)                      # copy; never mutate the input record
        if c.get("client_name") in mapping:
            c["client_name"] = mapping[c["client_name"]]
        for f in _TEXT_FIELDS:
            if c.get(f):
                c[f] = _scrub(c[f], mapping, order)
        faults = c.get("fault_details")
        if isinstance(faults, list):
            c["fault_details"] = [
                _scrub(fd, mapping, order) if isinstance(fd, dict) else fd
                for fd in faults]
        out.append(c)
    return out

def apply_change_log(change_log, mapping) -> list[dict]:
    """Return copies of change-log rows with client names scrubbed from the
    diff values (old/new may be strings or, for fault_details diffs, lists of
    dicts). Non-mutating."""
    order = _ordered(mapping)
    out = []
    for e in change_log:
        e2 = dict(e)
        for key in ("old", "new"):
            if key in e2:
                e2[key] = _scrub(e2[key], mapping, order)
        out.append(e2)
    return out

def write_key(output_dir, mapping) -> Path:
    d = Path(output_dir) / "state"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "client_key.json"
    p.write_text(json.dumps(mapping, indent=2, ensure_ascii=False), encoding="utf-8")
    return p
