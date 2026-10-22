"""Resource Matrix's section in the Settings tab: its real settings, read-only.

rmx has no settings form. The period and capacity basis are chosen on its
Matrix tab, and it stores the last period viewed itself. The other persisted
values cannot be changed from the app. This view shows, read-only, the saved
values rmx actually reads: the data folder, attribution, auto-refresh and the
stored last period. It leaves out `basis` and `hours_per_day`, which rmx stores
but never reads: capacity uses the constant rmx.core.capacity.HOURS_PER_DAY,
and the basis comes from the Full-month toggle. No new settings are added. The
view re-reads the values when shown and whenever the shared model says they
changed.
"""
from __future__ import annotations

from PySide6.QtWidgets import QFormLayout, QLineEdit, QVBoxLayout, QWidget

NOTE = "Resource Matrix has no editable settings. These are the values saved on this PC."

# (key, label)
ROWS = (
    ("data_folder", "Data folder (portal exports)"),
    ("attribution", "Allocation attribution"),
    ("auto_refresh", "Refresh when the tab opens"),
    ("last_window", "Last period viewed (stored)"),
)
_BASIS = {"to_date": "To date", "full_month": "Whole month"}


def shown_values(raw: dict) -> dict:
    """The model's dict as the text each row shows."""
    from rmx.store.settings import Settings
    known = {k: v for k, v in raw.items() if k in Settings.__dataclass_fields__}
    cfg = Settings(**known)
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
