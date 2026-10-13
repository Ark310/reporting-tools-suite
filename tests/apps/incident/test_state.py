import json
from pathlib import Path
from incident_scraper.state import IncidentStore

def rec(**kw):
    base = {"incident_id": "837", "status": "Review", "created_date": "2026-06-24",
            "portal_id": "10001", "category": "Policy Breach", "severity": "Minor"}
    base.update(kw)
    return base

def test_new_then_unchanged(tmp_path):
    s = IncidentStore(tmp_path); s.load()
    assert s.classify(rec()) == "new"
    assert s.upsert(rec(), "2026-07-17") == "new"
    s2 = IncidentStore(tmp_path); s2.load()
    assert s2.classify(rec()) == "unchanged"
    assert s2.upsert(rec(), "2026-07-18") == "unchanged"

def test_update_writes_changelog(tmp_path):
    s = IncidentStore(tmp_path); s.load()
    s.upsert(rec(status="Review"), "2026-07-17")
    assert s.upsert(rec(status="Closed"), "2026-07-18") == "updated"
    log = (tmp_path / "state" / "change_log.jsonl").read_text(encoding="utf-8").strip().splitlines()
    entry = json.loads(log[-1])
    assert entry["incident_id"] == "837"
    assert entry["field"] == "status"
    assert entry["old"] == "Review" and entry["new"] == "Closed"

def test_record_file_written(tmp_path):
    s = IncidentStore(tmp_path); s.load()
    s.upsert(rec(), "2026-07-17")
    saved = json.loads((tmp_path / "data" / "incident_837.json").read_text(encoding="utf-8"))
    assert saved["incident_id"] == "837"
    assert "content_hash" in saved

def test_load_from_flushed_state_file(tmp_path):
    s = IncidentStore(tmp_path); s.load()
    s.upsert(rec(), "2026-07-17"); s.flush()   # journal truncated; only state file remains
    s2 = IncidentStore(tmp_path); s2.load()
    assert s2.classify(rec()) == "unchanged"

def test_corrupt_state_file_is_backed_up_not_lost(tmp_path):
    (tmp_path / "state").mkdir(parents=True, exist_ok=True)
    (tmp_path / "state" / "scraped_incidents.json").write_text("{ not json", encoding="utf-8")
    s = IncidentStore(tmp_path); s.load()      # must not raise
    assert s.state == {}
    assert (tmp_path / "state" / "scraped_incidents.json.corrupt").exists()

def test_no_observed_closed_at_written(tmp_path):
    s = IncidentStore(tmp_path); s.load()
    s.upsert(rec(status="Closed"), "2026-07-20"); s.flush()
    state = json.loads((tmp_path / "state" / "scraped_incidents.json").read_text("utf-8"))
    assert "observed_closed_at" not in state["837"]
    saved = json.loads((tmp_path / "data" / "incident_837.json").read_text("utf-8"))
    assert "observed_closed_at" not in saved
