from incident_scraper.normalize import parse_date, clean, blank_if_placeholder, content_hash

def test_parse_date_valid():
    assert parse_date("06/24/2026") == "2026-06-24"

def test_parse_date_bad_and_empty():
    assert parse_date("") is None
    assert parse_date(None) is None
    assert parse_date("not a date") is None

def test_clean_collapses_ws():
    assert clean("  Policy   Breach \n") == "Policy Breach"
    assert clean(None) == ""

def test_blank_if_placeholder():
    assert blank_if_placeholder("Select individual") is None
    assert blank_if_placeholder("  ") is None
    assert blank_if_placeholder("CSQA") == "CSQA"

def test_content_hash_ignores_volatile_and_is_stable():
    a = {"incident_id": "837", "status": "Closed",
         "scraped_at": "2026-07-17T10:00:00", "_run_date": "2026-07-17"}
    b = {"incident_id": "837", "status": "Closed",
         "scraped_at": "2026-07-18T23:00:00", "_run_date": "2026-07-18"}
    clean = {"incident_id": "837", "status": "Closed"}
    assert content_hash(a) == content_hash(b) == content_hash(clean)

def test_content_hash_changes_on_meaningful_field():
    a = {"incident_id": "837", "status": "Closed"}
    b = {"incident_id": "837", "status": "Review"}
    assert content_hash(a) != content_hash(b)
