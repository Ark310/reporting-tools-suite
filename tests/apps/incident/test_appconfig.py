import json
from incident_scraper import appconfig

def test_defaults_when_missing(tmp_path):
    from pathlib import Path
    cfg = appconfig.load(tmp_path / "nope.json")
    assert cfg["portal_url"] == "https://portal.contoso.example"
    # Suite spec 11.6: unset -> Documents/Contoso Reports/Incident Reports (was "output").
    assert Path(cfg["output_dir"]).parts[-2:] == ("Contoso Reports", "Incident Reports")
    assert cfg["workers"] == 4
    assert cfg["pseudonymize"] is False
    assert cfg["username"] is None

def test_save_then_load_roundtrip(tmp_path):
    p = tmp_path / "cfg.json"
    appconfig.save({"username": "abc", "workers": 8, "pseudonymize": True}, p)
    cfg = appconfig.load(p)
    assert cfg["username"] == "abc"
    assert cfg["workers"] == 8
    assert cfg["pseudonymize"] is True
    assert cfg["portal_url"] == "https://portal.contoso.example"   # default filled in
    # never stores a password key
    assert "password" not in json.loads(p.read_text("utf-8"))

def test_config_path_under_home():
    p = appconfig.config_path()
    assert p.name == "incident_settings.json"
    assert ".contoso" in str(p)

def test_weight_defaults_present(tmp_path):
    cfg = appconfig.load(tmp_path / "nope.json")
    assert cfg["effort_weights"] == {"quality": 0.45, "volume": 0.25, "recurrence": 0.30}
    assert cfg["reason_weights"] == {"Negligence": 3.0}
    assert cfg["sentiment_weights"] == {"description": 0.25, "initial_review": 0.20,
                                        "resolution": 0.45, "comments": 0.10}

def test_new_v110_defaults(tmp_path):
    from incident_scraper import appconfig
    cfg = appconfig.load(path=tmp_path / "nope.json")
    assert cfg["open_last_on_startup"] is False
    assert cfg["window_geometry"] is None

def test_open_last_on_startup_round_trips_through_save(tmp_path):
    from incident_scraper import appconfig
    p = tmp_path / "cfg.json"
    appconfig.save({"open_last_on_startup": True}, path=p)
    assert appconfig.load(path=p)["open_last_on_startup"] is True
