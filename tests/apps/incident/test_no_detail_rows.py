import pytest
from openpyxl import load_workbook
from incident_scraper.models import build_incident
from incident_scraper.normalize import content_hash
from incident_scraper.report.faults import real_faults
from incident_scraper.report.excel_writer import write_workbook
from incident_scraper.state import IncidentStore
from .test_excel_writer import _full_ctx

BLANK = {"individual": None, "marked_by": None, "fault": None, "reason": None, "comment": ""}
ROW = {"incident_id": "9"}

def _raw(faults):
    return {"title": "T", "fields": {}, "dropdowns": {}, "textareas": {}, "faults": faults}

def _msg(text):
    return {"individual": text, "marked_by": "", "fault": "", "reason": "", "comment": ""}

@pytest.mark.parametrize("text", [
    'No detail rowsClick "Add New" to add one.',
    'No detail rows Click "Add New" to add one.',
    'NO DETAIL ROWS - Click "Add New" to add one.',
    'no detail rowsclick "add new" to add one.',
])
def test_message_row_becomes_blank_placeholder(text):
    rec = build_incident(_raw([_msg(text)]), ROW)
    assert rec["fault_details"] == [BLANK]
    assert real_faults(rec) == []

def test_message_row_matches_old_blank_placeholder():
    old = build_incident(_raw([{"individual": "Select individual", "marked_by": "Select marked by",
                                "fault": "Select fault", "reason": "Select reason", "comment": ""}]), ROW)
    new = build_incident(_raw([_msg('No detail rowsClick "Add New" to add one.')]), ROW)
    assert old["fault_details"] == new["fault_details"]

def test_unchanged_against_stored_blank_placeholder(tmp_path):
    old = build_incident(_raw([{"individual": "Select individual", "marked_by": "",
                                "fault": "", "reason": "", "comment": ""}]), ROW)
    s = IncidentStore(tmp_path); s.load()
    assert s.upsert(old, "2026-10-13") == "new"
    new = build_incident(_raw([_msg('No detail rowsClick "Add New" to add one.')]), ROW)
    assert content_hash(new) == content_hash(old)
    assert s.upsert(new, "2026-10-14") == "unchanged"

def test_real_fault_rows_unaffected():
    real = {"individual": "Person X", "marked_by": "Reviewer", "fault": "Late",
            "reason": "Negligence", "comment": "c"}
    rec = build_incident(_raw([real, _msg("No detail rows")]), ROW)
    assert rec["fault_details"][0] == real
    assert len(real_faults(rec)) == 1

def test_individual_starting_like_message_but_with_content_kept():
    row = {"individual": "No detail rows", "marked_by": "Reviewer", "fault": "", "reason": "", "comment": ""}
    rec = build_incident(_raw([row]), ROW)
    assert rec["fault_details"][0]["individual"] == "No detail rows"

def test_change_log_list_values_written_as_json(tmp_path):
    ctx = _full_ctx()
    old = [{"individual": "No detail rows", "comment": "é"}]
    ctx["change_log"] = [{"incident_id": "101", "field": "fault_details", "old": old,
                          "new": [BLANK], "detected_at": "2026-10-14"},
                         {"incident_id": "101", "field": "status", "old": "New",
                          "new": "Review", "detected_at": "2026-10-14"}]
    out = tmp_path / "x.xlsx"
    write_workbook(out, ctx)
    ws = load_workbook(out)["Change Log"]
    assert ws.cell(row=2, column=3).value == '[{"individual": "No detail rows", "comment": "é"}]'
    assert ws.cell(row=2, column=4).value.startswith('[{"individual": null')
    assert ws.cell(row=3, column=3).value == "New"
