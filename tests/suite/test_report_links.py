"""View-last-report buttons on every app tab."""
from __future__ import annotations

import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from reporting_suite.shell import home_summary
from reporting_suite.shell.report_links import ReportLinks, last_reports


@pytest.fixture(autouse=True)
def _apps_on_path():
    from reporting_suite.__main__ import ensure_apps_on_path
    ensure_apps_on_path()


@pytest.fixture
def opened(monkeypatch):
    from PySide6.QtGui import QDesktopServices
    calls = []
    monkeypatch.setattr(QDesktopServices, "openUrl",
                        lambda u: calls.append(u.toLocalFile()) or True)
    return calls


def _labels(links):
    return list(links._buttons)


def test_disabled_with_no_targets(qapp):
    links = ReportLinks(["Open last Excel", "Open last PDF"])
    assert _labels(links) == ["Open last Excel", "Open last PDF"]
    assert not any(b.isEnabled() for b in links._buttons.values())


def test_click_opens_existing(qapp, tmp_path, opened):
    f = tmp_path / "r.pdf"
    f.write_text("x")
    links = ReportLinks(["Open last PDF"])
    links.set_targets({"Open last PDF": str(f)})
    assert links.button("Open last PDF").isEnabled()
    links.button("Open last PDF").click()
    assert len(opened) == 1 and Path(opened[0]) == f


def test_missing_target_disables(qapp, tmp_path, opened):
    links = ReportLinks(["Open last PDF"])
    links.set_targets({"Open last PDF": str(tmp_path / "gone.pdf")})
    links.button("Open last PDF").click()
    assert opened == []
    assert not links.button("Open last PDF").isEnabled()
    assert links.button("Open last PDF").toolTip() == "Report not found"


def test_exe_target_is_refused(qapp, tmp_path, opened):
    exe = tmp_path / "evil.exe"
    exe.write_text("x")
    links = ReportLinks(["Open last PDF"])
    links.set_targets({"Open last PDF": str(exe)})
    links.button("Open last PDF").click()
    assert opened == []


def test_last_reports_from_summary(tmp_appdata):
    assert last_reports("wtr") == {"Open last Excel": None, "Open last PDF": None}
    home_summary.update("wtr", last_xlsx="a.xlsx", last_pdf="a.pdf")
    home_summary.update("rmx", last_pdf="m.pdf")
    assert last_reports("wtr") == {"Open last Excel": "a.xlsx", "Open last PDF": "a.pdf"}
    assert last_reports("rmx") == {"Open last PDF": "m.pdf"}


def test_last_reports_incident(tmp_appdata, memory_vault):
    from incident_scraper import appconfig
    out = tmp_appdata / "o"
    out.mkdir()
    (out / "report.html").write_text("x")
    appconfig.save({"output_dir": str(out)})
    got = last_reports("incident")
    assert got["Open dashboard"].endswith("report.html") and got["Open Excel"] is None


def test_last_reports_downloader_common_parent(tmp_appdata, memory_vault):
    from report_downloader import config as rd
    root = tmp_appdata / "Month"
    dirs = [str(root / n) for n in ("a", "b", "c", "d")]
    rd.save(rd.Config(output_folder_effort_pdf=dirs[0], output_folder_effort_excel=dirs[1],
                      output_folder_momentum=dirs[2], output_folder_billing=dirs[3]))
    assert Path(last_reports("downloader")["Open reports folder"]) == root


def _suite(monkeypatch, tmp_appdata):
    from reporting_suite.auth import hooks
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.shell.main_window import SuiteWindow
    monkeypatch.setattr(hooks, "_shutdown", [])
    monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_appdata))
    return SuiteWindow(), SettingsTab()


def _rmx_inner(monkeypatch, tmp_appdata, export):
    from rmx.gui import pdf_export
    from reporting_suite.adapters import rmx as ad
    monkeypatch.setattr(pdf_export, "export_pdf", export)
    w, settings = _suite(monkeypatch, tmp_appdata)
    inner = ad.mount(w, settings)
    inner.matrix = SimpleNamespace(company=SimpleNamespace(headcount=1))
    inner._selected_period = lambda: SimpleNamespace(label="May")
    return w, inner


def test_rmx_save_pdf_records_last_pdf(qapp, tmp_appdata, memory_vault, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    out = tmp_path / "m.pdf"
    w, inner = _rmx_inner(monkeypatch, tmp_appdata, lambda path, *a, **k: 3)
    assert _labels(inner.report_links) == ["Open last PDF"]
    assert not inner.report_links.button("Open last PDF").isEnabled()
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(out), "")))
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    inner._save_pdf()
    assert home_summary.read()["rmx"]["last_pdf"] == str(out)
    assert inner.report_links.button("Open last PDF").isEnabled()


def test_rmx_failed_save_records_nothing(qapp, tmp_appdata, memory_vault, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    def boom(*a, **k):
        raise OSError("locked")
    w, inner = _rmx_inner(monkeypatch, tmp_appdata, boom)
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(tmp_path / "m.pdf"), "")))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: 0))
    inner._save_pdf()
    assert home_summary.read() == {}


def test_wtr_records_saves_not_email_copies(qapp, tmp_appdata, memory_vault, monkeypatch,
                                            tmp_path):
    import wtr.report.excel_writer as xw
    from wtr.report import pdf_writer
    from reporting_suite.adapters import wtr as ad
    monkeypatch.setattr(pdf_writer, "write_pdf", lambda report, target, *a, **k: Path(target))
    monkeypatch.setattr(xw, "write_workbook", lambda report, target, **k: Path(target))
    w, settings = _suite(monkeypatch, tmp_appdata)
    inner = ad.mount(w, settings)
    assert _labels(inner.report_links) == ["Open last Excel", "Open last PDF"]
    inner._result = SimpleNamespace(report=object(), records=[])
    sys_tmp = tmp_path / "sys-tmp"
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(sys_tmp))
    keep = tmp_path / "keep"
    keep.mkdir()
    inner._write(keep / "a.xlsx")
    pdf_writer.write_pdf(object(), keep / "a.pdf")
    sys_tmp = tmp_path / "sys-tmp"
    sys_tmp.mkdir()
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(sys_tmp))
    inner._write(sys_tmp / "suite-email-copy.xlsx")
    got = home_summary.read()["wtr"]
    assert got["last_xlsx"] == str((keep / "a.xlsx").resolve())
    assert got["last_pdf"] == str((keep / "a.pdf").resolve())
    assert inner.report_links.button("Open last Excel").toolTip() == got["last_xlsx"]


def test_downloader_button_uses_panel_parent(qapp, tmp_appdata, memory_vault, monkeypatch,
                                             tmp_path, opened):
    from reporting_suite.adapters import downloader as ad
    w, settings = _suite(monkeypatch, tmp_appdata)
    tabs = ad.mount(w, settings)
    links = tabs.panel.report_links
    assert _labels(links) == ["Open reports folder"]
    tabs.panel.output_parent_edit.setText(str(tmp_path))
    links.refresh()
    links.button("Open reports folder").click()
    assert len(opened) == 1 and Path(opened[0]) == tmp_path


def test_links_show_only_on_their_tab(qapp, tmp_appdata, memory_vault, monkeypatch):
    from reporting_suite.adapters import rmx as ad
    w, settings = _suite(monkeypatch, tmp_appdata)
    inner = ad.mount(w, settings)
    w.show()
    w.tabs.setCurrentIndex(0)
    assert not inner.report_links.isVisible()
    w.tabs.setCurrentWidget(inner)
    assert inner.report_links.isVisible()
    w.close()


def test_stylesheet_has_secondary_disabled_rule():
    from reporting_suite.shell.theme import stylesheet
    css = stylesheet()
    assert 'QPushButton[secondary="true"]:disabled' in css
    assert css.index('QPushButton[secondary="true"]:disabled') > css.index('QPushButton[secondary="true"] {')


def test_wrong_type_target_disables_with_reason(qapp, tmp_path, opened):
    exe = tmp_path / "evil.exe"
    exe.write_text("x")
    links = ReportLinks(["Open last PDF"])
    links.set_targets({"Open last PDF": str(exe)})
    links.button("Open last PDF").click()
    assert opened == []
    assert not links.button("Open last PDF").isEnabled()
    assert links.button("Open last PDF").toolTip() == "Can't open this file type"


def test_incident_vanished_target_disables_button(qapp, tmp_appdata, memory_vault, monkeypatch,
                                                  tmp_path, opened):
    from reporting_suite.adapters import incident as ad
    from reporting_suite.auth import hooks
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.shell.main_window import SuiteWindow
    monkeypatch.setattr(hooks, "_shutdown", [])
    tabs = ad.mount(SuiteWindow(), SettingsTab())
    inner = tabs.widget(0)
    good = tmp_path / "report.html"
    good.write_text("x")
    inner._last = {"html": str(good), "xlsx": str(tmp_path / "gone.xlsx"), "dir": str(tmp_path)}
    inner.open_html_btn.setEnabled(True)
    inner.open_html_btn.click()
    assert len(opened) == 1
    inner.open_xlsx_btn.setEnabled(True)
    inner.open_xlsx_btn.click()
    assert len(opened) == 1
    assert not inner.open_xlsx_btn.isEnabled()
    assert inner.open_xlsx_btn.toolTip() == "Report not found"
    assert inner.open_html_btn.isEnabled()
    inner.open_xlsx_btn.setEnabled(True)      # what the app's refresh does
    assert inner.open_xlsx_btn.toolTip() == ""
