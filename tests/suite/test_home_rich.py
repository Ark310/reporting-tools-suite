"""Richer Home: Open shortcuts, key numbers, report buttons, getting-started checklist."""
from __future__ import annotations

import threading
import time
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from reporting_suite import __main__ as entry
from reporting_suite.shell import checklist as ck
from reporting_suite.shell import home_summary
from reporting_suite.shell.home_tab import NO_FIGURES, HomeTab

# Made-up figures only.
FIXTURE = {
    "incident": {"total": 1234, "open": 56, "scope": "All time", "when": "2026-10-20T09:00:00"},
    "wtr": {"total_hours": 1520.5, "billable_hours": 1210.25, "week": "10-12 to 10-17",
            "scope": "", "when": "2026-10-19T10:00:00"},
    "rmx": {"utilisation_pct": 87.25, "utilisation_label": "87.3%", "period": "September 2026",
            "when": "2026-10-18T11:00:00"},
    "downloader": {"done": 14, "failed": 1, "when": "2026-10-17T12:00:00"},
}


@pytest.fixture(autouse=True)
def _apps_on_path():
    entry.ensure_apps_on_path()


def wait_for(qapp, cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end and not cond():
        qapp.processEvents()
        time.sleep(0.01)
    return cond()


def _suite(monkeypatch, tmp_appdata):
    from reporting_suite.auth import hooks
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.shell.main_window import SuiteWindow
    monkeypatch.setattr(hooks, "_shutdown", [])
    monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_appdata))
    return SuiteWindow(), SettingsTab()


def test_home_summary_corrupt_is_blank(qapp, tmp_appdata):
    p = home_summary.path()
    p.parent.mkdir(parents=True)
    p.write_text("{not json", encoding="utf-8")
    h = HomeTab()
    h.apply_summary(home_summary.read(), {}, {})
    for app in ("Incident Reports", "Resource Matrix", "Weekly Time Ledger", "Report Downloader"):
        assert h.key_numbers_text(app) == NO_FIGURES
    assert h.checklist.done_count() == 0
    assert not h.checklist.isHidden()
    assert p.read_text(encoding="utf-8") == "{not json"


def test_open_buttons_switch_to_their_tab(qapp, memory_vault, tmp_appdata):
    from reporting_suite.shell.main_window import SuiteWindow
    w = SuiteWindow()
    entry.wire_shell(w)
    for i, name in enumerate(("Incident Reports", "Resource Matrix", "Weekly Time Ledger",
                              "Report Downloader"), start=1):
        w.tabs.setCurrentIndex(0)
        w.home.open_button(name).click()
        assert w.tabs.currentIndex() == i
        assert w.tabs.tabText(i) == name


def test_key_numbers_render_from_summary(qapp):
    h = HomeTab()
    h.apply_summary(FIXTURE, {}, {})
    assert h.key_numbers_text("Incident Reports") == "1,234 Incidents · 56 Open · Scope: All time"
    assert h.key_numbers_text("Weekly Time Ledger") == (
        "1,520.50 Total hours · 1,210.25 Billable hours · Week 10-12 to 10-17")
    assert h.key_numbers_text("Resource Matrix") == (
        "87.3% Utilisation, all departments shown · September 2026")
    assert h.key_numbers_text("Report Downloader") == "14 Reports done · 1 Failed"


def test_report_buttons_follow_targets(qapp, tmp_path):
    h = HomeTab()
    pdf = tmp_path / "m.pdf"
    pdf.write_text("x")
    h.apply_summary({}, {}, {"rmx": {"Open last PDF": str(pdf)},
                             "incident": {"Open dashboard": None, "Open Excel": None}})
    assert h.report_links("Resource Matrix").button("Open last PDF").isEnabled()
    assert not h.report_links("Incident Reports").button("Open dashboard").isEnabled()
    assert not h.report_links("Weekly Time Ledger").button("Open last Excel").isEnabled()


def test_checklist_ticks_from_flags_and_credentials(qapp, memory_vault, tmp_appdata):
    from reporting_suite.settings import secrets, store
    d = store.load()
    d["support_username"] = "u"
    store.save(d)
    secrets.save_password("support", "u", "p")
    home_summary.update("rmx", when="2026-10-01T00:00:00")
    home_summary.update("wtr", last_pdf="x.pdf")            # a save, but no run time
    home_summary.update("_checklist", guide_opened=True)
    summary, creds, _targets, ran = entry._read_home_facts()
    assert ran == {}
    assert creds == {"support": True, "reports": False}
    flags = ck.flags_from(summary, creds)
    assert flags == {"support": True, "reports": False, "incident": False, "rmx": True,
                     "wtr": False, "downloader": False, "guide": True}
    h = HomeTab()
    h.apply_summary(summary, creds, {})
    assert h.checklist.done_count() == 3
    assert h.checklist.count_label.text() == "3 of 7 done"
    assert [t for k, t, _a in ck.ITEMS] == [
        "Support portal sign-in saved", "Reports portal sign-in saved", "Ran Incident Reports",
        "Ran Resource Matrix", "Ran Weekly Time Ledger", "Ran Report Downloader",
        "Opened the user guide"]


def test_hide_checklist_persists(qapp, tmp_appdata):
    h = HomeTab()
    h.apply_summary({}, {}, {})
    assert not h.checklist.isHidden()
    h.checklist.hide_button.click()
    assert h.checklist.isHidden()
    h._checklist_write.join(5)
    assert home_summary.read()["_checklist"]["hidden"] is True
    again = HomeTab()
    again.apply_summary(home_summary.read(), {}, {})
    assert again.checklist.isHidden()


def test_checklist_actions_route(qapp, memory_vault, tmp_appdata, monkeypatch):
    from reporting_suite.shell import help as help_mod
    from reporting_suite.shell.main_window import SuiteWindow
    opened = []
    monkeypatch.setattr(help_mod, "open_bundled", lambda *a, **k: opened.append(1) or True)
    w = SuiteWindow()
    entry.wire_shell(w)
    w.home.checklist.action_requested.emit("wtr")
    assert w.tabs.tabText(w.tabs.currentIndex()) == "Weekly Time Ledger"
    w.home.checklist.action_requested.emit("support")
    assert w.tabs.tabText(w.tabs.currentIndex()) == "Settings"
    w.home.checklist.action_requested.emit("guide")
    assert opened == [1] and w.home.checklist.is_done("guide")


def test_help_opening_guide_sets_flag(qapp, memory_vault, tmp_appdata, monkeypatch):
    from reporting_suite.shell import help as help_mod
    from reporting_suite.shell.main_window import SuiteWindow
    monkeypatch.setattr(help_mod, "open_bundled", lambda *a, **k: True)
    w = SuiteWindow()
    entry.wire_shell(w)
    w.header.guide_action.trigger()
    assert w.home.checklist.is_done("guide")
    assert wait_for(qapp, lambda: (home_summary.read().get("_checklist") or {}).get("guide_opened"))


def test_guide_missing_sets_no_flag(qapp, tmp_appdata, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from reporting_suite.shell import help as help_mod
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    monkeypatch.setattr(help_mod, "bundle_root", lambda: tmp_appdata / "empty")
    assert help_mod.open_guide() is False
    time.sleep(0.1)
    assert home_summary.read() == {}


def test_summary_reads_happen_off_the_gui_thread(qapp, memory_vault, tmp_appdata, monkeypatch):
    from reporting_suite.adapters import downloader, incident, rmx, wtr
    from reporting_suite.shell.main_window import SuiteWindow
    for mod in (incident, rmx, wtr, downloader):
        monkeypatch.setattr(mod, "last_run", lambda: ("never", None))
    seen = []
    real = home_summary.read

    def slow_read():
        seen.append(threading.current_thread() is threading.main_thread())
        time.sleep(0.5)
        return dict(FIXTURE)
    monkeypatch.setattr(home_summary, "read", slow_read)
    w = SuiteWindow()
    t0 = time.time()
    entry.refresh_home(w)
    assert time.time() - t0 < 0.2
    assert wait_for(qapp, lambda: w.home.key_numbers_text("Report Downloader") != NO_FIGURES, 5)
    assert seen and not any(seen)
    assert w.home.key_numbers_text("Report Downloader") == "14 Reports done · 1 Failed"
    monkeypatch.setattr(home_summary, "read", real)


# ---------------------------------------------------------------- adapters record


def test_incident_build_records_total_and_open(qapp, tmp_appdata, monkeypatch):
    from incident_scraper import report_build
    from incident_scraper.gui import worker
    from reporting_suite.adapters import incident as ad

    monkeypatch.setattr(report_build, "build_context",
                        lambda *a, **k: {"kpis": {"total": 9, "open_count": 4}})

    def fake_build(output_dir, **kw):
        ctx = report_build.build_context([], [])
        return {"total": ctx["kpis"]["total"], "generated_at": "2026-10-20T08:00:00",
                "scope_label": "2026"}
    monkeypatch.setattr(worker, "build_report", fake_build)
    ad._observe_build()
    ad._observe_build()                     # never stacks
    assert not getattr(worker.build_report._suite_original, "_suite_wrapped", False)
    res = worker.build_report("out", generated_at="x")
    assert res["total"] == 9 and "open" not in res
    assert home_summary.read()["incident"] == {"total": 9, "open": 4, "scope": "2026",
                                               "when": "2026-10-20T08:00:00"}


def test_incident_failed_build_records_nothing(qapp, tmp_appdata, monkeypatch):
    from incident_scraper.gui import worker
    from reporting_suite.adapters import incident as ad

    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(worker, "build_report", boom)
    ad._observe_build()
    with pytest.raises(OSError):
        worker.build_report("out", generated_at="x")
    assert home_summary.read() == {}


def test_wtr_finished_run_records_shown_hours(qapp, tmp_appdata, memory_vault, monkeypatch):
    from reporting_suite.adapters import wtr as ad
    w, settings = _suite(monkeypatch, tmp_appdata)
    inner = ad.mount(w, settings)
    from wtr.core.model import DeptRow, MemberRow, Settings, WeeklyReport
    window = [date(2026, 10, 12) + __import__("datetime").timedelta(days=i) for i in range(6)]

    def member(name, billable, nonbillable):    # made-up people and hours
        return MemberRow(name, "QA", {}, {}, billable + nonbillable, 5.0, 0.0, 5.0, 7.0,
                         expected_hours=35.0, billable_hours=billable,
                         nonbillable_hours=nonbillable)
    report = WeeklyReport(window, [DeptRow("QA", {}, 0.0, [
        member("p1", 1000.0, 200.25), member("p2", 210.25, 110.0)])], Settings())
    inner.preview.show_report(report)       # wtr's own formatting of the summary boxes
    inner._cache_run(SimpleNamespace(snapshot=None, report=report))
    inner._summary_write.join(5)
    got = home_summary.read()["wtr"]
    assert got["total_hours"] == 1520.5 and got["billable_hours"] == 1210.25
    assert got["week"] == "10-12 to 10-17" and got["when"]


def test_rmx_shown_matrix_records_company_utilisation(qapp, tmp_appdata, memory_vault,
                                                      monkeypatch):
    from rmx.gui.matrix_view import MatrixView
    from reporting_suite.adapters import rmx as ad
    shown = []
    monkeypatch.setattr(MatrixView, "show_matrix", lambda self, m, r: shown.append(m))
    w, settings = _suite(monkeypatch, tmp_appdata)
    inner = ad.mount(w, settings)
    inner._remember_period(SimpleNamespace(label="September 2026", start=date(2026, 9, 1),
                                           end=date(2026, 9, 30)))
    matrix = SimpleNamespace(company=SimpleNamespace(headcount=12, utilisation=87.25))
    inner.matrix_view.show_matrix(matrix, {})
    assert shown == [matrix]
    inner._summary_write.join(5)
    got = home_summary.read()["rmx"]
    assert got["utilisation_pct"] == 87.25 and got["period"] == "September 2026"
    assert got["utilisation_label"] == "87.3%"
    inner._summary_write = None
    inner.matrix_view.show_matrix(SimpleNamespace(company=SimpleNamespace(
        headcount=0, utilisation=None)), {})
    assert inner._summary_write is None     # an empty month is not recorded


def test_downloader_summary_event_records_counts(qapp, tmp_appdata, memory_vault, monkeypatch):
    from report_downloader.events import LogEvent, LogLevel, SummaryEvent
    from reporting_suite.adapters import downloader as ad
    w, settings = _suite(monkeypatch, tmp_appdata)
    tabs = ad.mount(w, settings)
    q = tabs.panel.events
    q.put(LogEvent(LogLevel.INFO, "hello"))
    assert home_summary.read() == {}
    t = threading.Thread(target=q.put, args=(SummaryEvent(successes=["A", "B"],
                                                          failures=[("C", "timeout")]),))
    t.start()
    t.join()
    got = home_summary.read()["downloader"]
    assert got["done"] == 2 and got["failed"] == 1 and got["when"]
    assert q.qsize() == 2                   # the panel still receives both events


def test_last_run_ticks_ran_without_a_summary_entry(qapp, memory_vault, tmp_appdata,
                                                    monkeypatch):
    from reporting_suite.adapters import downloader, incident, rmx, wtr
    from reporting_suite.shell.main_window import SuiteWindow
    for mod in (rmx, wtr, downloader):
        monkeypatch.setattr(mod, "last_run", lambda: ("never", None))
    monkeypatch.setattr(incident, "last_run", lambda: ("Mon 1 Jan 2026", str(tmp_appdata)))
    w = SuiteWindow()
    entry.refresh_home(w)
    assert wait_for(qapp, lambda: w.home.checklist.is_done("incident"))
    assert home_summary.read() == {}
    assert not w.home.checklist.is_done("rmx")
    assert not w.home.checklist.is_done("wtr") and not w.home.checklist.is_done("downloader")


def test_never_and_no_summary_leaves_ran_unticked(qapp):
    assert ck.flags_from({}, {}, {"incident": False})["incident"] is False
    assert ck.flags_from({}, {}, {"incident": True})["incident"] is True
    h = HomeTab()
    h.apply_summary({}, {}, {}, {k: False for k in ("incident", "rmx", "wtr", "downloader")})
    assert h.checklist.done_count() == 0


def test_async_writes_keep_call_order(tmp_appdata):
    older, newer = home_summary._reserve(), home_summary._reserve()
    home_summary._write_ordered("rmx", newer, {"period": "October 2026"})
    home_summary._write_ordered("rmx", older, {"period": "September 2026", "extra": 1})
    got = home_summary.read()["rmx"]
    assert got["period"] == "October 2026"   # the stale value is dropped
    assert got["extra"] == 1                 # a key only the older call wrote still lands
    ts = [home_summary.update_async("rmx", n=i) for i in range(20)]
    for t in ts:
        t.join(5)
    assert home_summary.read()["rmx"]["n"] == 19
