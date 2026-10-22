"""Mounts the Incident Report Scraper as the suite's "Incident Reports" tab.

Two sub-tabs: "Run & report" is the app's own window embedded as a child widget
(scope, run buttons, live log, last-report bar), and "Weights & settings" is its
settings form as a page. Sign-in is the suite's shared Support-portal session;
when none is set up, the run page's message links to the suite's Settings tab.

The suite's Settings tab shows a second SettingsPage. Both pages and the run page
are bound to one shared settings model (reporting_suite.settings.app_models), so a save
in either page shows in the other at once.
"""
from __future__ import annotations

import threading

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QTabWidget, QWidget

TAB = "Incident Reports"
RUN_TAB = "Run & report"
SETTINGS_TAB = "Weights & settings"


def _label(name: str) -> str:
    return name.replace("&", "&&")          # a bare & is a mnemonic in a tab label


def _settings_widget(model) -> QWidget:
    """The Settings tab's view: the same SettingsPage as the sub-tab, same model."""
    from PySide6.QtWidgets import QVBoxLayout
    from reporting_suite.settings.app_section import note, unnest_scrolls
    from incident_scraper.gui.settings_dialog import SettingsPage

    page = SettingsPage(model.load())
    page.persist = model.save
    model.bind(page, page.reload)
    unnest_scrolls(page)
    host = QWidget()
    lay = QVBoxLayout(host)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(note(f"The same settings as the tab's “{SETTINGS_TAB}” page; "
                       "saving here updates it too."))
    lay.addWidget(page)
    host.page = page
    return host


def mount(window, settings_tab) -> QWidget:
    from incident_scraper import appconfig
    from incident_scraper.gui.main_window import MainWindow
    from incident_scraper.gui.settings_dialog import SettingsPage

    from reporting_suite.settings.app_models import model_for
    model = model_for("incident")

    inner = MainWindow(embedded=True)
    inner.setWindowFlags(Qt.Widget)
    page = SettingsPage(appconfig.load())
    page.persist = model.save
    model.bind(page, page.reload)
    model.bind(inner, inner.reload_settings)

    tabs = QTabWidget()
    tabs.addTab(inner, _label(RUN_TAB))
    tabs.addTab(page, _label(SETTINGS_TAB))

    inner.show_settings_page = lambda: tabs.setCurrentWidget(page)
    inner.suite_show_settings = window.show_settings

    def on_suite_tab(_index: int) -> None:
        # The sign-in may have been set up in Settings since this tab was built.
        if window.tabs.currentWidget() is tabs:
            inner.refresh_creds_status()
    window.tabs.currentChanged.connect(on_suite_tab)

    # Standalone, the window refused to close mid-run; the suite keeps that rule.
    from reporting_suite.auth import hooks
    from incident_scraper.gui.main_window import RUN_IN_PROGRESS
    hooks.on_close_request(lambda: RUN_IN_PROGRESS if inner._thread is not None else None)

    _guard_open(inner)
    _observe_build()
    window.set_app_widget(TAB, tabs)
    view = _settings_widget(model)
    settings_tab.add_app_section(TAB, view)
    tabs.run_page, tabs.settings_page, tabs.settings_view = inner, page, view.page
    return tabs


def _guard_open(inner) -> None:
    """The last-report bar's buttons open through the suite's safe opener; a target
    that has vanished (or is a refused type) disables its button and opens nothing."""
    from reporting_suite.shell.opener import open_output
    from reporting_suite.shell.report_links import NOT_FOUND, WRONG_TYPE, apply_verdict
    original = inner._open

    def guarded(path):
        if not path:
            original(path)                  # the app's own "build a report first" line
            return
        last = getattr(inner, "_last", None) or {}
        for key, button in (("html", inner.open_html_btn), ("xlsx", inner.open_xlsx_btn),
                            ("dir", inner.open_dir_btn)):
            if last.get(key) == path:
                if not apply_verdict(button, path):
                    return
                break
        else:
            from reporting_suite.shell.opener import classify
            if classify(path) != "ok":
                return
        open_output(path)
    inner._open = guarded

    from PySide6.QtCore import QEvent, QObject

    class _ClearStale(QObject):
        """The app re-enables its buttons on a refresh; a "not found" tooltip from an
        earlier click would then be wrong, so clear it."""
        def eventFilter(self, obj, event):
            if (event.type() == QEvent.EnabledChange and obj.isEnabled()
                    and obj.toolTip() in (NOT_FOUND, WRONG_TYPE)):
                obj.setToolTip("")
            return False
    inner._stale_tooltip_filter = flt = _ClearStale(inner)
    for b in (inner.open_html_btn, inner.open_xlsx_btn, inner.open_dir_btn):
        b.installEventFilter(flt)


_KPIS = threading.local()


def _observe_build() -> None:
    """Home's key numbers: the total and open counts the build just put in the
    workbook and dashboard (context["kpis"]). Observed, not recomputed, by wrapping
    report_build.build_context (to see the context) and the worker's build_report
    (to record only a build that finished). Both run on the worker thread, so the
    write never touches the GUI thread. No incident_scraper code changes."""
    from incident_scraper import report_build
    from incident_scraper.gui import worker

    context = report_build.build_context
    if not getattr(context, "_suite_wrapped", False):
        def context_and_keep(*args, **kwargs):
            ctx = context(*args, **kwargs)
            try:
                _KPIS.value = dict(ctx["kpis"])
            except Exception:               # noqa: BLE001 - observing must never break a build
                _KPIS.value = None
            return ctx
        context_and_keep._suite_wrapped = True
        context_and_keep._suite_original = context
        report_build.build_context = context_and_keep

    build = worker.build_report
    if not getattr(build, "_suite_wrapped", False):
        def build_and_record(*args, **kwargs):
            _KPIS.value = None
            result = build(*args, **kwargs)
            _record_build(result, getattr(_KPIS, "value", None))
            return result
        build_and_record._suite_wrapped = True
        build_and_record._suite_original = build
        worker.build_report = build_and_record


def _record_build(result, kpis) -> None:
    try:
        from reporting_suite.shell import home_summary
        values = {"total": int(result["total"]), "when": result["generated_at"],
                  "scope": result.get("scope_label") or ""}
        if kpis and kpis.get("open_count") is not None:
            values["open"] = int(kpis["open_count"])
        home_summary.update("incident", **values)
    except Exception:                       # noqa: BLE001
        pass


def last_run() -> tuple[str, str | None]:
    """(when, output folder) from the report already on disk; never raises."""
    from reporting_suite.adapters._when import NEVER
    try:
        from incident_scraper import appconfig
        from incident_scraper.gui.lastreport import read_last_report
        info = read_last_report(appconfig.load()["output_dir"])
        if not info:
            return NEVER
        return (info["label"], info["dir"])
    except Exception:                       # noqa: BLE001 - a card must never break the shell
        return NEVER
