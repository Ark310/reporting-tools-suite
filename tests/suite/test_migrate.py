import json


def test_migrate_finds_rmx_entry(memory_vault, tmp_appdata):
    memory_vault.d[("ContosoResourceMatrix", "portal-username")] = "bob"
    memory_vault.d[("ContosoResourceMatrix", "bob")] = "pw"
    from reporting_suite.settings import migrate
    found = [l for l in migrate.find_legacy() if l.source == "Resource Matrix"]
    assert found and migrate.import_legacy(found[0])
    assert memory_vault.d[("ContosoReportingSuite/SupportPortal", "bob")] == "pw"


def test_find_legacy_never_writes(memory_vault, tmp_appdata):
    memory_vault.d[("ContosoResourceMatrix", "portal-username")] = "bob"
    memory_vault.d[("ContosoResourceMatrix", "bob")] = "pw"
    before = dict(memory_vault.d)
    from reporting_suite.settings import migrate, store
    migrate.find_legacy()
    assert memory_vault.d == before
    assert not store.settings_path().exists()


def test_wtr_and_incident_share_one_entry(memory_vault, tmp_appdata):
    d = tmp_appdata / ".contoso"
    d.mkdir()
    (d / "wtr_settings.json").write_text(json.dumps({"username": "carol"}), "utf-8")
    (d / "incident_settings.json").write_text(json.dumps({"username": "carol"}), "utf-8")
    memory_vault.d[("ContosoKBScraper-TicketPortal", "carol")] = "kbpw"
    from reporting_suite.settings import migrate, store
    found = [l for l in migrate.find_legacy() if l.username == "carol"]
    assert len(found) == 1 and found[0].portal == "support"
    assert "Weekly Time Ledger" in found[0].source and "Incident" in found[0].source
    assert "kbpw" not in repr(found[0])
    assert migrate.import_legacy(found[0])
    assert memory_vault.d[("ContosoReportingSuite/SupportPortal", "carol")] == "kbpw"
    assert store.load()["support_username"] == "carol"
    assert "kbpw" not in store.settings_path().read_text("utf-8")


def test_keyring_user_without_password_is_skipped(memory_vault, tmp_appdata):
    d = tmp_appdata / ".contoso"
    d.mkdir()
    (d / "wtr_settings.json").write_text(json.dumps({"username": "dave"}), "utf-8")
    from reporting_suite.settings import migrate
    assert [l for l in migrate.find_legacy() if l.username == "dave"] == []


def test_report_downloader_dpapi_import(memory_vault, tmp_appdata):
    from report_downloader import config as rd
    rd.save(rd.Config(url="http://reports.contoso.example", username="erin",
                      password="dummy-pass-1", remember=True))
    from reporting_suite.settings import migrate, store
    found = [l for l in migrate.find_legacy() if l.source == "Report Downloader"]
    assert found and found[0].portal == "reports" and found[0].username == "erin"
    assert migrate.import_legacy(found[0])
    assert memory_vault.d[("ContosoReportingSuite/ReportsPortal", "erin")] == "dummy-pass-1"
    assert store.load()["reports_username"] == "erin"
    assert "dummy-pass-1" not in store.settings_path().read_text("utf-8")


def test_numeric_and_empty_usernames_do_not_crash(memory_vault, tmp_appdata):
    d = tmp_appdata / ".contoso"
    d.mkdir()
    (d / "wtr_settings.json").write_text(json.dumps({"username": 12345}), "utf-8")
    (d / "incident_settings.json").write_text(json.dumps({"username": ""}), "utf-8")
    memory_vault.d[("ContosoKBScraper-TicketPortal", "12345")] = "numpw"
    from reporting_suite.settings import migrate
    found = migrate.find_legacy()
    assert [(l.portal, l.username) for l in found] == [("support", "12345")]
    assert isinstance(found[0].username, str)
    assert migrate.import_legacy(found[0])
    assert memory_vault.d[("ContosoReportingSuite/SupportPortal", "12345")] == "numpw"


def test_dedupe_tolerates_non_string_username(monkeypatch):
    from reporting_suite.settings import migrate
    items = [migrate.Legacy("support", "A", 7, lambda: "x"),
             migrate.Legacy("support", "B", "7", lambda: "x"),
             migrate.Legacy("support", "C", None, lambda: "x")]
    monkeypatch.setattr(migrate, "_kb_items", lambda: items)
    monkeypatch.setattr(migrate, "_rmx_items", lambda: [])
    monkeypatch.setattr(migrate, "_rd_items", lambda: [])
    out = migrate.find_legacy()
    assert [(l.username, l.source) for l in out] == [("7", "A and B")]
