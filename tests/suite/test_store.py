import pytest
from reporting_suite.settings import store

def test_defaults_and_secret_stripping(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    d = store.load()
    assert d["support_url"] == "https://portal.contoso.example"
    d["password"] = "x"; d["wtr"] = {"secret": "y", "standard_hours": 7.0}
    store.save(d)
    text = store.settings_path().read_text("utf-8")
    assert "password" not in text and "secret" not in text and "7.0" in text

def test_corrupt_file_is_reported_not_wiped(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    p = store.settings_path(); p.parent.mkdir(parents=True); p.write_text("{oops", "utf-8")
    d = store.load()
    assert d["_load_error"]
    assert (p.parent / "settings.json.corrupt").exists()

@pytest.mark.parametrize("body", ["[]", '"x"', "42"])
def test_non_object_json_is_set_aside(tmp_path, monkeypatch, body):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    p = store.settings_path(); p.parent.mkdir(parents=True); p.write_text(body, "utf-8")
    d = store.load()
    assert d["_load_error"]
    assert (p.parent / "settings.json.corrupt").exists()
    assert not p.exists()
