from __future__ import annotations
import json
import os
from pathlib import Path

DEFAULTS = {"support_url": "https://portal.contoso.example", "support_username": "",
            "reports_url": "http://reports.contoso.example", "reports_username": "",
            "incident": {}, "rmx": {}, "wtr": {}, "downloader": {}}
_SECRETISH = ("password", "pass", "secret", "token")

def settings_path() -> Path:
    return Path(os.environ["APPDATA"]) / "Contoso Reporting Suite" / "settings.json"

def _strip(d):
    if isinstance(d, dict):
        return {k: _strip(v) for k, v in d.items()
                if not any(s in k.lower() for s in _SECRETISH)}
    return d

def load() -> dict:
    p = settings_path()
    out = json.loads(json.dumps(DEFAULTS))
    if p.exists():
        try:
            text = p.read_text("utf-8")
        except OSError as e:            # held by antivirus/OneDrive: fine once released
            out["_load_error"] = ("Settings file could not be read right now and was left in place "
                                  f"({e.__class__.__name__}). Defaults are shown; try again shortly.")
            return out
        try:
            data = json.loads(text)
            if not isinstance(data, dict):
                raise ValueError("not a JSON object")
            out.update(_strip(data))
        except ValueError as e:         # JSONDecodeError and UnicodeDecodeError
            try:
                p.replace(p.with_name("settings.json.corrupt"))
                where = "was set aside"
            except OSError:
                where = "could not be moved aside"
            out["_load_error"] = f"Settings file was unreadable and {where} ({e.__class__.__name__})."
    return out

def save(d: dict) -> None:
    p = settings_path(); p.parent.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in _strip(d).items() if not k.startswith("_")}
    tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(clean, indent=2), "utf-8"); tmp.replace(p)
    try:                                # a changed username changes which password
        from reporting_suite.security import logs     # the log filter must mask
        logs.invalidate()
    except Exception:
        pass
