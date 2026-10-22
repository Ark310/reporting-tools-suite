"""Mounts the Weekly Time Ledger as the suite's "Weekly Time Ledger" tab.

WTR's own window is embedded as a child widget, menu bar and all. Its Rules and
Email panes are tabs inside that window and stay there. The suite's Settings tab
shows a second RulesPanel and a second EmailPanel:

* Rules: both panels are bound to the window's one AppState, which is where WTR
  keeps the live rules, so an edit in either shows in the other at once. The
  Settings view's "Save rules" writes the five rule keys AppState.save writes
  (the four tunables plus holiday_locations, unchanged) through the shared
  settings model. On the tab they are still saved by "Save roster & selection",
  as before. A rule edit in either panel shows "Unsaved — press Save rules".
* Email: both panels save on every edit, as the tab always did, through the
  shared model. It writes only the three email keys, merged over the file as it
  is now. The tab used to write back its whole start-up copy of the config, which
  could put back stale rules. Each panel reloads when the other saves.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QWidget

TAB = "Weekly Time Ledger"
RULES_UNSAVED = "Unsaved — press Save rules"
RULES_SAVED = "Rules saved."
TEST_HINT_SETTINGS = "One address per line. Test sends are made from the tab's Email page."


def _settings_widget(inner, model) -> QWidget:
    """Second Rules and Email panels, bound to the window's state and the model."""
    from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout
    from reporting_suite.settings.app_section import SubTabs, note, unnest_scrolls
    from wtr.gui.email_panel import EmailPanel
    from wtr.gui.rules_panel import RulesPanel

    rules = RulesPanel()
    rules.set_state(inner.state)
    rules.rules_changed.connect(inner.rules_panel.refresh)
    inner.rules_panel.rules_changed.connect(rules.refresh)

    save_rules = QPushButton("Save rules")
    status = QLabel("")
    status.setObjectName("headerSubtitle")

    def on_save_rules() -> None:
        try:
            model.save(inner.state.settings_fields())
        except OSError as exc:
            status.setText(f"Could not save the rules: {exc}")
            return
        status.setText(RULES_SAVED)
    save_rules.clicked.connect(on_save_rules)
    # The rules live in memory until saved; say so after an edit in either panel.
    for panel in (rules, inner.rules_panel):
        panel.rules_changed.connect(lambda: status.setText(RULES_UNSAVED))

    def after_tab_save() -> None:
        # The tab's "Save roster & selection" writes the rules too (AppState.save).
        if inner.roster_status.text().startswith("saved") and status.text() == RULES_UNSAVED:
            status.setText(RULES_SAVED)
    inner.save_roster_button.clicked.connect(after_tab_save)

    rules_page = QWidget()
    rl = QVBoxLayout(rules_page)
    rl.setContentsMargins(12, 12, 12, 4)
    rl.addWidget(note("The same rules as the tab's Rules page; a change shows there at once. "
                      "Save rules keeps them for next time (the tab's “Save roster & "
                      "selection” saves them too)."))
    bar = QHBoxLayout()
    bar.addWidget(save_rules)
    bar.addWidget(status, 1)
    rl.addLayout(bar)
    rl.addWidget(unnest_scrolls(rules))

    email = EmailPanel()
    email.set_config(model.load())
    # A test send needs a report from a run, which lives on the tab.
    email.send_button.hide()
    from wtr.gui.email_panel import TEST_HINT
    for label in email.findChildren(QLabel):
        if label.text() == TEST_HINT:       # "Used only by the button below" (hidden here)
            label.setText(TEST_HINT_SETTINGS)
    email.settings_changed.connect(lambda: _save_email(inner, model, email))
    email_page = QWidget()
    el = QVBoxLayout(email_page)
    el.setContentsMargins(12, 12, 12, 4)
    el.addWidget(note("The same email settings as the tab's Email page, saved as you type. "
                      "Test sends are made from the tab's Email page."))
    el.addWidget(unnest_scrolls(email))

    tabs = SubTabs()
    tabs.setObjectName("wtrSettingsTabs")
    tabs.addTab(rules_page, "Rules")
    tabs.addTab(email_page, "Email")
    inner.settings_rules, inner.settings_email = rules, email
    inner.settings_rules_save, inner.settings_rules_status = save_rules, status
    return tabs


def _save_email(inner, model, panel) -> None:
    model.save(panel.values())
    inner._log("Email settings saved.")


def mount(window, settings_tab) -> QWidget:
    from reporting_suite.auth import hooks
    from wtr.gui.main_window import MainWindow

    from reporting_suite.settings.app_models import model_for
    model = model_for("wtr")

    inner = MainWindow(embedded=True)
    inner.setWindowFlags(Qt.Widget)
    window.set_app_widget(TAB, inner)
    view = _settings_widget(inner, model)
    settings_tab.add_app_section(TAB, view)

    # The tab's Email page saves through the model too (see the module doc).
    inner.email_panel.settings_changed.disconnect(inner._on_email_settings_changed)
    inner.email_panel.settings_changed.connect(
        lambda: _save_email(inner, model, inner.email_panel))

    def reload_email() -> None:
        cfg = model.load()
        inner.email_panel.reload(cfg)       # also refreshes inner._config in place
        inner.settings_email.reload(cfg)
    model.bind(inner, reload_email)

    def save_pending_roster() -> None:
        # Standalone, closing the window saved pending roster edits
        # (MainWindow.closeEvent). Embedded, the window is never closed on its
        # own, so the suite's shutdown closes it to run the same save.
        inner.close()

    hooks.on_shutdown(save_pending_roster)
    _attach_links(window, inner)
    _observe_runs(inner)
    return inner


def _shown_hours(text: str) -> float:
    """The figure a preview box shows ("1,234.50" or "1,234.50  (81.0%)")."""
    return float(text.split()[0].replace(",", ""))


def _observe_runs(inner) -> None:
    """Home's key numbers: the Total hours and Billable figures the preview's summary
    boxes show for a finished run, with the week (and the department, if the preview
    is filtered to one). Observed by wrapping the window's _cache_run, which
    _on_finished calls after the preview is filled; a restored cached report is not
    a run and is not recorded. The values are read back from the boxes, so Home shows
    exactly what the tab showed. No wtr code changes."""
    cache = inner._cache_run

    def cache_and_record(result):
        cache(result)
        try:
            from datetime import datetime

            from wtr.core.calendar import week_label

            from reporting_suite.shell import home_summary
            preview = inner.preview
            values = {"total_hours": _shown_hours(preview.total_box.value_text()),
                      "billable_hours": _shown_hours(preview.billable_box.value_text()),
                      "week": week_label(result.report.window),
                      "scope": getattr(inner.state, "view_department", None) or "",
                      "when": datetime.now().isoformat(timespec="seconds")}
        except Exception:                   # noqa: BLE001 - never break a finished run
            return
        inner._summary_write = home_summary.update_async("wtr", **values)
    inner._cache_run = cache_and_record


def _record(inner, key: str, path) -> None:
    from datetime import datetime
    from tempfile import gettempdir

    from reporting_suite.shell import home_summary
    try:                                    # the emailed copies live in a temp folder
        p = Path(path).resolve()
        if Path(gettempdir()).resolve() in p.parents:
            return
    except OSError:
        return
    home_summary.update("wtr", **{key: str(p),
                                  "when": datetime.now().isoformat(timespec="seconds")})
    inner.report_links.refresh()


def _attach_links(window, inner) -> None:
    """"Open last Excel" / "Open last PDF" at the tab's top right. Saves are observed by
    wrapping the window's _write (Excel) and wtr.report.pdf_writer.write_pdf (PDF);
    both only record on success, and never the temp copies Email makes. No wtr code
    changes."""
    from wtr.report import pdf_writer

    from reporting_suite.shell.report_links import LABELS, ReportLinks, last_reports
    links = ReportLinks(LABELS["wtr"], provider=lambda: last_reports("wtr"))
    inner.report_links = links

    write = inner._write

    def write_and_record(target):
        written = write(target)
        _record(inner, "last_xlsx", written)
        return written
    inner._write = write_and_record

    original = pdf_writer.write_pdf
    if getattr(original, "_suite_wrapped", False):
        original = original._suite_original
    def pdf_and_record(report, target, *args, **kwargs):
        written = original(report, target, *args, **kwargs)
        current = _CURRENT[0]
        if current is not None:
            try:
                _record(current, "last_pdf", written)
            except RuntimeError:            # the window was already deleted
                pass
        return written
    pdf_and_record._suite_wrapped = True
    pdf_and_record._suite_original = original
    pdf_writer.write_pdf = pdf_and_record
    _CURRENT[0] = inner
    if hasattr(window, "attach_report_links"):
        window.attach_report_links(TAB, links)


_CURRENT: list = [None]


def last_run() -> tuple[str, str | None]:
    """(when, output folder); never raises, never writes.

    The snapshot is rewritten after every run, so its mtime is the run time; it is
    not decompressed (only its gzip magic is checked). Settings are read with _load_stored (config.load() would also
    read the suite's settings store)."""
    from reporting_suite.adapters._when import NEVER, stamp
    try:
        from datetime import datetime
        from pathlib import Path

        from wtr.store import config, last_run as snapshot
        snap = snapshot.cache_path()
        if not snap.is_file():
            return NEVER
        with snap.open("rb") as fh:         # cheap sanity check: gzip magic only
            if fh.read(2) != bytes([0x1F, 0x8B]):
                return NEVER
        when = stamp(datetime.fromtimestamp(snap.stat().st_mtime).isoformat(timespec="seconds"))
        root = config._load_stored().get("output_root") or config.default_output_root()
        return (when, str(root) if Path(str(root)).is_dir() else None)
    except Exception:                       # noqa: BLE001
        return NEVER
