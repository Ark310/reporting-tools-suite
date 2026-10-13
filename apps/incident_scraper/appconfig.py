"""Non-secret app config (~/.contoso/incident_settings.json). No passwords here."""
from __future__ import annotations
import json
from pathlib import Path

_DEFAULTS = {
    "portal_url": "https://portal.contoso.example",
    "username": None,
    "output_dir": "output",
    "workers": 4,
    "pseudonymize": False,
    "effort_weights": {"quality": 0.45, "volume": 0.25, "recurrence": 0.30},
    "reason_weights": {"Negligence": 3.0},
    "sentiment_weights": {"description": 0.25, "initial_review": 0.20,
                          "resolution": 0.45, "comments": 0.10},
    "open_last_on_startup": False,
    "window_geometry": None,
}
_SECRET_KEYS = {"password", "pass", "secret"}

def config_path() -> Path:
    return Path.home() / ".contoso" / "incident_settings.json"

def load(path=None) -> dict:
    p = Path(path) if path else config_path()
    cfg = dict(_DEFAULTS)
    try:
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            for k, v in data.items():
                if k not in _SECRET_KEYS:
                    cfg[k] = v
    except Exception:
        pass
    return cfg

def save(cfg, path=None) -> Path:
    p = Path(path) if path else config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in {**_DEFAULTS, **cfg}.items() if k not in _SECRET_KEYS}
    p.write_text(json.dumps(clean, indent=2, ensure_ascii=False), encoding="utf-8")
    return p
