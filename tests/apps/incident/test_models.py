from incident_scraper.models import build_incident

# Synthetic sample only — no real incident/customer/employee data.
RAW_SAMPLE = {
    "title": "Incident Detail - Support Portal",
    "fields": {"Portal ID": "10001", "Created Date": "01/15/2026",
               "Created By": "Test Creator", "Updated By": "Test Updater"},
    "dropdowns": {"Incident Status": "Closed", "Severity": "Minor",
                  "Category": "Policy Breach", "Discovered By": "CSQA",
                  "Client Name": "Sample Client Co", "Assigned To": "Select assigned to"},
    "textareas": {"Description": "Sample description text.",
                  "Initial Review Results": "Sample initial review note.",
                  "Resolution / Immediate Actions": "Added some sample dashboard widgets."},
    "faults": [{"individual": "Select individual", "marked_by": "Sample Reviewer",
                "fault": "Select fault", "reason": "Negligence", "comment": ""}],
}

def test_build_maps_core_fields():
    rec = build_incident(RAW_SAMPLE, {"incident_id": "837",
                                      "title": "SAMPLE-001 - Sample Client Co - test incident"})
    assert rec["incident_id"] == "837"
    assert rec["portal_id"] == "10001"
    assert rec["status"] == "Closed"
    assert rec["severity"] == "Minor"
    assert rec["category"] == "Policy Breach"
    assert rec["discovered_by"] == "CSQA"
    assert rec["client_name"] == "Sample Client Co"
    assert rec["created_date"] == "2026-01-15"
    assert rec["created_by"] == "Test Creator"
    assert rec["updated_by"] == "Test Updater"
    assert rec["title"].startswith("SAMPLE-001")

def test_placeholders_become_none():
    rec = build_incident(RAW_SAMPLE, {"incident_id": "837"})
    assert rec["assigned_to"] is None
    assert rec["fault_details"][0]["individual"] is None
    assert rec["fault_details"][0]["fault"] is None
    assert rec["fault_details"][0]["marked_by"] == "Sample Reviewer"
    assert rec["fault_details"][0]["reason"] == "Negligence"

def test_free_text_captured():
    rec = build_incident(RAW_SAMPLE, {"incident_id": "837"})
    assert rec["initial_review_results"] == "Sample initial review note."
    assert rec["resolution_immediate_actions"] == "Added some sample dashboard widgets."

def test_missing_detail_degrades():
    rec = build_incident({"fields": {}, "dropdowns": {}, "textareas": {},
                          "faults": [], "title": ""},
                         {"incident_id": "99", "created_on": "07/10/2026",
                          "severity": "Major", "client": "Sample Client B"})
    assert rec["incident_id"] == "99"
    assert rec["created_date"] == "2026-07-10"   # fell back to list row
    assert rec["severity"] == "Major"
    assert rec["client_name"] == "Sample Client B"
    assert rec["fault_details"] == []
    assert rec["status"] is None
