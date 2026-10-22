"""Mounts the Resource Matrix as the suite's "Resource Matrix" tab.

The app's own window is embedded as a child widget. Its Matrix and Roster tabs
(and the drill-down tabs it opens) stay inside it as sub-tabs. Sign-in is the
suite's shared Support-portal session; when none is set up, the app's refresh
routes to Settings through `inner.suite_show_settings`.

rmx has no settings form, so its Settings section shows the values it is using,
read-only (reporting_suite.adapters.rmx_settings). The section refreshes whenever rmx
remembers a new period.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

TAB = "Resource Matrix"


def _settings_widget(model) -> QWidget:
    from reporting_suite.adapters.rmx_settings import RmxSettingsView
    return RmxSettingsView(model)


def mount(window, settings_tab) -> QWidget:
    from rmx.gui.main_window import MainWindow

    from reporting_suite.settings.app_models import model_for
    model = model_for("rmx")

    inner = MainWindow(splash=None, embedded=True)
    inner.setWindowFlags(Qt.Widget)
    inner.suite_show_settings = window.show_settings
    window.set_app_widget(TAB, inner)

    # rmx saves the window it last showed itself; tell the Settings view.
    remember = inner._remember_period
    shown_period: list = [None]

    def remember_and_notify(period) -> None:
        remember(period)
        shown_period[0] = period
        model.changed.emit()
    inner._remember_period = remember_and_notify
    _observe_matrix(inner, shown_period)

    view = _settings_widget(model)
    settings_tab.add_app_section(TAB, view)
    inner.settings_view = view
    _attach_links(window, inner)
    return inner


def _observe_matrix(inner, shown_period: list) -> None:
    """Home's key numbers: the "All departments" row's Utilisation in the matrix just
    shown, as rmx formats it, with the period's label. Observed by wrapping the
    matrix view's show_matrix (the period comes from _remember_period, which _refresh
    calls just before it). An empty month (no people) is not recorded. The write is
    off the GUI thread. No rmx code changes."""
    view = inner.matrix_view
    show = view.show_matrix

    def show_and_record(matrix, rows_by_user) -> None:
        show(matrix, rows_by_user)
        try:
            from datetime import datetime

            from rmx.gui.labels import format_percent_short

            from reporting_suite.shell import home_summary
            company, period = matrix.company, shown_period[0]
            if not company.headcount or period is None:
                return
            value = company.utilisation
            values = {"utilisation_pct": value,
                      "utilisation_label": format_percent_short(value, "utilisation"),
                      "period": period.label,
                      "when": datetime.now().isoformat(timespec="seconds")}
        except Exception:                   # noqa: BLE001 - never break a refresh
            return
        inner._summary_write = home_summary.update_async("rmx", **values)
    view.show_matrix = show_and_record


def _record_pdf(path) -> None:
    from datetime import datetime

    from reporting_suite.shell import home_summary
    home_summary.update("rmx", last_pdf=str(path),
                        when=datetime.now().isoformat(timespec="seconds"))


def _attach_links(window, inner) -> None:
    """"Open last PDF" at the tab's top right. The path is recorded by wrapping
    rmx.gui.pdf_export.export_pdf (looked up at call time by Save as PDF), so no
    rmx code changes; only a save that succeeds is recorded."""
    from rmx.gui import pdf_export

    from reporting_suite.shell.report_links import LABELS, ReportLinks, last_reports
    links = ReportLinks(LABELS["rmx"], provider=lambda: last_reports("rmx"))
    inner.report_links = links
    original = pdf_export.export_pdf
    if not getattr(original, "_suite_wrapped", False):
        def export_and_record(path, *args, **kwargs):
            pages = original(path, *args, **kwargs)
            _record_pdf(path)
            _refresh_current()
            return pages
        export_and_record._suite_wrapped = True
        export_and_record._suite_original = original
        pdf_export.export_pdf = export_and_record
    _CURRENT[0] = links
    if hasattr(window, "attach_report_links"):
        window.attach_report_links(TAB, links)


_CURRENT: list = [None]


def _refresh_current() -> None:
    try:
        if _CURRENT[0] is not None:
            _CURRENT[0].refresh()
    except RuntimeError:                    # the widget was already deleted
        pass


def last_run() -> tuple[str, str | None]:
    """The period last looked at, with the data folder; never raises.

    rmx records no refresh time, only the window last viewed. With no window
    recorded the answer is "—" and the data folder."""
    from reporting_suite.adapters._when import NEVER
    try:
        import json
        from pathlib import Path

        from rmx.store import settings as st
        path = st.settings_path()
        if not path.is_file():
            return NEVER
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return NEVER
        cfg = st.load()
        folder = cfg.resolved_data_folder()
        shown = str(folder) if Path(folder).is_dir() else None
        if cfg.last_start and cfg.last_end:
            return (f"{cfg.last_start} to {cfg.last_end}", shown)
        return ("—", shown)
    except Exception:                       # noqa: BLE001
        return NEVER
