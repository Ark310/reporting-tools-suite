from pathlib import Path
from incident_scraper.analysis.store_reader import load_records, load_change_log

STORE = Path(__file__).parent / "fixtures" / "mini_store"

def test_load_records_sorted():
    recs = load_records(STORE)
    assert [r["incident_id"] for r in recs] == ["101", "102"]
    assert recs[0]["client_name"] == "Sample Client A"

def test_load_change_log():
    log = load_change_log(STORE)
    assert len(log) == 1
    assert log[0]["field"] == "status"

def test_missing_change_log_is_empty(tmp_path):
    assert load_change_log(tmp_path) == []
