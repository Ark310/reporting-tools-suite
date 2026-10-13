"""Importing the GUI must not drag in Playwright or openpyxl.

Nothing renders until every module-scope import has finished, so a Playwright
import at the top of the panel is time the user spends looking at no window.

Retargeted from the Tk gui.py to qt/panel.py (Task 13). The subprocess now runs
with the suite root and apps/ on PYTHONPATH, which fixes the cwd problem that
had these three skipped since Task 1.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from report_downloader import config as cfg_mod
from report_downloader import roster
from report_downloader.roster import ClientEntry
from report_downloader.worker import JobSpec

_SUITE_ROOT = Path(__file__).resolve().parents[3]


def _modules_after_importing(target: str) -> set[str]:
    """Import `target` in a clean interpreter and report what came with it.

    A subprocess, not importlib.reload: pytest has already imported half the
    package by the time this test runs, so an in-process check would pass
    regardless of what the panel imports.
    """
    code = (
        f"import importlib, sys; importlib.import_module({target!r}); "
        "print('\\n'.join(sorted(sys.modules)))"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(_SUITE_ROOT), str(_SUITE_ROOT / "apps")])
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=_SUITE_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0, (
        f"importing {target!r} failed in a clean subprocess:\n{out.stderr}"
    )
    return set(out.stdout.split())


def test_importing_the_gui_does_not_import_playwright():
    assert "playwright" not in _modules_after_importing("report_downloader.qt.panel")


def test_importing_the_gui_does_not_import_openpyxl():
    assert "openpyxl" not in _modules_after_importing("report_downloader.qt.panel")


def test_importing_the_worker_does_not_import_openpyxl():
    """worker imports billing, and billing imports openpyxl at module scope."""
    assert "openpyxl" not in _modules_after_importing("report_downloader.worker")


def _signin():
    from reporting_suite.settings import secrets, store
    d = store.load()
    d["reports_username"] = "a-user"
    store.save(d)
    secrets.save_password("reports", "a-user", "a-password")


def test_on_start_invokes_the_deferred_run_job_with_a_jobspec(
        qapp, tmp_appdata, memory_vault, tmp_path, monkeypatch):
    """_on_start is the Start button; it is where the deferred imports
    (SuiteAutomation, JobSpec, run_job) actually get used, so drive it."""
    from report_downloader.qt.panel import DownloaderPanel
    roster_path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: roster_path)
    roster.save_roster([ClientEntry("Acme", True)], roster_path)
    monkeypatch.setattr(cfg_mod, "default_config_path", lambda: tmp_path / "config.json")
    _signin()

    app = DownloaderPanel()
    from PySide6.QtCore import QDate
    app.start_picker.setDate(QDate(2026, 1, 1))
    app.end_picker.setDate(QDate(2026, 1, 31))
    for edit in (app.output_effort_pdf_edit, app.output_effort_excel_edit,
                 app.output_momentum_edit, app.output_billing_edit):
        edit.setText(str(tmp_path))

    calls: list[JobSpec] = []

    def fake_run_job(spec, auto, events, stop_flag) -> None:
        calls.append(spec)

    monkeypatch.setattr("report_downloader.worker.run_job", fake_run_job)
    app._on_start()
    thread = app.worker_thread
    assert thread is not None, "Start did not spawn a worker thread"
    thread.join(timeout=2)
    assert not thread.is_alive(), "worker thread did not finish within the timeout"

    assert len(calls) == 1
    assert isinstance(calls[0], JobSpec)


def test_on_start_returns_before_the_deferred_imports_when_validation_fails(
        qapp, tmp_appdata, memory_vault, tmp_path, monkeypatch):
    """An invalid form returns immediately and never reaches the
    "Starting browser engine…" status line."""
    from report_downloader.qt.panel import DownloaderPanel
    roster_path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: roster_path)
    roster.save_roster([ClientEntry("Acme", True)], roster_path)
    monkeypatch.setattr(cfg_mod, "default_config_path", lambda: tmp_path / "config.json")
    _signin()

    app = DownloaderPanel()
    # Save folders left blank: validate_inputs raises before the deferred imports.

    app._on_start()

    assert app.error_label.text() == "Total Effort PDF folder is required"
    assert app.progress_client_label.text() == "Idle"
    assert app.worker_thread is None


def test_on_start_reports_the_roster_load_error_instead_of_tick_at_least_one(
        qapp, tmp_appdata, memory_vault, tmp_path, monkeypatch):
    from report_downloader.qt.panel import DownloaderPanel
    roster_path = tmp_path / "clients.json"
    roster_path.write_text('{"clients": "not-a-list"}', encoding="utf-8")
    monkeypatch.setattr(roster, "roster_path", lambda: roster_path)
    monkeypatch.setattr(cfg_mod, "default_config_path", lambda: tmp_path / "config.json")

    app = DownloaderPanel()

    app._on_start()

    message = app.error_label.text()
    assert "Tick at least one client" not in message
    assert str(roster_path) in message
    assert app.worker_thread is None
