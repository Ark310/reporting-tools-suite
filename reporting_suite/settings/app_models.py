"""One shared settings model per app, so its two views stay in step.

Each app's settings widget appears twice: on the app's own tab and in the
suite's Settings tab. Both views are bound to the same AppSettingsModel. A view
saves through `model.save(values)`. The model re-reads the file immediately before
writing, merges in only the keys that view owns, and writes using the app's own
save function. Then it emits `changed`, and every bound view calls `reload()`.
The signal is delivered synchronously, so the other view is up to date before
`save()` returns.

The app's own load and save functions are used unchanged and looked up at call
time, so file formats, locations, keys, defaults and validation are the app's.
Nothing here runs on another thread: a save is one small read and one small write,
the same as each app already did on the GUI thread.
"""
from __future__ import annotations

import dataclasses
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal


class AppSettingsModel(QObject):
    """The settings one app persists, shared by every view of them."""

    changed = Signal()

    def __init__(self, app: str, load: Callable[[], Any], save: Callable[[Any], Any],
                 *, hidden: tuple[str, ...] = (), parent: QObject | None = None):
        super().__init__(parent)
        self.app = app
        self._load = load
        self._save = save
        self._hidden = set(hidden)      # never handed to a view (secrets)

    def _fresh(self) -> Any:
        return self._load()

    def load(self) -> dict:
        """The app's settings as a plain dict (the app's own load, defaults filled)."""
        cfg = self._fresh()
        data = dataclasses.asdict(cfg) if dataclasses.is_dataclass(cfg) else dict(cfg)
        return {k: v for k, v in data.items() if k not in self._hidden}

    def save(self, values: dict) -> bool:
        """Merge `values` over the file as it is now, write it, tell every view.

        Returns False, writing nothing, when the app's loader reports the file
        could not be read (`read_failed`): its contents are unknown, so writing
        would blank whatever this view does not own."""
        cfg = self._fresh()
        if getattr(cfg, "read_failed", False):
            return False
        if dataclasses.is_dataclass(cfg):
            merged = dataclasses.replace(cfg, **values)
        else:
            merged = {**cfg, **values}
        self._save(merged)
        self.changed.emit()
        return True

    def bind(self, view: QObject, reload: Callable[[], None]) -> None:
        """Call `reload` on every change while `view` exists."""
        from shiboken6 import isValid

        def slot() -> None:
            if isValid(view):
                reload()
        self.changed.connect(slot)

        def unbind(*_a) -> None:
            try:
                self.changed.disconnect(slot)
            except Exception:                   # noqa: BLE001 - model already gone
                pass
        view.destroyed.connect(unbind)


# --- the four apps -----------------------------------------------------------------

def _incident() -> AppSettingsModel:
    from incident_scraper import appconfig
    return AppSettingsModel("incident", lambda: appconfig.load(), lambda c: appconfig.save(c))


def _wtr() -> AppSettingsModel:
    from wtr.store import config
    return AppSettingsModel("wtr", lambda: config.load(), lambda c: config.save(c))


def _downloader() -> AppSettingsModel:
    from report_downloader import config as cfg_mod

    def load():
        try:
            return cfg_mod.load()
        except Exception:                   # noqa: BLE001 - as the panel's _save_config
            return cfg_mod.Config()
    # The decrypted legacy password never leaves the model; save() still writes
    # it back exactly as config.save always did.
    return AppSettingsModel("downloader", load, lambda c: cfg_mod.save(c),
                            hidden=("password", "username"))


def _rmx() -> AppSettingsModel:
    from rmx.store import settings as st
    return AppSettingsModel("rmx", lambda: st.load(), lambda c: st.save(c))


_FACTORIES: dict[str, Callable[[], AppSettingsModel]] = {
    "incident": _incident, "wtr": _wtr, "downloader": _downloader, "rmx": _rmx,
}
_models: dict[str, AppSettingsModel] = {}


def model_for(app: str) -> AppSettingsModel:
    """The one shared model for `app` ("incident", "wtr", "downloader", "rmx")."""
    if app not in _models:
        _models[app] = _FACTORIES[app]()
    return _models[app]


def _reset() -> None:
    """Tests only: forget every model (and so every binding)."""
    _models.clear()
