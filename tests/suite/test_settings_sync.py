"""Round 2 task 3: each app's real settings in the Settings tab, two-way synced.

The app tab and the Settings section show two instances of the same widget,
bound to one shared AppSettingsModel per app. A save in either view updates
the other at once (no event-loop turn needed), the model re-reads the file
before writing so neither view overwrites the other's change with a stale copy,
and file formats and locations are unchanged."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _apps_on_path(monkeypatch):
    from reporting_suite.__main__ import ensure_apps_on_path
    ensure_apps_on_path()
    from reporting_suite.auth import hooks
    monkeypatch.setattr(hooks, "_shutdown", [])
    monkeypatch.setattr(hooks, "_close_vetoes", [])
    from reporting_suite.settings import app_models
    app_models._reset()
    yield
    app_models._reset()


def _suite():
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.shell.main_window import SuiteWindow
    w = SuiteWindow()
    settings = SettingsTab(broker=None)
    w.set_app_widget("Settings", settings)
    w.settings = settings
    settings.suite_window = w       # keeps the window (and the app tabs) alive with the test
    return w, settings


def _keys(path: Path) -> set:
    return set(json.loads(path.read_text(encoding="utf-8")))


# --- the model on its own -----------------------------------------------------

def test_model_save_merges_onto_fresh_file_and_emits(tmp_path):
    from reporting_suite.settings.app_models import AppSettingsModel
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"a": 1, "b": 2, "c": 3}))
    load = lambda: json.loads(p.read_text())                        # noqa: E731
    save = lambda d: p.write_text(json.dumps(d))                     # noqa: E731
    m = AppSettingsModel("x", load, save)
    seen = []
    m.changed.connect(lambda: seen.append(1))
    view_a = m.load()                                                # view A loads
    m.save({"a": 10})                                                # view B saves a
    p.write_text(json.dumps({**json.loads(p.read_text()), "c": 30}))   # someone else writes c
    m.save({"b": 20, **{}})                                          # view A saves only b
    assert json.loads(p.read_text()) == {"a": 10, "b": 20, "c": 30}
    assert view_a == {"a": 1, "b": 2, "c": 3}
    assert seen == [1, 1]


def test_model_for_is_one_instance_per_app():
    from reporting_suite.settings.app_models import model_for
    assert model_for("incident") is model_for("incident")
    assert model_for("incident") is not model_for("wtr")
    with pytest.raises(KeyError):
        model_for("nope")


# --- Incident Reports -----------------------------------------------------------

def _incident(monkeypatch, tmp_path):
    import incident_scraper.gui.main_window as mw
    from incident_scraper import appconfig
    from reporting_suite.adapters import incident as ad
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: ("b", "u", "p"))
    p = tmp_path / ".contoso" / "incident_settings.json"
    monkeypatch.setattr(appconfig, "config_path", lambda: p)
    appconfig.save({"output_dir": str(tmp_path / "out"), "window_geometry": "AAA"})
    w, settings = _suite()
    tabs = ad.mount(w, settings)
    return settings, tabs, p


def test_incident_settings_section_is_the_real_page(qapp, tmp_appdata, memory_vault, monkeypatch):
    from incident_scraper.gui.settings_dialog import SettingsPage
    settings, tabs, _p = _incident(monkeypatch, tmp_appdata)
    view = tabs.settings_view
    assert isinstance(view, SettingsPage) and view is not tabs.settings_page
    assert settings.app_sections["Incident Reports"].isAncestorOf(view)


def test_incident_settings_tab_save_updates_app_tab(qapp, tmp_appdata, memory_vault, monkeypatch):
    settings, tabs, p = _incident(monkeypatch, tmp_appdata)
    keys = _keys(p)
    tabs.settings_view.workers_spin.setValue(7)
    tabs.settings_view.effort_spins["quality"].setValue(0.6)
    tabs.settings_view.save_button.click()
    assert tabs.settings_page.workers_spin.value() == 7
    assert tabs.settings_page.effort_spins["quality"].value() == pytest.approx(0.6)
    assert tabs.run_page.cfg["workers"] == 7
    assert json.loads(p.read_text())["workers"] == 7
    assert _keys(p) == keys


def test_incident_app_tab_save_updates_settings_tab(qapp, tmp_appdata, memory_vault, monkeypatch):
    settings, tabs, p = _incident(monkeypatch, tmp_appdata)
    tabs.settings_page.pseudo_check.setChecked(True)
    tabs.settings_page.save_button.click()
    assert tabs.settings_view.pseudo_check.isChecked()


def test_incident_two_views_no_stale_overwrite(qapp, tmp_appdata, memory_vault, monkeypatch):
    settings, tabs, p = _incident(monkeypatch, tmp_appdata)
    a, b = tabs.settings_page, tabs.settings_view
    b.workers_spin.setValue(9)
    b.save_button.click()                       # B saves X
    a.pseudo_check.setChecked(True)
    a.save_button.click()                       # A saves Y
    data = json.loads(p.read_text())
    assert data["workers"] == 9 and data["pseudonymize"] is True
    assert data["window_geometry"] == "AAA"     # a key neither view edits survives


def test_incident_reload_keeps_unsaved_edits_in_other_fields(qapp, tmp_appdata, memory_vault, monkeypatch):
    settings, tabs, p = _incident(monkeypatch, tmp_appdata)
    a, b = tabs.settings_page, tabs.settings_view
    a.open_last_check.setChecked(True)          # unsaved in A
    b.workers_spin.setValue(3)
    b.save_button.click()
    assert a.workers_spin.value() == 3
    assert a.open_last_check.isChecked()


# --- Weekly Time Ledger ------------------------------------------------------------

@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setattr(Path, "home", staticmethod(lambda: h))
    return h


def _wtr(home):
    from wtr.store import config
    config.save({"email_sender": "old@x.ca", "email_recipients": ["a@x.ca"],
                 "username": "keep-me", "email_schedule_recipients": ["s@x.ca"]})
    from reporting_suite.adapters import wtr as ad
    w, settings = _suite()
    inner = ad.mount(w, settings)
    return settings, inner, config.config_path()


def test_wtr_settings_section_holds_real_rules_and_email(qapp, tmp_appdata, memory_vault, home):
    from wtr.gui.email_panel import EmailPanel
    from wtr.gui.rules_panel import RulesPanel
    settings, inner, _p = _wtr(home)
    rules, email = inner.settings_rules, inner.settings_email
    assert isinstance(rules, RulesPanel) and rules is not inner.rules_panel
    assert isinstance(email, EmailPanel) and email is not inner.email_panel
    card = settings.app_sections["Weekly Time Ledger"]
    assert card.isAncestorOf(rules) and card.isAncestorOf(email)
    assert email.sender.text() == "old@x.ca"


def test_wtr_email_settings_tab_edit_updates_app_tab(qapp, tmp_appdata, memory_vault, home):
    settings, inner, p = _wtr(home)
    keys = _keys(p)
    inner.settings_email.sender.setText("new@x.ca")
    inner.settings_email.sender.editingFinished.emit()
    assert inner.email_panel.sender.text() == "new@x.ca"
    assert inner._config["email_sender"] == "new@x.ca"
    data = json.loads(p.read_text())
    assert data["email_sender"] == "new@x.ca"
    assert data["username"] == "keep-me" and data["email_schedule_recipients"] == ["s@x.ca"]
    assert _keys(p) == keys


def test_wtr_email_app_tab_edit_updates_settings_tab(qapp, tmp_appdata, memory_vault, home):
    settings, inner, p = _wtr(home)
    inner.email_panel.recipients.setPlainText("b@x.ca\nc@x.ca")
    assert inner.settings_email.recipient_list() == ["b@x.ca", "c@x.ca"]
    assert json.loads(p.read_text())["email_recipients"] == ["b@x.ca", "c@x.ca"]


def test_wtr_rules_sync_both_ways_and_save(qapp, tmp_appdata, memory_vault, home):
    settings, inner, p = _wtr(home)
    inner.settings_rules.spins["standard_hours"].setValue(8.0)
    assert inner.rules_panel.spins["standard_hours"].value() == 8.0
    assert inner.state.settings.standard_hours == 8.0
    inner.rules_panel.spins["red_threshold"].setValue(5.5)
    assert inner.settings_rules.spins["red_threshold"].value() == 5.5
    inner.settings_rules_save.click()
    data = json.loads(p.read_text())
    assert data["standard_hours"] == 8.0 and data["red_threshold"] == 5.5
    assert data["email_sender"] == "old@x.ca"


def test_wtr_two_views_no_stale_overwrite(qapp, tmp_appdata, memory_vault, home):
    """The tab's email save used to write the whole config loaded at start-up,
    which put back stale rules saved since; now it writes only email keys."""
    settings, inner, p = _wtr(home)
    inner.settings_rules.spins["standard_hours"].setValue(8.0)
    inner.settings_rules_save.click()                # B saves X
    inner.email_panel.subject.setText("Weekly")
    inner.email_panel.subject.editingFinished.emit()  # A saves Y
    data = json.loads(p.read_text())
    assert data["standard_hours"] == 8.0 and data["email_subject"] == "Weekly"


# --- Report Downloader --------------------------------------------------------------

def _downloader(tmp_appdata, **cfg):
    from report_downloader import config as cfg_mod
    cfg_mod.save(cfg_mod.Config(url="https://r.example", output_folder_momentum="M:/old", **cfg))
    from reporting_suite.adapters import downloader as ad
    w, settings = _suite()
    tabs = ad.mount(w, settings)
    return settings, tabs, cfg_mod.default_config_path()


def test_downloader_settings_section_is_the_real_folders_page(qapp, tmp_appdata, memory_vault):
    from report_downloader.qt.panel import FoldersPage
    settings, tabs, _p = _downloader(tmp_appdata)
    view = tabs.settings_view
    assert isinstance(view, FoldersPage) and view is not tabs.panel.folders_page
    assert settings.app_sections["Report Downloader"].isAncestorOf(view)
    assert view.output_momentum_edit.text() == "M:/old"


def test_downloader_settings_tab_save_updates_app_tab(qapp, tmp_appdata, memory_vault):
    settings, tabs, p = _downloader(tmp_appdata)
    keys = _keys(p)
    tabs.settings_view.output_momentum_edit.setText("M:/new")
    tabs.settings_view.save_button.click()
    assert tabs.panel.output_momentum_edit.text() == "M:/new"
    data = json.loads(p.read_text())
    assert data["output_folder_momentum"] == "M:/new" and data["url"] == "https://r.example"
    assert _keys(p) == keys


def test_downloader_app_tab_save_updates_settings_tab(qapp, tmp_appdata, memory_vault):
    settings, tabs, p = _downloader(tmp_appdata)
    tabs.panel.output_billing_edit.setText("B:/x")
    tabs.panel._save_config()                    # what Start does before a run
    assert tabs.settings_view.output_billing_edit.text() == "B:/x"
    assert json.loads(p.read_text())["output_folder_billing"] == "B:/x"


def test_downloader_read_failed_never_writes(qapp, tmp_appdata, memory_vault, monkeypatch):
    from report_downloader import config as cfg_mod
    settings, tabs, p = _downloader(tmp_appdata)
    before = p.read_bytes()
    monkeypatch.setattr(cfg_mod, "load", lambda path=None: cfg_mod.Config(read_failed=True))
    monkeypatch.setattr(cfg_mod, "save", lambda *a, **k: pytest.fail("must not write"))
    tabs.settings_view.output_momentum_edit.setText("M:/new")
    tabs.settings_view.save_button.click()
    assert "not saved" in tabs.settings_view.folder_status_label.text().lower()
    tabs.panel._save_config()
    assert p.read_bytes() == before


# --- Resource Matrix ------------------------------------------------------------------

def test_rmx_settings_section_shows_real_values_read_only(qapp, tmp_appdata, memory_vault, monkeypatch):
    from rmx.store import settings as st
    st.save(st.Settings(data_folder=str(tmp_appdata / "raw"), auto_refresh=False,
                        last_start="2026-09-01", last_end="2026-09-30"))
    import rmx.gui.main_window as mw
    monkeypatch.setattr(mw.MainWindow, "_maybe_auto_refresh", lambda self: None)
    from reporting_suite.adapters import rmx as ad
    w, settings = _suite()
    inner = ad.mount(w, settings)
    view = inner.settings_view
    assert settings.app_sections["Resource Matrix"].isAncestorOf(view)
    assert view.value("auto_refresh") == "Off"
    # Stored but never read by rmx (capacity uses a constant; the basis is the toggle).
    assert set(view.fields) == {"data_folder", "attribution", "auto_refresh", "last_window"}
    assert view.value("data_folder") == str(tmp_appdata / "raw")
    assert "2026-09-01" in view.value("last_window")
    from rmx.core.assemble import Period
    inner._remember_period(Period(date(2026, 10, 1), date(2026, 10, 15), "Oct"))
    assert "2026-10-01" in view.value("last_window")


# --- unsaved-change signals (review round) ------------------------------------------

def test_downloader_unsaved_changes_are_signalled(qapp, tmp_appdata, memory_vault):
    from report_downloader.qt.panel import UNSAVED_SETTINGS, UNSAVED_TAB
    settings, tabs, p = _downloader(tmp_appdata)
    view, tab = tabs.settings_view, tabs.panel.folders_page
    assert view.unsaved_label.text() == "" and tab.unsaved_label.text() == ""
    view.output_momentum_edit.setText("M:/edit")
    assert view.unsaved_label.text() == UNSAVED_SETTINGS
    view.save_button.click()
    assert view.unsaved_label.text() == "" and tab.unsaved_label.text() == ""
    tab.output_billing_edit.setText("B:/edit")
    assert tab.unsaved_label.text() == UNSAVED_TAB
    tabs.panel._save_config()
    assert tab.unsaved_label.text() == ""


def test_downloader_failed_save_keeps_unsaved_state(qapp, tmp_appdata, memory_vault, monkeypatch):
    from report_downloader import config as cfg_mod
    from report_downloader.qt.panel import UNSAVED_SETTINGS
    settings, tabs, p = _downloader(tmp_appdata)
    view = tabs.settings_view
    view.output_momentum_edit.setText("M:/new")

    def locked(*_a, **_k):
        raise OSError("locked")
    monkeypatch.setattr(cfg_mod, "save", locked)
    assert view.save() is False
    assert "locked" in view.folder_status_label.text()
    assert view.has_unsaved() and view.unsaved_label.text() == UNSAVED_SETTINGS
    monkeypatch.setattr(cfg_mod, "load", lambda path=None: cfg_mod.Config(read_failed=True))
    assert view.save() is False
    assert view.has_unsaved()


def test_downloader_tab_save_reports_read_failed(qapp, tmp_appdata, memory_vault, monkeypatch):
    from report_downloader import config as cfg_mod
    settings, tabs, p = _downloader(tmp_appdata)
    monkeypatch.setattr(cfg_mod, "load", lambda path=None: cfg_mod.Config(read_failed=True))
    tabs.panel.output_billing_edit.setText("B:/x")
    tabs.panel._save_config()
    assert tabs.panel.folder_status_label.text().startswith("Not saved")
    assert tabs.panel.folders_page.has_unsaved()


def test_wtr_rules_unsaved_status(qapp, tmp_appdata, memory_vault, home):
    from reporting_suite.adapters.wtr import RULES_SAVED, RULES_UNSAVED
    settings, inner, p = _wtr(home)
    status = inner.settings_rules_status
    inner.rules_panel.spins["standard_hours"].setValue(8.0)      # edit on the tab
    assert status.text() == RULES_UNSAVED
    inner.settings_rules_save.click()
    assert status.text() == RULES_SAVED
    inner.settings_rules.spins["red_threshold"].setValue(5.0)    # edit in Settings
    assert status.text() == RULES_UNSAVED
    inner.save_roster_button.click()                             # the tab's save writes rules too
    assert status.text() == RULES_SAVED


def test_wtr_settings_email_hint_does_not_point_at_hidden_button(qapp, tmp_appdata, memory_vault, home):
    from PySide6.QtWidgets import QLabel
    from wtr.gui.email_panel import TEST_HINT
    settings, inner, p = _wtr(home)
    texts = [lab.text() for lab in inner.settings_email.findChildren(QLabel)]
    assert TEST_HINT not in texts
    assert TEST_HINT in [lab.text() for lab in inner.email_panel.findChildren(QLabel)]
