"""Per-run log file under <output>/logs/.

Internal-only, alongside output/data/, and deliberately NOT pseudonymized: it is a
local diagnostic and the raw store beside it already holds the same values. The
--pseudonymize toggle governs the shared artifacts (report.html, incidents.xlsx).
Credentials are never logged anywhere.
"""
from __future__ import annotations
import logging
from datetime import datetime
from pathlib import Path

log = logging.getLogger("incident_scraper")
_FMT = "%(asctime)s %(levelname)s %(message)s"


def stamp_now() -> str:
    return datetime.now().strftime("%Y-%m-%d-%H%M%S")


def open_run_log(output_dir, *, stamp: str):
    """Attach a file handler for this run. Returns None (after a warning) if the
    file cannot be opened - a run must never fail because its log could not be
    written."""
    try:
        logs = Path(output_dir) / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(logs / f"run-{stamp}.log", encoding="utf-8")
    except OSError as exc:
        log.warning("could not open the run log file: %s", exc)
        return None
    handler.setFormatter(logging.Formatter(_FMT))
    log.setLevel(logging.INFO)
    log.addHandler(handler)
    return handler


def close_run_log(handler) -> None:
    if handler is None:
        return
    try:
        log.removeHandler(handler)
        handler.close()
    except Exception:
        pass
