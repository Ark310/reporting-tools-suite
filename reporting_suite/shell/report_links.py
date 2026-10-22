"""View-last-report buttons: a row of secondary buttons that open what an app last made.

Enabling is a plain "has a path" check; the one filesystem stat happens on click, so
nothing here blocks the GUI thread. A target that has vanished disables its button
and says "Report not found". Opening goes through the safe opener (folders, or
.xlsx/.html/.pdf/.csv files only).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

NOT_FOUND = "Report not found"
WRONG_TYPE = "Can't open this file type"
NONE_YET = "Nothing has been saved yet"

# Buttons per app tab (Incident's own last-report bar already has Open dashboard /
# Open Excel / Open folder, so the suite adds no row there).
LABELS = {
    "rmx": ["Open last PDF"],
    "wtr": ["Open last Excel", "Open last PDF"],
    "downloader": ["Open reports folder"],
}
_KEYS = {"rmx": {"Open last PDF": "last_pdf"},
         "wtr": {"Open last Excel": "last_xlsx", "Open last PDF": "last_pdf"}}


def apply_verdict(button, path) -> bool:
    """One stat on click. True if the path may be opened; otherwise disable the
    button and say why in its tooltip."""
    from reporting_suite.shell.opener import classify
    verdict = classify(str(path) if path else "")
    if verdict == "ok":
        return True
    button.setEnabled(False)
    button.setToolTip(NOT_FOUND if verdict == "missing" else WRONG_TYPE)
    return False


class ReportLinks(QWidget):
    def __init__(self, labels=(), provider: Callable[[], dict] | None = None, parent=None):
        super().__init__(parent)
        self._provider = provider
        self._paths: dict[str, str | None] = {}
        self._buttons: dict[str, QPushButton] = {}
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.setAlignment(Qt.AlignRight)
        self._lay = lay
        for label in labels:
            self._button(label)
        self.set_targets({})

    def button(self, label: str) -> QPushButton:
        return self._buttons[label]

    def _button(self, label: str) -> QPushButton:
        b = self._buttons.get(label)
        if b is None:
            b = QPushButton(label)
            b.setProperty("secondary", True)
            b.clicked.connect(lambda _=False, name=label: self._click(name))
            self._lay.addWidget(b)
            self._buttons[label] = b
        return b

    def set_targets(self, targets: dict) -> None:
        for label in targets:
            self._button(label)
        self._paths = {label: (targets.get(label) or None) for label in self._buttons}
        for label, b in self._buttons.items():
            path = self._paths[label]
            b.setEnabled(bool(path))
            b.setToolTip(str(path) if path else NONE_YET)

    def refresh(self) -> None:
        if self._provider is not None:
            try:
                self.set_targets(self._provider() or {})
            except Exception:               # noqa: BLE001 - a link row must never break a tab
                self.set_targets({})

    def _click(self, label: str) -> None:
        path = self._paths.get(label)
        b = self._buttons[label]
        if not apply_verdict(b, path):
            return
        from reporting_suite.shell.opener import open_output
        open_output(str(path))


def last_reports(app: str) -> dict:
    """The targets for an app's buttons (paths or None); never raises, never writes."""
    try:
        if app == "incident":
            from incident_scraper import appconfig
            from incident_scraper.gui.lastreport import read_last_report
            info = read_last_report(appconfig.load()["output_dir"]) or {}
            return {"Open dashboard": info.get("html") or None,
                    "Open Excel": info.get("xlsx") or None}
        if app in _KEYS:
            from reporting_suite.shell import home_summary
            section = home_summary.read().get(app)
            section = section if isinstance(section, dict) else {}
            return {label: (section.get(key) or None) for label, key in _KEYS[app].items()}
        if app == "downloader":
            return {"Open reports folder": _downloader_folder()}
    except Exception:                       # noqa: BLE001
        pass
    return {label: None for label in LABELS.get(app, [])}


def _downloader_folder() -> str | None:
    """The common parent of the four save folders in the Downloader's config."""
    import json

    from report_downloader import config as cfg_mod
    raw = json.loads(cfg_mod.default_config_path().read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return None
    folders = [raw.get(k) for k in ("output_folder_effort_pdf", "output_folder_effort_excel",
                                    "output_folder_momentum", "output_folder_billing")]
    folders = [f for f in folders if f and isinstance(f, str)]
    if not folders:
        return None
    try:
        common = os.path.commonpath(folders)
    except ValueError:
        return None
    return common if Path(common).anchor != common else None
