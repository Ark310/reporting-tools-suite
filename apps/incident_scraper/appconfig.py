"""Non-secret app config (~/.contoso/incident_settings.json). No passwords here.

In the Contoso Reporting Suite an unset `output_dir` resolves on load to
Documents/Contoso Reports/Incident Reports (spec 11.6) and that default is never
written back. A relative folder (the old default "output") counts as unset: it
resolved against the exe's working folder, which in the suite is not where the
store was. load() then sets `_legacy_output_dir` so the Run & report tab can say
so once (ruling R19); nothing is moved and the file keeps its value. An absolute
folder the user has set still wins. `portal_url` and `username` are no longer used (the suite's Settings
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

def _unset(value) -> bool:
    return not value or not Path(str(value)).is_absolute()

def load(path=None) -> dict:
    cfg = _load_stored(Path(path) if path else config_path())
    stored = cfg.get("output_dir")
    if _unset(stored):
        if stored:
            cfg["_legacy_output_dir"] = stored
        cfg["output_dir"] = default_output_dir()
    return cfg

def save(cfg, path=None) -> Path:
    p = Path(path) if path else config_path()
    merged = {k: v for k, v in {**_DEFAULTS, **cfg}.items() if not k.startswith("_")}
    # The resolved Documents default is not pinned into the file; a relative value
    # that load() set aside stays as it was.
    stored = _load_stored(p).get("output_dir")
    if merged.get("output_dir") == default_output_dir() and _unset(stored):
        merged["output_dir"] = stored
    p.parent.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in merged.items() if k not in _SECRET_KEYS}
    p.write_text(json.dumps(clean, indent=2, ensure_ascii=False), encoding="utf-8")
    return p
