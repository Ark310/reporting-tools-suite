import json
import incident_scraper.creds as creds

def test_load_credentials_prefers_local_and_reads_keyring(tmp_path, monkeypatch):
    local = tmp_path / "incident_settings.json"
    local.write_text(json.dumps({"portal_url": "https://portal.contoso.example",
                                 "username": "abc"}), encoding="utf-8")
    monkeypatch.setattr(creds.keyring, "get_password", lambda svc, user: "secret14chars!")
    base, user, pw = creds.load_credentials(str(local))
    assert base == "https://portal.contoso.example"
    assert user == "abc"
    assert pw == "secret14chars!"

def test_load_credentials_raises_without_password(tmp_path, monkeypatch):
    local = tmp_path / "incident_settings.json"
    local.write_text(json.dumps({"username": "abc"}), encoding="utf-8")
    monkeypatch.setattr(creds.keyring, "get_password", lambda svc, user: None)
    try:
        creds.load_credentials(str(local))
        assert False, "expected RuntimeError"
    except RuntimeError:
        pass
