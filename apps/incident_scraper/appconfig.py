"""Non-secret app config (~/.contoso/incident_settings.json). No passwords here.

In the Contoso Reporting Suite an unset `output_dir` resolves on load to
Documents/Contoso Reports/Incident Reports (spec 11.6) and that default is never
written back; a folder the user has set (including the old relative "output")
still wins. `portal_url` and `username` are no longer used (the suite's Settings
tab holds sign-in) but are left in the file as they were."""
from __future__ import annotations
import json
from pathlib import Path

_DEFAULTS = {
    "portal_url": "https://portal.contoso.example",
    "username": None,
    "output_dir": None,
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

def _documents_dir() -> Path:
    """The user's Documents folder (follows OneDrive/known-folder redirection)."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    except Exception:
        pass
    return Path.home() / "Documents"

def default_output_dir() -> str:
    return str(_documents_dir() / "Contoso Reports" / "Incident Reports")

def _load_stored(p: Path) -> dict:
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

def load(path=None) -> dict:
    cfg = _load_stored(Path(path) if path else config_path())
    if not cfg.get("output_dir"):
        cfg["output_dir"] = default_output_dir()
    return cfg

def save(cfg, path=None) -> Path:
    p = Path(path) if path else config_path()
    merged = {**_DEFAULTS, **cfg}
    # The resolved Documents default is not pinned into the file.
    if merged.get("output_dir") == default_output_dir() and \
            not _load_stored(p).get("output_dir"):
        merged["output_dir"] = None
    p.parent.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in merged.items() if k not in _SECRET_KEYS}
    p.write_text(json.dumps(clean, indent=2, ensure_ascii=False), encoding="utf-8")
    return p
