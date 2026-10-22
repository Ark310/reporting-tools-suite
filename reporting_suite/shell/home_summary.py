"""home_summary.json: small facts the suite remembers for Home and the view-last-report
buttons (the last PDF / Excel each app saved, the headline numbers of each app's last
run, the getting-started checklist flags under "_checklist"). Lives beside
settings.json in %APPDATA%.

read() never raises and never writes; update() never raises (failures are logged).
update_async() does the same write on a short-lived thread, for callers on the GUI
thread."""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from pathlib import Path

_log = logging.getLogger("reporting_suite")
_lock = threading.Lock()


def path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / "Contoso Reporting Suite" / "home_summary.json"


def read() -> dict:
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
    except Exception:                       # noqa: BLE001 - missing or corrupt: nothing known
        return {}
    return data if isinstance(data, dict) else {}


def update(app: str, **values) -> None:
    try:
        with _lock:
            _merge_and_write(app, values)
    except Exception:                       # noqa: BLE001
        _log.warning("could not update home_summary.json", exc_info=True)


def update_async(app: str, **values) -> threading.Thread:
    """update() on a daemon thread; returns the thread (tests join it)."""
    t = threading.Thread(target=update, args=(app,), kwargs=values,
                         name="home-summary-write", daemon=True)
    t.start()
    return t


def _merge_and_write(app: str, values: dict) -> None:
    tmp_name = None
    try:
        data = read()
        section = data.get(app)
        if not isinstance(section, dict):
            section = {}
        section.update(values)
        data[app] = section
        p = path()
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=p.parent, prefix="home_summary.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp_name, p)
        tmp_name = None
    finally:
        if tmp_name:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
