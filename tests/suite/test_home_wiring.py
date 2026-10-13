import json
import os
import threading
import time
from pathlib import Path

import pytest

from reporting_suite import __main__ as entry
from reporting_suite.shell.main_window import SuiteWindow


def wait_for(qapp, cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end and not cond():
        qapp.processEvents()
        time.sleep(0.01)
    return cond()


@pytest.fixture
def window(qapp, memory_vault, tmp_appdata):
    w = SuiteWindow()
    yield w
    w.close()


def test_on_change_from_worker_thread_updates_label(window, qapp):
    window.session_bridge = entry._SessionBridge(window)
    window.settings = type("S", (), {"sections": {}})()
    t = threading.Thread(target=window.session_bridge.notify, args=("support", True))
    t.start()
    t.join()
    qapp.processEvents()
    assert window.home.status_label("support").text() == "Signed in"


def test_all_last_run_never_when_missing(memory_vault, tmp_appdata):
    from reporting_suite.adapters import downloader, incident, rmx, wtr
    for mod in (incident, rmx, wtr, downloader):
        assert mod.last_run() == ("never", None), mod.__name__


def test_all_last_run_never_when_corrupt(memory_vault, tmp_appdata):
    from reporting_suite.adapters import downloader, incident, rmx, wtr
    from incident_scraper import appconfig
    from report_downloader import config as rd
    from rmx.store import settings as rs
    from wtr.store import last_run as snap
    paths = [appconfig.config_path(), rs.settings_path(), snap.cache_path(),
             rd.default_config_path()]
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\x00not json{{")
    before = {p: p.read_bytes() for p in paths}
    for mod in (incident, rmx, wtr, downloader):
        assert mod.last_run() == ("never", None), mod.__name__
    for p, data in before.items():
        assert p.read_bytes() == data
    assert not list(p.parent.glob("*.corrupt*")) and not list(tmp_appdata.rglob("*.corrupt*"))


def test_incident_last_run_reads_manifest(memory_vault, tmp_appdata):
    from reporting_suite.adapters import incident
    from incident_scraper import appconfig
    out = tmp_appdata / "out"
    out.mkdir()
    (out / "report.html").write_text("x")
    (out / "last_report.json").write_text(json.dumps({"generated_at": "2026-07-27T10:54:11"}))
    appconfig.save({"output_dir": str(out)})
    when, path = incident.last_run()
    assert "27 Jul 2026" in when and Path(path) == out.resolve()


def test_downloader_last_run_newest_file(memory_vault, tmp_appdata):
    from reporting_suite.adapters import downloader
    from report_downloader import config as rd
    out = tmp_appdata / "billing"
    out.mkdir()
    (out / "a.csv").write_text("x")
    rd.save(rd.Config(output_folder_billing=str(out)))
    when, path = downloader.last_run()
    assert when != "never" and Path(path) == out


def test_rmx_last_run_period(memory_vault, tmp_appdata):
    from reporting_suite.adapters import rmx
    from rmx.store import settings as rs
    rs.save(rs.Settings(last_start="2026-07-01", last_end="2026-07-31"))
    assert rmx.last_run()[0] == "2026-07-01 to 2026-07-31"
    rs.save(rs.Settings())
    assert rmx.last_run()[0] == "—"


def test_refresh_home_fills_cards(window, qapp, monkeypatch):
    from reporting_suite.adapters import incident
    monkeypatch.setattr(incident, "last_run", lambda: ("Mon 1 Jan 2026", str(Path.cwd())))
    entry.refresh_home(window)
    lab = window.home.last_run_label("Incident Reports")
    assert wait_for(qapp, lambda: lab.text() == "Last run: Mon 1 Jan 2026")
    assert wait_for(qapp, lambda: window.home.last_run_label("Resource Matrix").text() == "Last run: never")


def test_refresh_home_does_not_block(window, qapp, monkeypatch):
    from reporting_suite.adapters import incident
    monkeypatch.setattr(incident, "last_run", lambda: (time.sleep(1) or "slow", None))
    t0 = time.time()
    entry.refresh_home(window)
    assert time.time() - t0 < 0.2
    lab = window.home.last_run_label("Incident Reports")
    assert wait_for(qapp, lambda: lab.text() == "Last run: slow", 5)


def test_home_shown_refreshes(window, qapp, monkeypatch):
    from reporting_suite.adapters import incident
    entry.wire_shell(window)
    monkeypatch.setattr(incident, "last_run", lambda: ("later", None))
    window.tabs.setCurrentIndex(1)
    window.tabs.setCurrentIndex(0)
    lab = window.home.last_run_label("Incident Reports")
    assert wait_for(qapp, lambda: lab.text() == "Last run: later")


def test_open_output_missing_path_does_nothing(monkeypatch, tmp_path):
    from PySide6.QtGui import QDesktopServices
    calls = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: calls.append(u) or True)
    assert entry.open_output(str(tmp_path / "nope")) is False
    assert entry.open_output("") is False
    assert calls == []
    assert entry.open_output(str(tmp_path)) is True
    assert len(calls) == 1


def test_last_run_is_read_only_on_valid_data(memory_vault, tmp_appdata):
    from reporting_suite.adapters import downloader, incident, rmx, wtr
    from incident_scraper import appconfig
    from report_downloader import config as rd
    from rmx.store import settings as rs
    from wtr.store import config as wc, last_run as snap
    out = tmp_appdata / "o"
    out.mkdir()
    (out / "report.html").write_text("x")
    appconfig.save({"output_dir": str(out)})
    rd.save(rd.Config(output_folder_billing=str(out)))
    rs.save(rs.Settings(last_start="a", last_end="b"))
    snap.cache_path().parent.mkdir(parents=True, exist_ok=True)
    snap.cache_path().write_bytes(bytes([0x1f, 0x8b]) + b"gz")
    wc.config_path().write_text("{}")
    files = [p for p in tmp_appdata.rglob("*") if p.is_file()]
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in files}
    for mod in (incident, rmx, wtr, downloader):
        assert mod.last_run()[0] != "never", mod.__name__
    after_files = {p for p in tmp_appdata.rglob("*") if p.is_file()}
    assert after_files == set(files)
    assert {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in files} == before


def test_open_output_refuses_exe_and_other_files(monkeypatch, tmp_path):
    from PySide6.QtGui import QDesktopServices
    calls = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: calls.append(u) or True)
    exe = tmp_path / "evil.exe"
    exe.write_text("x")
    assert entry.open_output(str(exe)) is False
    assert calls == []
    pdf = tmp_path / "a.PDF"
    pdf.write_text("x")
    assert entry.open_output(str(pdf)) is True
