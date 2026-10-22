"""Resource Matrix's section in the Settings tab: its real settings, read-only.

rmx has no settings form. Its GUI lets the operator choose only the period and
the capacity basis, on the Matrix tab, and it remembers the last window viewed
itself. The other persisted values (data folder, attribution, default basis,
hours per day, auto-refresh) cannot be changed from the app. So this view shows
the values rmx is actually using, read-only, and adds no new settings. It
re-reads them when shown and whenever the shared model says they changed.
"""
from __future__ import annotations

from PySide6.QtWidgets import QFormLayout, QLineEdit, QVBoxLayout, QWidget

NOTE = ("Resource Matrix has no settings to edit. The period and capacity basis are "
        "chosen on its Matrix tab, and it remembers the window you last viewed. "
        "These are the values it is using now.")

# (key, label)
ROWS = (
    ("data_folder", "Data folder (portal exports)"),
    ("attribution", "Allocation attribution"),
    ("basis", "Default capacity basis"),
    ("hours_per_day", "Hours per day"),
    ("auto_refresh", "Refresh when the tab opens"),
    ("last_window", "Window last viewed"),
)
_BASIS = {"to_date": "To date", "full_month": "Whole month"}


def shown_values(raw: dict) -> dict:
    """The model's dict as the text each row shows."""
    from rmx.store.settings import Settings
    known = {k: v for k, v in raw.items() if k in Settings.__dataclass_fields__}
    cfg = Settings(**known)
    hours = cfg.hours_per_day
    try:
        hours_text = f"{float(hours):g}"
    except (TypeError, ValueError):
        hours_text = str(hours)
    if cfg.last_start and cfg.last_end:
        window = f"{cfg.last_start} to {cfg.last_end}"
        if cfg.last_basis in _BASIS:
            window += f" ({_BASIS[cfg.last_basis].lower()})"
    else:
        window = "—"
    folder = str(cfg.resolved_data_folder())
    return {
        "data_folder": folder if cfg.data_folder else f"{folder}  (default)",
        "attribution": cfg.attribution_mode.title,
        "basis": _BASIS[cfg.basis_mode.value],
        "hours_per_day": hours_text,
        "auto_refresh": "On" if cfg.auto_refresh else "Off",
        "last_window": window,
    }


class RmxSettingsView(QWidget):
    def __init__(self, model, parent=None):
        super().__init__(parent)
        from reporting_suite.settings.app_section import note
        self._model = model
        self.fields: dict[str, QLineEdit] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(note(NOTE))
        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        for key, label in ROWS:
            edit = QLineEdit()
            edit.setReadOnly(True)
            edit.setObjectName(f"rmxSetting_{key}")
            if key == "data_folder":
                edit.setProperty("pii", True)   # blurred in user-guide screenshots
            self.fields[key] = edit
            form.addRow(label, edit)
        lay.addLayout(form)
        model.bind(self, self.reload)
        self.reload()

    def reload(self) -> None:
        try:
            values = shown_values(self._model.load())
        except Exception:                   # noqa: BLE001 - a settings view must not break the tab
            return
        for key, text in values.items():
            self.fields[key].setText(text)
            self.fields[key].setCursorPosition(0)

    def value(self, key: str) -> str:
        return self.fields[key].text()

    def showEvent(self, event):  # noqa: N802 - Qt API
        self.reload()
        super().showEvent(event)
