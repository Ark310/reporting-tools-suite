"""Backlog / bottleneck analysis.

The portal has no close date, so "how long did it take" is unknowable. What IS
knowable is how long an incident has been OPEN: age = today - created_date for
any incident whose status is present and not "Closed". That plus backlog counts
by category/severity/assignee/client is the bottleneck lens.
"""
from __future__ import annotations
from collections import Counter
from .aggregate import _parse

_CLOSED = "Closed"
_MISSING = {"assigned_to": "(unassigned)"}

def is_open(rec: dict) -> bool:
    status = rec.get("status")
    return bool(status) and status != _CLOSED

def age_days(rec: dict, today: str) -> int | None:
    created, now = _parse(rec.get("created_date")), _parse(today)
    if created and now:
        return (now - created).days
    return None

def open_incidents(records: list[dict]) -> list[dict]:
    return [r for r in records if is_open(r)]

def oldest_open(records: list[dict], today: str, limit: int = 20) -> list[dict]:
    rows = []
    for r in open_incidents(records):
        age = age_days(r, today)
        if age is None:
            continue
        rows.append({
            "incident_id": r.get("incident_id"), "age_days": age,
            "status": r.get("status"), "category": r.get("category"),
            "severity": r.get("severity"), "assigned_to": r.get("assigned_to"),
            "client_name": r.get("client_name"), "title": r.get("title"),
        })
    rows.sort(key=lambda d: (-d["age_days"], str(d["incident_id"])))
    return rows[:limit]

def backlog_by(records: list[dict], key: str) -> list[tuple[str, int]]:
    label = _MISSING.get(key, "(none)")
    c = Counter((r.get(key) or label) for r in open_incidents(records))
    return c.most_common()
