from openpyxl import load_workbook
from incident_scraper.report.excel_writer import write_workbook

def _ctx(records):
    from incident_scraper.report.context import build_context
    return build_context(records, [], generated_at="2026-07-27T10:54:11",
                         version="1.1.0", pseudonymized=False, today="2026-07-27")

def _full_ctx():
    rec = {"incident_id": "101", "portal_id": "10001", "title": "T-101",
           "client_name": "Sample Client A", "status": "Review", "assigned_to": None,
           "severity": "Minor", "category": "Policy Breach", "discovered_by": "CSQA",
           "created_date": "2026-01-05", "created_by": "Creator One",
           "updated_by": "Resolver One", "description": "d",
           "initial_review_results": "", "resolution_immediate_actions": "fixed",
           "fault_details": [{"individual": "Person X", "marked_by": "Reviewer A",
                              "fault": None, "reason": "Negligence", "comment": ""}],
           "sentiment": {"description": 0.0, "initial_review": 0.0, "resolution": 0.3,
                         "comments": 0.0, "overall": 0.1, "label": "positive"}}
    return {
        "generated_at": "2026-07-20 10:00", "version": "1.0.1", "pseudonymized": False,
        "today": "2026-07-20", "records": [rec],
        "change_log": [{"incident_id": "101", "field": "status", "old": "New",
                        "new": "Review", "detected_at": "2026-07-20"}],
        "weights": {"effort": {"quality": 0.45, "volume": 0.25, "recurrence": 0.30},
                    "reason": {"Negligence": 3.0},
                    "sentiment": {"description": 0.25, "initial_review": 0.20,
                                  "resolution": 0.45, "comments": 0.10}},
        "kpis": {"total": 1, "by_status": {"Review": 1}, "open_count": 1,
                 "new_this_run": 1, "updated_this_run": 1, "avg_sentiment": 0.1},
        "periods": {"week": [], "month": [{"period": "2026-01", "opened": 1,
                    "avg_sentiment": 0.1, "top_category": "Policy Breach"}], "year": []},
        "leaderboards": {"creators": [("Creator One", 1)], "resolvers": [],
                         "discoverers": [("CSQA", 1)], "category_mix": [("Policy Breach", 1)],
                         "severity_mix": [("Minor", 1)], "reason_mix": [("Negligence", 1)],
                         "client_mix": [("Sample Client A", 1)],
                         "troublemakers": [{"individual": "Person X", "marks": 1,
                                            "weighted": 3.0, "reasons": {"Negligence": 1}}]},
        "effort": [],
        "backlog": {"open_count": 1,
                    "oldest": [{"incident_id": "101", "age_days": 196, "status": "Review",
                                "category": "Policy Breach", "severity": "Minor",
                                "assigned_to": None, "client_name": "Sample Client A",
                                "title": "T-101"}],
                    "by_category": [("Policy Breach", 1)], "by_severity": [("Minor", 1)],
                    "by_assignee": [("(unassigned)", 1)], "by_client": [("Sample Client A", 1)]},
    }

def test_workbook_sheets_and_content(tmp_path):
    out = tmp_path / "incidents.xlsx"
    write_workbook(out, _full_ctx())
    wb = load_workbook(out)
    for s in ["Cover", "Raw Incidents", "Fault Details", "People", "Trends", "Backlog",
              "Weekly", "Monthly", "Yearly", "Sentiment", "Methodology", "Change Log"]:
        assert s in wb.sheetnames
    raw = wb["Raw Incidents"]
    headers = [c.value for c in raw[1]]
    assert "incident_id" in headers and "status" in headers
    assert "observed_closed_at" not in headers
    assert raw.cell(row=2, column=1).value == "101"
    assert [c.value for c in wb["Monthly"][1]] == ["period", "opened", "avg_sentiment", "top_category"]
    backlog_headers = [c.value for c in wb["Backlog"][1]]
    assert "age_days" in backlog_headers
    assert wb["Backlog"].cell(row=2, column=2).value == 196
    meth = " ".join(str(c.value) for row in wb["Methodology"].iter_rows() for c in row if c.value)
    assert "quality" in meth and "0.45" in meth
    assert wb["Fault Details"].cell(row=2, column=1).value == "101"


def _rec_with(**kw):
    base = {"incident_id": "1", "portal_id": "P1", "title": "T", "client_name": "C",
            "status": "Closed", "severity": "Minor", "category": "Policy Breach",
            "discovered_by": "CSQA", "assigned_to": "R", "created_date": "2026-01-05",
            "created_by": "C1", "updated_by": "R", "description": "",
            "initial_review_results": "", "resolution_immediate_actions": "",
            "fault_details": [], "sentiment": {"overall": 0.0, "label": "neutral"}}
    base.update(kw)
    return base


def test_raw_incidents_includes_the_narrative_columns(tmp_path):
    from openpyxl import load_workbook
    from incident_scraper.report.excel_writer import write_workbook
    ctx = _ctx([_rec_with(description="the problem",
                          resolution_immediate_actions="the fix")])
    p = tmp_path / "w.xlsx"
    write_workbook(p, ctx)
    ws = load_workbook(p)["Raw Incidents"]
    headers = [c.value for c in ws[1]]
    for col in ("description", "initial_review_results", "resolution_immediate_actions"):
        assert col in headers
    row = {h: ws.cell(row=2, column=i + 1).value for i, h in enumerate(headers)}
    assert row["description"] == "the problem"
    assert row["resolution_immediate_actions"] == "the fix"


def test_narrative_details_sheet_flags_missing_text(tmp_path):
    from openpyxl import load_workbook
    from incident_scraper.report.excel_writer import write_workbook
    ctx = _ctx([_rec_with(incident_id="1", description="has text"),
                _rec_with(incident_id="2")])
    p = tmp_path / "w.xlsx"
    write_workbook(p, ctx)
    ws = load_workbook(p)["Narrative Details"]
    headers = [c.value for c in ws[1]]
    assert headers == ["incident_id", "title", "description",
                       "initial_review_results", "resolution_immediate_actions",
                       "has_details"]
    rows = {ws.cell(row=r, column=1).value: ws.cell(row=r, column=6).value
            for r in (2, 3)}
    assert rows["1"] == "yes"
    assert rows["2"] == "no"
    assert ws.cell(row=3, column=3).value == "No description recorded"


def test_fault_details_replaces_blank_rows_with_one_explicit_row(tmp_path):
    from openpyxl import load_workbook
    from incident_scraper.report.excel_writer import write_workbook
    blank = _rec_with(incident_id="1", fault_details=[
        {"individual": "", "marked_by": "", "fault": "", "reason": "", "comment": ""},
        {"individual": "", "marked_by": "", "fault": "", "reason": "", "comment": ""}])
    real = _rec_with(incident_id="2", fault_details=[
        {"individual": "Person One", "marked_by": "Mgr", "fault": "Yes",
         "reason": "Negligence", "comment": "c"}])
    p = tmp_path / "w.xlsx"
    write_workbook(p, _ctx([blank, real]))
    ws = load_workbook(p)["Fault Details"]
    rows = [[c.value for c in row] for row in ws.iter_rows(min_row=2)]
    assert len(rows) == 2                      # two blank rows collapse into one
    by_id = {r[0]: r for r in rows}
    assert by_id["1"][1] == "No incident details recorded"
    assert by_id["2"][1] == "Person One"


def test_incident_with_no_fault_rows_at_all_also_gets_the_explicit_row(tmp_path):
    from openpyxl import load_workbook
    from incident_scraper.report.excel_writer import write_workbook
    p = tmp_path / "w.xlsx"
    write_workbook(p, _ctx([_rec_with(incident_id="7", fault_details=[])]))
    ws = load_workbook(p)["Fault Details"]
    rows = [[c.value for c in row] for row in ws.iter_rows(min_row=2)]
    assert rows == [["7", "No incident details recorded", None, None, None, None]]


def test_narrative_columns_wrap_long_text(tmp_path):
    """Spec 6.2 requires wrapped text on the narrative columns. Without wrap_text,
    paragraph-length narrative renders as one clipped line on every row."""
    from openpyxl import load_workbook
    from incident_scraper.report.excel_writer import write_workbook
    long_text = "sentence one. " * 40
    p = tmp_path / "w.xlsx"
    write_workbook(p, _ctx([_rec_with(description=long_text)]))
    wb = load_workbook(p)
    for sheet in ("Raw Incidents", "Narrative Details"):
        ws = wb[sheet]
        headers = [c.value for c in ws[1]]
        idx = headers.index("description") + 1
        assert ws.cell(row=2, column=idx).alignment.wrap_text is True, sheet
