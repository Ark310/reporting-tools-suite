"""Task 14: every generated report carries the credit and version line.

The line is ADDITIVE: these tests pin both that it is present and that nothing
that was already there moved."""
from __future__ import annotations

import json
import queue
import re
import sys
import threading
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import Workbook, load_workbook

from reporting_suite.credit import credit_line_for_reports

MARKER = "Developed by Abdul Raqeeb Khatri & Claude"


def _line(app: str, version: str) -> str:
    return credit_line_for_reports(app, version)


@pytest.fixture
def capture_text(monkeypatch):
    """Collect every string handed to QPainter.drawText."""
    from PySide6.QtGui import QPainter
    seen: list[str] = []
    original = QPainter.drawText

    def spy(self, *args):
        for a in args:
            if isinstance(a, str):
                seen.append(a)
        return original(self, *args)

    monkeypatch.setattr(QPainter, "drawText", spy)
    return seen


@pytest.fixture
def no_credit(monkeypatch):
    """Simulate a standalone app: reporting_suite.credit cannot be imported."""
    monkeypatch.setitem(sys.modules, "reporting_suite.credit", None)


# ------------------------------------------------------------------ Incident

def test_incident_html_footer_has_credit_outside_the_data_json():
    import incident_scraper
    from incident_scraper.report.html_dashboard import render
    from tests.apps.incident.test_html_dashboard import _ctx
    html = render(_ctx())
    from html import escape
    assert escape(_line("Incident Report Scraper", incident_scraper.APP_VERSION)) in html
    assert "Contoso Incident Report Scraper · internal use only" in html  # kept
    payload = re.search(r'id="slice-data">(.*?)</script>', html, re.S).group(1)
    assert MARKER not in payload
    json.loads(payload)


def test_incident_cover_sheet_credit(tmp_path):
    import incident_scraper
    from incident_scraper.report.excel_writer import write_workbook
    from tests.apps.incident.test_excel_writer import _full_ctx
    write_workbook(tmp_path / "a.xlsx", _full_ctx())
    cover = load_workbook(tmp_path / "a.xlsx")["Cover"]
    values = [c.value for r in cover.iter_rows() for c in r]
    assert _line("Incident Report Scraper", incident_scraper.APP_VERSION) in values


def test_incident_cover_sheet_is_otherwise_unchanged(tmp_path, monkeypatch):
    from incident_scraper.report.excel_writer import write_workbook
    from tests.apps.incident.test_excel_writer import _full_ctx
    write_workbook(tmp_path / "with.xlsx", _full_ctx())
    monkeypatch.setitem(sys.modules, "reporting_suite.credit", None)
    write_workbook(tmp_path / "without.xlsx", _full_ctx())
    w = load_workbook(tmp_path / "with.xlsx")["Cover"]
    wo = load_workbook(tmp_path / "without.xlsx")["Cover"]
    for row in wo.iter_rows():
        for c in row:
            assert w[c.coordinate].value == c.value
    assert w.max_row == wo.max_row + 2          # one blank spacer, then the credit
    assert all(MARKER not in str(c.value) for r in wo.iter_rows() for c in r)


# ------------------------------------------------------------------ rmx

def test_rmx_pdf_footer_draws_the_credit(tmp_path, qapp, capture_text):
    import rmx
    from rmx.gui.pdf_export import export_pdf
    from tests.apps.rmx.test_pdf_export import matrix
    export_pdf(str(tmp_path / "m.pdf"), matrix({"SQA": 3}), "September 2026",
               rmx.__version__)
    assert _line("Resource Matrix", rmx.__version__) in capture_text
    assert any(s.startswith("Page 1 of") for s in capture_text)


def test_rmx_credit_line_is_below_the_footer_row_so_nothing_overlaps(qapp):
    from rmx.gui import pdf_export
    inch = float(pdf_export.DPI)
    footer_y, footer_h = 7.0 * inch, 0.34 * inch
    box = pdf_export.credit_rect(10.2 * inch, footer_y, footer_h, inch)
    assert box.top() >= footer_y + footer_h          # below key and "Page x of y"
    assert box.bottom() <= footer_y + footer_h + pdf_export.MARGIN_IN * inch


# ------------------------------------------------------------------ WTR

def test_wtr_workbook_credit_row_two_below_total_and_nothing_moved(monkeypatch):
    import wtr
    from tests.apps.wtr.test_excel_writer import sample_report, sheet_for
    ws = sheet_for(sample_report())
    total_row = next(r for r in range(1, ws.max_row + 1)
                     if ws.cell(row=r, column=1).value == "Grand Total")
    credit = _line("Weekly Time Ledger", wtr.__version__)
    assert ws.cell(row=total_row + 2, column=1).value == credit
    assert any(str(rng).startswith(f"A{total_row + 2}:")
               for rng in ws.merged_cells.ranges)
    assert all(c.value is None for c in ws[total_row + 1])

    monkeypatch.setitem(sys.modules, "reporting_suite.credit", None)
    base = sheet_for(sample_report())
    assert base.max_row == total_row
    for r in range(1, total_row + 1):
        for c in range(1, base.max_column + 1):
            assert ws.cell(row=r, column=c).value == base.cell(row=r, column=c).value
            assert ws.cell(row=r, column=c).fill.fgColor.rgb == base.cell(row=r, column=c).fill.fgColor.rgb


def test_wtr_pdf_has_credit_on_every_page(tmp_path, qapp, capture_text):
    import wtr
    from tests.apps.wtr.test_excel_writer import sample_report
    from wtr.core.model import Deviation
    from wtr.report.pdf_writer import write_pdf
    report = sample_report()
    report.deviations.append(Deviation("bad_duration", "quinlan 2026-01-26", "blank"))
    out = write_pdf(report, tmp_path / "r.pdf")
    pages = len(re.findall(rb"/Type\s*/Page\b(?!s)", out.read_bytes()))
    line = _line("Weekly Time Ledger", wtr.__version__)
    assert pages >= 2
    assert capture_text.count(line) == pages


def test_wtr_email_body_carries_credit_and_keeps_its_text():
    import wtr
    from wtr.notify.outlook import default_body
    body = default_body(week="w", members=1, billable=1.0, nonbillable=1.0,
                        deviations=0)
    assert _line("Weekly Time Ledger", wtr.__version__) in body
    assert "Items flagged    : 0" in body and "page of the PDF." in body


def test_wtr_email_body_has_no_credit_standalone(no_credit):
    from wtr.notify.outlook import default_body
    body = default_body(week="w", members=1, billable=1.0, nonbillable=1.0,
                        deviations=0)
    assert MARKER not in body


# ------------------------------------------------------------------ Downloader

def test_downloader_summary_first_line_is_the_credit(tmp_path):
    import report_downloader
    from report_downloader.events import LogEvent, drain
    from report_downloader.worker import run_job
    from tests.apps.downloader.test_worker import FakeAutomation, _spec
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme"], tmp_path), FakeAutomation(is_login_screen=False), q,
            threading.Event())
    msgs = [e.message for e in drain(q) if isinstance(e, LogEvent)]
    i = msgs.index("═══ RUN SUMMARY ═══")
    assert msgs[i + 1] == _line("Report Downloader", report_downloader.__version__)
    assert msgs[i + 2].startswith("April 2026 ·")


def test_billing_csv_bytes_are_unchanged(tmp_path, monkeypatch):
    from report_downloader.billing import BillingRow, write_billing_csv
    rows = [BillingRow(client="Acme", offshore=Decimal("247.33"),
                       onshore=Decimal("48.68"))]
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    p = write_billing_csv(rows, tmp_path / "a", date(2026, 4, 1))
    assert MARKER.encode() not in p.read_bytes()
    monkeypatch.setitem(sys.modules, "reporting_suite.credit", None)
    q = write_billing_csv(rows, tmp_path / "b", date(2026, 4, 1))
    assert p.read_bytes() == q.read_bytes()
