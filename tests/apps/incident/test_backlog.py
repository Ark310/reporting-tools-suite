from incident_scraper.analysis.backlog import (
    is_open, age_days, open_incidents, oldest_open, backlog_by)

def _rec(iid, status="New", created="2026-01-01", cat="Policy Breach",
         sev="Minor", assignee=None, client="Client A"):
    return {"incident_id": iid, "status": status, "created_date": created,
            "category": cat, "severity": sev, "assigned_to": assignee,
            "client_name": client, "title": f"T-{iid}"}

def test_is_open():
    assert is_open(_rec("1", status="New")) is True
    assert is_open(_rec("2", status="Review")) is True
    assert is_open(_rec("3", status="Closed")) is False
    assert is_open(_rec("4", status=None)) is False     # unknown status is not counted

def test_age_days():
    assert age_days(_rec("1", created="2026-01-01"), "2026-01-11") == 10
    assert age_days(_rec("2", created=None), "2026-01-11") is None
    assert age_days(_rec("3", created="junk"), "2026-01-11") is None

def test_open_incidents_excludes_closed():
    recs = [_rec("1"), _rec("2", status="Closed"), _rec("3", status="Review")]
    assert [r["incident_id"] for r in open_incidents(recs)] == ["1", "3"]

def test_oldest_open_sorted_and_limited():
    recs = [_rec("1", created="2026-01-10"), _rec("2", created="2026-01-01"),
            _rec("3", created="2026-01-05"), _rec("4", status="Closed", created="2020-01-01")]
    rows = oldest_open(recs, "2026-01-20", limit=2)
    assert [r["incident_id"] for r in rows] == ["2", "3"]   # oldest first, closed excluded
    assert rows[0]["age_days"] == 19
    assert set(rows[0]) == {"incident_id", "age_days", "status", "category",
                            "severity", "assigned_to", "client_name", "title"}

def test_backlog_by_groups_open_only():
    recs = [_rec("1", cat="Policy Breach"), _rec("2", cat="QA Issue"),
            _rec("3", cat="Policy Breach", status="Closed")]
    assert backlog_by(recs, "category") == [("Policy Breach", 1), ("QA Issue", 1)]

def test_backlog_by_labels_missing_values():
    recs = [_rec("1", assignee=None), _rec("2", assignee="R1"), _rec("3", client=None)]
    by_assignee = dict(backlog_by(recs, "assigned_to"))
    assert by_assignee["(unassigned)"] == 2      # incidents 1 and 3 have no assignee
    assert by_assignee["R1"] == 1
    assert dict(backlog_by(recs, "client_name"))["(none)"] == 1
