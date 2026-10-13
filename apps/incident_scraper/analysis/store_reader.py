"""Load the Plan 1 scrape store (per-incident JSON + change log)."""
from __future__ import annotations
import json
import logging
from pathlib import Path

log = logging.getLogger("incident_scraper")

def load_records(output_dir) -> list[dict]:
    data_dir = Path(output_dir) / "data"
    recs = []
    if data_dir.exists():
        for p in data_dir.glob("incident_*.json"):
            try:
                recs.append(json.loads(p.read_text(encoding="utf-8")))
            except Exception as exc:
                # Surface the skip — a silently dropped incident would understate
                # every count/leaderboard with no signal (mirrors Plan 1 state.py).
                log.warning("skipping unreadable %s: %s", p.name, type(exc).__name__)
                continue
    recs.sort(key=lambda r: int(r.get("incident_id", 0)))
    return recs

def load_change_log(output_dir) -> list[dict]:
    """Parse change_log.jsonl, dropping exact-duplicate rows (order-preserving).
    Plan 1's state._diff_fields can re-append an identical diff after a crash
    between the change-log write and the state journal write; dedup here honors
    that documented handoff so trends aren't skewed by duplicates."""
    path = Path(output_dir) / "state" / "change_log.jsonl"
    out = []
    seen: set[str] = set()
    if path.exists():
        for ln in path.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                row = json.loads(ln)
            except Exception:
                log.warning("skipping unparseable change-log line")
                continue
            key = json.dumps(row, sort_keys=True, ensure_ascii=False)
            if key in seen:
                continue
            seen.add(key)
            out.append(row)
    return out
