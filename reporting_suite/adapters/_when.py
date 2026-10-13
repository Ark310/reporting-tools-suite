"""Shared helpers for the adapters' last_run()."""
from __future__ import annotations

NEVER: tuple[str, None] = ("never", None)


def stamp(iso: str) -> str:
    from incident_scraper.report.brand import friendly_stamp
    return friendly_stamp(iso)
