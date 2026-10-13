import json
from incident_scraper.report import brand
from incident_scraper.report.pseudonymize import build_map, apply, apply_change_log, write_key

def test_brand_palette():
    assert brand.PALETTE["brand"] == "#51639e"
    assert "Segoe UI" in brand.FONT_STACK

def test_build_map_stable_sorted():
    recs = [{"client_name": "Beta"}, {"client_name": "Alpha"}, {"client_name": "Beta"}]
    m = build_map(recs)
    assert m == {"Alpha": "Client-001", "Beta": "Client-002"}

def test_apply_does_not_mutate_and_replaces():
    recs = [{"client_name": "Alpha", "incident_id": "1"}, {"client_name": None, "incident_id": "2"}]
    m = build_map(recs)
    out = apply(recs, m)
    assert out[0]["client_name"] == "Client-001"
    assert out[1]["client_name"] is None
    assert recs[0]["client_name"] == "Alpha"     # original untouched

def test_apply_scrubs_client_name_from_text_fields():
    recs = [{"client_name": "Alpha", "title": "TCK-1 - Alpha - late",
             "description": "Alpha did not respond", "initial_review_results": "",
             "resolution_immediate_actions": "", "incident_id": "1",
             "fault_details": [{"comment": "Alpha again"}]}]
    m = build_map(recs)  # {"Alpha": "Client-001"}
    out = apply(recs, m)
    assert out[0]["title"] == "TCK-1 - Client-001 - late"
    assert "Alpha" not in out[0]["description"]
    assert out[0]["fault_details"][0]["comment"] == "Client-001 again"
    # original record untouched (incl. nested fault comment)
    assert recs[0]["title"] == "TCK-1 - Alpha - late"
    assert recs[0]["fault_details"][0]["comment"] == "Alpha again"

def test_scrub_handles_substring_client_names():
    # "Bank" is a substring of "Bank of Acme"; longest-first ordering must apply.
    recs = [{"client_name": "Bank"}, {"client_name": "Bank of Acme"}]
    m = build_map(recs)  # Bank->Client-001, "Bank of Acme"->Client-002
    out = apply([{"client_name": "Bank of Acme", "title": "x - Bank of Acme - y",
                  "description": "", "initial_review_results": "",
                  "resolution_immediate_actions": "", "fault_details": []}], m)
    assert out[0]["title"] == "x - Client-002 - y"   # not "x - Client-001 of Acme - y"

def test_apply_change_log_scrubs_old_new():
    m = {"Sample Client A": "Client-001"}
    log = [{"incident_id": "1", "field": "title", "old": "T - Sample Client A - x",
            "new": "T2 - Sample Client A - y", "detected_at": "2026-07-20"},
           {"incident_id": "1", "field": "fault_details",
            "old": [{"comment": "ping Sample Client A"}], "new": [], "detected_at": "2026-07-20"}]
    out = apply_change_log(log, m)
    assert "Sample Client A" not in out[0]["old"] and out[0]["new"] == "T2 - Client-001 - y"
    assert out[1]["old"][0]["comment"] == "ping Client-001"   # nested list/dict scrubbed
    assert log[0]["old"] == "T - Sample Client A - x"          # non-mutating

def test_write_key(tmp_path):
    p = write_key(tmp_path, {"Alpha": "Client-001"})
    assert p.exists()
    assert json.loads(p.read_text("utf-8"))["Alpha"] == "Client-001"
