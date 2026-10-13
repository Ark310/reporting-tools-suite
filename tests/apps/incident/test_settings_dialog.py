import pytest

@pytest.mark.gui
def test_settings_dialog_roundtrip(qapp, tmp_path, monkeypatch):
    from incident_scraper.gui.settings_dialog import SettingsDialog
    cfg = {"portal_url": "https://portal.contoso.example", "username": "abc",
           "output_dir": "output", "workers": 4, "pseudonymize": False}
    dlg = SettingsDialog(cfg)
    dlg.workers_spin.setValue(7)
    dlg.pseudo_check.setChecked(True)
    vals = dlg.values()
    assert vals["workers"] == 7 and vals["pseudonymize"] is True
    assert vals["username"] == "abc"

@pytest.mark.gui
def test_password_only_to_keyring_never_config(qapp, tmp_path, monkeypatch):
    import incident_scraper.gui.settings_dialog as sd
    saved = {}
    monkeypatch.setattr(sd.keyring, "set_password",
                        lambda svc, user, pw: saved.update({"svc": svc, "user": user, "pw": pw}))
    monkeypatch.setattr(sd.appconfig, "config_path", lambda: tmp_path / "cfg.json")
    cfg = {"portal_url": "https://x", "username": "abc", "output_dir": "output",
           "workers": 4, "pseudonymize": False}
    dlg = SettingsDialog(cfg) if False else sd.SettingsDialog(cfg)
    dlg.pw_edit.setText("s3cret-value")
    dlg.save()
    import json
    written = json.loads((tmp_path / "cfg.json").read_text("utf-8"))
    assert "password" not in written and "s3cret-value" not in json.dumps(written)
    assert saved.get("pw") == "s3cret-value" and saved.get("user") == "abc"

@pytest.mark.gui
def test_weight_widgets_roundtrip(qapp):
    from incident_scraper.gui.settings_dialog import SettingsDialog
    cfg = {"portal_url": "https://x", "username": "abc", "output_dir": "output",
           "workers": 4, "pseudonymize": False,
           "effort_weights": {"quality": 0.45, "volume": 0.25, "recurrence": 0.30},
           "reason_weights": {"Negligence": 3.0},
           "sentiment_weights": {"description": 0.25, "initial_review": 0.20,
                                 "resolution": 0.45, "comments": 0.10}}
    dlg = SettingsDialog(cfg)
    dlg.effort_spins["quality"].setValue(0.90)
    dlg.sentiment_spins["resolution"].setValue(0.80)
    vals = dlg.values()
    assert vals["effort_weights"]["quality"] == 0.90
    assert vals["sentiment_weights"]["resolution"] == 0.80
    assert vals["reason_weights"]["Negligence"] == 3.0     # from the reason table

@pytest.mark.gui
def test_weight_info_buttons_and_help(qapp, monkeypatch):
    import incident_scraper.gui.settings_dialog as sd
    cfg = {"portal_url": "https://x", "username": "abc", "output_dir": "output",
           "workers": 4, "pseudonymize": False,
           "effort_weights": {"quality": 0.45, "volume": 0.25, "recurrence": 0.30},
           "reason_weights": {"Negligence": 3.0},
           "sentiment_weights": {"description": 0.25, "initial_review": 0.20,
                                 "resolution": 0.45, "comments": 0.10}}
    dlg = sd.SettingsDialog(cfg)
    # one info button per fixed weight + one for the reason group
    expected = {"effort.quality", "effort.volume", "effort.recurrence",
                "sentiment.description", "sentiment.initial_review",
                "sentiment.resolution", "sentiment.comments", "reasons"}
    assert set(dlg.info_buttons) == expected
    # every popup has substantial, beginner-oriented copy
    for key in expected:
        assert len(sd._WEIGHT_HELP[key]) > 120
    assert "positive" in sd._WEIGHT_HELP["sentiment.description"].lower()
    assert "Negligence" in sd._WEIGHT_HELP["reasons"]
    # clicking an info button opens the popup with that weight's text
    captured = {}
    monkeypatch.setattr(sd.QMessageBox, "information",
                        lambda parent, title, text: captured.update(title=title, text=text))
    dlg.info_buttons["effort.quality"].click()
    assert "Quality" in captured["title"]
    assert "resolution" in captured["text"].lower()

@pytest.mark.gui
def test_open_last_on_startup_round_trips(qapp):
    from incident_scraper.gui.settings_dialog import SettingsDialog
    dlg = SettingsDialog({"open_last_on_startup": True})
    assert dlg.open_last_check.isChecked() is True
    assert dlg.values()["open_last_on_startup"] is True
    dlg.open_last_check.setChecked(False)
    assert dlg.values()["open_last_on_startup"] is False

@pytest.mark.gui
def test_open_last_on_startup_defaults_off_when_absent_from_config(qapp):
    from incident_scraper.gui.settings_dialog import SettingsDialog
    dlg = SettingsDialog({})
    assert dlg.open_last_check.isChecked() is False
    assert dlg.values()["open_last_on_startup"] is False
