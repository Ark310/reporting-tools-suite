"""The Qt Report Downloader panel: same fields, defaults, messages and JobSpec as gui.py.

Also the 1:1 Qt port of the Tk test_gui_layout.py save-locations tests; the Tk
window-sizing tests are retired with fit_to_screen (the suite window owns
sizing) and replaced by test_each_page_scrolls.
"""
from __future__ import annotations

import json
import queue
from datetime import date
from pathlib import Path

import pytest

from report_downloader import folders, roster
from report_downloader.events import LogEvent, LogLevel, ProgressEvent, SummaryEvent
from report_downloader.folders import SUBFOLDER_NAMES
from report_downloader.roster import ClientEntry


def _signin(user="u", pw="p", url=None):
    from reporting_suite.settings import secrets, store
    d = store.load()
    d["reports_username"] = user
    if url is not None:
        d["reports_url"] = url
    store.save(d)
    if pw:
        secrets.save_password("reports", user, pw)


def _panel(**kw):
    from report_downloader.qt.panel import DownloaderPanel
    return DownloaderPanel(**kw)


# --- the brief's tests --------------------------------------------------------

def test_start_builds_same_jobspec(qapp, tmp_appdata, memory_vault, monkeypatch):
    from report_downloader.qt.panel import DownloaderPanel
    captured = {}
    monkeypatch.setattr("report_downloader.qt.panel.start_worker",
                        lambda spec, auto, *a: captured.setdefault("spec", spec))
    from reporting_suite.settings import store, secrets
    d = store.load(); d["reports_username"] = "u"; store.save(d); secrets.save_password("reports", "u", "p")
    p = DownloaderPanel(); p.set_test_state(clients=["Acme"], parent_dir=tmp_appdata)
    p.start_button.click()
    s = captured["spec"]
    assert s.username == "u" and s.password == "p" and s.clients == ["Acme"]
    assert s.url == "http://reports.contoso.example"
    # The rest of the JobSpec, field for field as gui.py:_on_start built it.
    start, end = p.start_picker.date().toPython(), p.end_picker.date().toPython()
    assert (s.start_date, s.end_date) == (start, end)
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT
    assert s.reports == [TOTAL_EFFORT, MOMENTUM]
    assert s.output_dir_effort_pdf == Path(tmp_appdata / SUBFOLDER_NAMES[0])
    assert s.output_dir_effort_excel == Path(tmp_appdata / SUBFOLDER_NAMES[1])
    assert s.output_dir_momentum == Path(tmp_appdata / SUBFOLDER_NAMES[2])
    assert s.output_dir_billing == Path(tmp_appdata / SUBFOLDER_NAMES[3])
    assert s.headless is False                       # "Show browser window" defaults on
    assert not p.start_button.isEnabled() and p.stop_button.isEnabled()
    assert p.progress_bar.maximum() == 1 and p.progress_bar.value() == 0
    assert p.progress_client_label.text() == "Starting browser engine…"


def test_validation_blocks_empty_clients(qapp, tmp_appdata, memory_vault):
    from report_downloader.qt.panel import DownloaderPanel
    p = DownloaderPanel(); p.set_test_state(clients=[], parent_dir=tmp_appdata)
    p.start_button.click()
    assert "client" in p.last_error.lower()
    assert p.last_error == "Tick at least one client"


def test_previous_month_range_unchanged():
    from report_downloader.qt.panel import _previous_month_range
    assert _previous_month_range(date(2026, 3, 15)) == (date(2026, 2, 1), date(2026, 2, 28))
    assert _previous_month_range(date(2026, 1, 1)) == (date(2025, 12, 1), date(2025, 12, 31))


def test_config_corrupt_is_reported(tmp_path, monkeypatch):
    from report_downloader import config
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    p = tmp_path / "ReportDownloader" / "config.json"; p.parent.mkdir(); p.write_text("{bad")
    cfg = config.load()
    assert cfg.load_error
    assert not p.exists()
    assert (p.parent / "config.json.corrupt").read_text() == "{bad"


def test_config_undecryptable_password_is_reported_and_folders_kept(tmp_path):
    from report_downloader import config
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"password_encrypted": "bm90LWEtZHBhcGktYmxvYg==", "remember": True,
                             "output_folder_momentum": "M:/x"}), encoding="utf-8")
    cfg = config.load(p)
    assert cfg.load_error
    assert cfg.password == ""
    assert cfg.output_folder_momentum == "M:/x"
    assert p.exists()


# --- fields, labels and defaults (inventory rows 7-10, 35-45, 64) -------------

def test_labels_are_verbatim(qapp, tmp_appdata, memory_vault):
    from PySide6.QtWidgets import QCheckBox, QLabel, QPushButton
    p = _panel()
    texts = set()
    for page in (p.run_page, p.clients_page, p.folders_page):
        for cls in (QLabel, QPushButton, QCheckBox):
            texts |= {w.text() for w in page.findChildren(cls)}
    for expected in ("Site URL", "Username", "Password",
                     "Total Effort  (Client Time Dashboard V5)",
                     "Momentum  (Client Momentum Dashboard V4)",
                     "Start date", "End date", "Show browser window",
                     "Start", "Stop", "Copy log", "Save log…",
                     "Select all", "Select none", "Manage clients…",
                     "Create folders in:", "Choose folder…",
                     "Total Effort PDF:", "Total Effort Excel:", "Momentum:", "Billing output:",
                     "Browse…", "Idle"):
        assert expected in texts, expected
    assert p.reports_group.title() == "Reports"
    assert p.save_locations_group.title() == "Save locations"
    assert p.log_group.title() == "Progress log"
    assert p.client_list.title() == "Clients"


def test_defaults(qapp, tmp_appdata, memory_vault):
    from report_downloader.qt.panel import _previous_month_range
    p = _panel()
    start, end = _previous_month_range(date.today())
    assert p.start_picker.date().toPython() == start
    assert p.end_picker.date().toPython() == end
    assert p.start_picker.calendarPopup() and p.end_picker.calendarPopup()
    assert p.start_picker.displayFormat() == "yyyy-MM-dd"
    assert p.total_effort_check.isChecked() and p.momentum_check.isChecked()
    assert p.show_browser_check.isChecked()
    assert p.start_button.isEnabled() and not p.stop_button.isEnabled()
    assert p.progress_report_label.text() == ""
    assert p.progress_client_label.text() == "Idle"
    assert p.progress_bar.maximum() == 1 and p.progress_bar.value() == 0


def test_signin_fields_are_read_only(qapp, tmp_appdata, memory_vault):
    _signin("alice", "dummy-pass!")
    p = _panel()
    for w in (p.url_display, p.username_display, p.password_display):
        assert w.isReadOnly()
    assert p.url_display.text() == "http://reports.contoso.example"
    assert p.username_display.text() == "alice"
    assert "dummy-pass" not in p.password_display.text()
    assert p.password_display.text() == "From Settings"
    assert not hasattr(p, "remember_check")


def test_signin_display_says_not_set(qapp, tmp_appdata, memory_vault):
    p = _panel()
    assert p.username_display.text() == "Not set"
    assert p.password_display.text() == "Not set"


def test_each_page_scrolls(qapp, tmp_appdata, memory_vault):
    """gui.py put the form in a scrolling canvas so Start stays reachable on a
    short screen; each sub-tab is a QScrollArea for the same reason."""
    from PySide6.QtWidgets import QScrollArea
    p = _panel()
    for page in (p.run_page, p.clients_page, p.folders_page):
        assert isinstance(page, QScrollArea) and page.widgetResizable()


def test_version_unchanged():
    from report_downloader import __version__
    assert __version__ == "2.4.0"


# --- Start: validation order and messages (rows 50-60) -------------------------

def test_invalid_form_returns_before_deferred_imports(qapp, tmp_appdata, memory_vault, monkeypatch):
    called = []
    monkeypatch.setattr("report_downloader.qt.panel.start_worker", lambda *a: called.append(a))
    _signin()
    p = _panel()
    p.set_test_state(clients=["Acme"], parent_dir=tmp_appdata)
    p.end_picker.setDate(p.start_picker.date().addDays(-1))
    p.start_button.click()
    assert p.last_error == "Start date must be on or before end date"
    assert p.progress_client_label.text() == "Idle"
    assert called == [] and p.worker_thread is None


def test_no_report_ticked(qapp, tmp_appdata, memory_vault, monkeypatch):
    _signin()
    p = _panel()
    p.set_test_state(clients=["Acme"], parent_dir=tmp_appdata)
    p.total_effort_check.setChecked(False)
    p.momentum_check.setChecked(False)
    p.start_button.click()
    assert p.last_error == "Pick at least one report to run"


def test_missing_folder_message_is_unchanged(qapp, tmp_appdata, memory_vault):
    _signin()
    p = _panel()
    p.set_test_state(clients=["Acme"], parent_dir=tmp_appdata)
    p.output_effort_pdf_edit.setText("")
    p.start_button.click()
    assert p.last_error == "Total Effort PDF folder is required"


def test_missing_credentials_asks_for_settings(qapp, tmp_appdata, memory_vault, monkeypatch):
    opened = []
    called = []
    monkeypatch.setattr("report_downloader.qt.panel.start_worker", lambda *a: called.append(a))
    p = _panel(on_open_settings=lambda: opened.append(1))
    p.set_test_state(clients=["Acme"], parent_dir=tmp_appdata)
    p.start_button.click()
    assert "Settings" in p.last_error
    assert opened == [1] and called == []


def test_url_rejected_by_policy(qapp, tmp_appdata, memory_vault, monkeypatch):
    opened, called = [], []
    monkeypatch.setattr("report_downloader.qt.panel.start_worker", lambda *a: called.append(a))
    _signin(url="http://evil.example.com")
    p = _panel(on_open_settings=lambda: opened.append(1))
    p.set_test_state(clients=["Acme"], parent_dir=tmp_appdata)
    p.start_button.click()
    assert "Not an allowed reports portal address." in p.last_error
    assert opened == [1] and called == []


def test_start_reports_the_roster_load_error_instead_of_tick_at_least_one(
        qapp, tmp_appdata, memory_vault):
    _signin()
    rp = roster.roster_path()
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text('{"clients": "not-a-list"}', encoding="utf-8")
    p = _panel()
    p.start_button.click()
    assert "Tick at least one client" not in p.last_error
    assert str(rp) in p.last_error
    assert p.worker_thread is None


def test_start_saves_folders_and_keeps_legacy_fields(qapp, tmp_appdata, memory_vault, monkeypatch):
    from report_downloader import config as cfg_mod
    monkeypatch.setattr("report_downloader.qt.panel.start_worker", lambda *a: None)
    path = cfg_mod.default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"url": "http://old/", "username": "", "password_encrypted": "",
                                "remember": False}), encoding="utf-8")
    _signin()
    p = _panel()
    p.set_test_state(clients=["Acme"], parent_dir=tmp_appdata)
    p.start_button.click()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["url"] == "http://old/"
    assert saved["remember"] is False
    assert saved["output_folder_momentum"] == str(tmp_appdata / "Momentum")


def test_folders_load_from_config(qapp, tmp_appdata, memory_vault):
    from report_downloader import config as cfg_mod
    cfg_mod.save(cfg_mod.Config(output_folder_effort_pdf="A", output_folder_effort_excel="B",
                                output_folder_momentum="C", output_folder_billing="D"))
    p = _panel()
    assert [p.output_effort_pdf_edit.text(), p.output_effort_excel_edit.text(),
            p.output_momentum_edit.text(), p.output_billing_edit.text()] == ["A", "B", "C", "D"]
    assert p.banner.isHidden()


def test_config_error_shows_in_banner(qapp, tmp_appdata, memory_vault):
    from report_downloader import config as cfg_mod
    path = cfg_mod.default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{bad", encoding="utf-8")
    p = _panel()
    assert not p.banner.isHidden()
    assert "config.json.corrupt" in p.banner.text()


def test_worker_thread_runs_run_job(qapp, tmp_appdata, memory_vault, monkeypatch):
    """start_worker runs run_job(spec, auto, events, stop_flag) in a daemon thread,
    exactly as gui.py:_on_start did."""
    from report_downloader.qt import panel as panel_mod
    seen = []
    monkeypatch.setattr("report_downloader.worker.run_job",
                        lambda spec, auto, events, stop_flag: seen.append((spec, auto, events, stop_flag)))
    q, flag = queue.Queue(), object()
    t = panel_mod.start_worker("SPEC", "AUTO", q, flag)
    t.join(timeout=2)
    assert t.daemon and not t.is_alive()
    assert seen == [("SPEC", "AUTO", q, flag)]


def test_start_spawns_the_worker_with_suite_automation(qapp, tmp_appdata, memory_vault, monkeypatch):
    seen = []
    monkeypatch.setattr("report_downloader.worker.run_job",
                        lambda spec, auto, events, stop_flag: seen.append(auto))
    _signin()
    p = _panel()
    p.set_test_state(clients=["Acme"], parent_dir=tmp_appdata)
    p.start_button.click()
    p.worker_thread.join(timeout=2)
    from report_downloader.qt.suite_automation import SuiteAutomation
    assert len(seen) == 1 and isinstance(seen[0], SuiteAutomation)


def test_stop_sets_the_flag(qapp, tmp_appdata, memory_vault):
    p = _panel()
    p.stop_button.setEnabled(True)
    p.stop_button.click()
    assert p.stop_flag.is_set() and not p.stop_button.isEnabled()


# --- event polling and the log (rows 62-72) -------------------------------------

def test_poll_applies_events(qapp, tmp_appdata, memory_vault):
    p = _panel()
    assert p.timer.interval() == 100 and p.timer.isActive()
    p.start_button.setEnabled(False); p.stop_button.setEnabled(True)
    p.events.put(LogEvent(LogLevel.INFO, "hello"))
    p.events.put(LogEvent(LogLevel.ERROR, "bad"))
    p.events.put(ProgressEvent(current=2, total=5, label="Acme", report_current=1,
                               report_total=2, report_label="Total Effort"))
    p._poll_events()
    lines = p.log_text.toPlainText().splitlines()
    assert lines[0].endswith("] hello") and lines[0].startswith("[")
    assert lines[1].endswith("] bad")
    assert p.progress_bar.maximum() == 5 and p.progress_bar.value() == 2
    assert p.progress_report_label.text() == "Report 1 of 2 — Total Effort"
    assert p.progress_client_label.text() == "Org 2 of 5 — Acme"
    p.events.put(ProgressEvent(current=1, total=1, label="Beta", report_label="Momentum"))
    p._poll_events()
    assert p.progress_report_label.text() == "Momentum"
    p.events.put(SummaryEvent())
    p._poll_events()
    assert p.start_button.isEnabled() and not p.stop_button.isEnabled()
    assert p.progress_report_label.text() == "" and p.progress_client_label.text() == "Idle"


def test_log_colours_errors_and_warnings(qapp, tmp_appdata, memory_vault):
    from report_downloader.branding import palette
    p = _panel()
    p._append_log("e", level=LogLevel.ERROR)
    p._append_log("w", level=LogLevel.WARNING)
    p._append_log("i")
    doc = p.log_text.document()
    colours = [doc.findBlockByNumber(i).begin().fragment().charFormat().foreground().color().name()
               for i in range(3)]
    assert colours[0] == palette.LOG_ERROR
    assert colours[1] == palette.LOG_WARNING
    assert colours[2] not in (palette.LOG_ERROR, palette.LOG_WARNING)


def test_log_is_read_only(qapp, tmp_appdata, memory_vault):
    assert _panel().log_text.isReadOnly()


def test_copy_log(qapp, tmp_appdata, memory_vault):
    from PySide6.QtWidgets import QApplication
    p = _panel()
    p._append_log("one")
    p.copy_button.click()
    assert QApplication.clipboard().text() == p.log_text.toPlainText()
    assert QApplication.clipboard().text().endswith("] one\n")


def test_save_log(qapp, tmp_appdata, memory_vault, monkeypatch):
    p = _panel()
    p._append_log("one")
    seen = {}
    target = tmp_appdata / "out"

    def ask(default_name):
        seen["name"] = default_name
        return str(target)
    monkeypatch.setattr(p, "_ask_save_path", ask)
    p.save_log_button.click()
    assert seen["name"].startswith("report_downloader_") and seen["name"].endswith(".log")
    assert (tmp_appdata / "out.log").read_text(encoding="utf-8") == p.log_text.toPlainText()


def test_save_log_cancelled_writes_nothing(qapp, tmp_appdata, memory_vault, monkeypatch):
    p = _panel()
    monkeypatch.setattr(p, "_ask_save_path", lambda name: "")
    p.save_log_button.click()           # must not raise


def test_clear_log(qapp, tmp_appdata, memory_vault):
    p = _panel()
    p._append_log("one")
    p.clear_log_button.click()
    assert p.log_text.toPlainText() == ""


# --- save locations: 1:1 port of Tk test_gui_layout.py (rows 41-46) -----------

def _fields(p):
    return [p.output_effort_pdf_edit.text(), p.output_effort_excel_edit.text(),
            p.output_momentum_edit.text(), p.output_billing_edit.text()]


def test_choosing_a_parent_creates_and_fills_all_four_locations(qapp, tmp_appdata, memory_vault,
                                                                tmp_path, monkeypatch):
    p = _panel()
    target = tmp_path / "month"
    monkeypatch.setattr(p, "_ask_directory", lambda initial: str(target))
    p._on_choose_output_parent()
    filled = _fields(p)
    assert [s.rsplit("\\", 1)[-1].rsplit("/", 1)[-1] for s in filled] == list(SUBFOLDER_NAMES)
    assert all((target / name).is_dir() for name in SUBFOLDER_NAMES)
    assert p.output_parent_edit.text() == str(target)


def test_choosing_a_parent_overwrites_paths_already_set(qapp, tmp_appdata, memory_vault,
                                                        tmp_path, monkeypatch):
    p = _panel()
    monkeypatch.setattr(p, "_ask_directory", lambda initial: str(tmp_path / "m"))
    p.output_momentum_edit.setText(r"C:\somewhere\else")
    p._on_choose_output_parent()
    assert p.output_momentum_edit.text() != r"C:\somewhere\else"
    assert p.output_momentum_edit.text().endswith("Momentum")


def test_cancelling_the_folder_dialog_changes_nothing(qapp, tmp_appdata, memory_vault,
                                                      tmp_path, monkeypatch):
    p = _panel()
    monkeypatch.setattr(p, "_ask_directory", lambda initial: "")
    p.output_momentum_edit.setText(r"C:\untouched")
    empty = tmp_path / "empty"; empty.mkdir()
    p._on_choose_output_parent()
    assert p.output_momentum_edit.text() == r"C:\untouched"
    assert list(empty.iterdir()) == []


def test_a_creation_failure_is_reported_and_leaves_the_fields_alone(qapp, tmp_appdata, memory_vault,
                                                                     tmp_path, monkeypatch):
    p = _panel()
    monkeypatch.setattr(p, "_ask_directory", lambda initial: str(tmp_path))

    def refuse(parent):
        raise folders.FolderCreationFailed("Could not create X: Permission denied.")
    monkeypatch.setattr(folders, "create_output_folders", refuse)
    p.output_momentum_edit.setText(r"C:\untouched")
    p._on_choose_output_parent()
    assert "Permission denied" in p.folder_status_label.text()
    assert p.folder_status_kind == "error"
    assert p.output_momentum_edit.text() == r"C:\untouched"


def test_a_successful_creation_confirms_what_it_did(qapp, tmp_appdata, memory_vault,
                                                    tmp_path, monkeypatch):
    p = _panel()
    monkeypatch.setattr(p, "_ask_directory", lambda initial: str(tmp_path))
    p._on_choose_output_parent()
    assert p.folder_status_label.text() == f"✓ Ready — 4 folders created or reused in {tmp_path}"
    assert p.folder_status_kind == "ok"


def test_browse_fills_the_field(qapp, tmp_appdata, memory_vault, monkeypatch):
    p = _panel()
    seen = []
    monkeypatch.setattr(p, "_ask_directory", lambda initial: seen.append(initial) or "D:/x")
    p.browse_buttons[2].click()
    assert p.output_momentum_edit.text() == "D:/x"
    assert seen == [str(Path.home())]
    monkeypatch.setattr(p, "_ask_directory", lambda initial: "")
    p.browse_buttons[2].click()
    assert p.output_momentum_edit.text() == "D:/x"


def test_manage_clients_reloads_the_checklist(qapp, tmp_appdata, memory_vault, monkeypatch):
    from report_downloader.qt import panel as panel_mod
    p = _panel()
    p.set_test_state(clients=["Acme"], parent_dir=tmp_appdata)

    class FakeDialog:
        def __init__(self, parent=None):
            pass

        def exec(self):
            roster.save_roster([ClientEntry("Acme"), ClientEntry("Zulu")])
            return 0
    monkeypatch.setattr(panel_mod, "RosterDialog", FakeDialog)
    p.client_list.manage_button.click()
    assert [e.name for e in p.client_list.entries] == ["Acme", "Zulu"]


def test_start_does_not_rewrite_config_it_could_not_read(qapp, tmp_appdata, memory_vault,
                                                          monkeypatch):
    from report_downloader import config as cfg_mod
    monkeypatch.setattr("report_downloader.qt.panel.start_worker", lambda *a: None)
    path = cfg_mod.default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"url": "http://old/", "username": "legacy",
                                "password_encrypted": "QUJD", "remember": True}),
                    encoding="utf-8")
    before = path.read_bytes()
    real_read = Path.read_bytes

    def locked(self):
        if self == path:
            raise PermissionError("held by OneDrive")
        return real_read(self)
    monkeypatch.setattr(Path, "read_bytes", locked)
    _signin()
    p = _panel()
    p.set_test_state(clients=["Acme"], parent_dir=tmp_appdata)
    p.start_button.click()
    monkeypatch.setattr(Path, "read_bytes", real_read)
    assert path.read_bytes() == before
