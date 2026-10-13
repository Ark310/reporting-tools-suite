"""The client checklist: selection is the roster's `included` flag, saved.

1:1 Qt port of the Tk test_client_list.py. Tk -> Qt mapping used throughout:
count_var.get() -> count_label.text(); error_var.get() -> error_label.text();
winfo_manager() == "pack" -> not error_label.isHidden(); widget._vars[i].set(x)
-> widget._checks[i].setChecked(x); button["state"] -> button.isEnabled();
button.invoke() -> button.click().
"""
from __future__ import annotations

import pytest

from report_downloader import roster
from report_downloader.qt.client_list import ClientList
from report_downloader.roster import ClientEntry, load_roster


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Point the roster at a temp file so tests never touch the real one."""
    path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: path)
    return path


def test_the_checklist_lists_every_roster_client(qapp, store):
    roster.save_roster([ClientEntry("Acme"), ClientEntry("Beta")], store)
    widget = ClientList(on_manage=lambda: None)
    assert [e.name for e in widget.entries] == ["Acme", "Beta"]
    assert [c.text() for c in widget._checks] == ["Acme", "Beta"]


def test_selected_names_returns_only_the_ticked_clients(qapp, store):
    roster.save_roster([ClientEntry("Acme", True), ClientEntry("Beta", False)], store)
    widget = ClientList(on_manage=lambda: None)
    assert widget.selected_names() == ["Acme"]
    assert widget.checked() == ["Acme"]


def test_toggling_a_client_saves_immediately(qapp, store):
    roster.save_roster([ClientEntry("Acme", True)], store)
    widget = ClientList(on_manage=lambda: None)

    widget.set_all(False)

    assert load_roster(store)[0].included is False


def test_select_all_ticks_every_client(qapp, store):
    roster.save_roster([ClientEntry("Acme", False), ClientEntry("Beta", False)], store)
    widget = ClientList(on_manage=lambda: None)

    widget.select_all_button.click()

    assert widget.selected_names() == ["Acme", "Beta"]
    widget.select_none_button.click()
    assert widget.selected_names() == []


def test_the_count_reports_selected_out_of_total(qapp, store):
    roster.save_roster([ClientEntry("Acme", True), ClientEntry("Beta", False)], store)
    widget = ClientList(on_manage=lambda: None)
    assert widget.count_label.text() == "1 of 2 selected"


def test_reload_picks_up_a_roster_changed_underneath_it(qapp, store):
    roster.save_roster([ClientEntry("Acme")], store)
    widget = ClientList(on_manage=lambda: None)

    roster.save_roster([ClientEntry("Acme"), ClientEntry("Zulu")], store)
    widget.reload()

    assert [e.name for e in widget.entries] == ["Acme", "Zulu"]
    assert [c.text() for c in widget._checks] == ["Acme", "Zulu"]


def test_manage_button_invokes_the_callback(qapp, store):
    roster.save_roster([ClientEntry("Acme")], store)
    calls = []
    widget = ClientList(on_manage=lambda: calls.append(1))

    widget.manage_button.click()

    assert calls == [1]


def test_a_corrupt_roster_leaves_an_empty_but_explained_checklist(qapp, store):
    store.write_text('{"clients": "not-a-list"}', encoding="utf-8")

    widget = ClientList(on_manage=lambda: None)

    assert widget.entries == []
    assert store.name in widget.error_label.text()


def test_reload_clears_the_error_banner_once_the_roster_is_fixed(qapp, store):
    store.write_text('{"clients": "not-a-list"}', encoding="utf-8")
    widget = ClientList(on_manage=lambda: None)
    assert widget.error_label.text() != ""
    assert not widget.error_label.isHidden()

    roster.save_roster([ClientEntry("Acme")], store)
    widget.reload()

    assert [e.name for e in widget.entries] == ["Acme"]
    assert widget.error_label.text() == ""
    assert widget.error_label.isHidden()


def test_a_single_checkbox_toggle_saves_immediately_and_only_once(qapp, store, monkeypatch):
    roster.save_roster(
        [ClientEntry("Acme", False), ClientEntry("Beta", False)], store)
    widget = ClientList(on_manage=lambda: None)

    save_calls = []
    real_save_roster = roster.save_roster

    def counting_save_roster(entries, path=None):
        save_calls.append(1)
        return real_save_roster(entries, path)

    monkeypatch.setattr(roster, "save_roster", counting_save_roster)

    widget._checks[0].setChecked(True)

    assert save_calls == [1]
    assert load_roster(store)[0].included is True
    assert widget.count_label.text() == "1 of 2 selected"


def test_set_all_does_not_touch_a_corrupt_roster_file(qapp, store):
    corrupt = '{"clients": [{"name": "Fabrikam"}, {"name": "Northwind"},]}'
    store.write_text(corrupt, encoding="utf-8")
    widget = ClientList(on_manage=lambda: None)

    widget.set_all(True)
    widget.set_all(False)

    assert store.read_text(encoding="utf-8") == corrupt


def test_bulk_buttons_are_disabled_over_a_corrupt_roster_and_reenabled_after_fix(qapp, store):
    store.write_text('{"clients": "not-a-list"}', encoding="utf-8")
    widget = ClientList(on_manage=lambda: None)

    assert not widget.select_all_button.isEnabled()
    assert not widget.select_none_button.isEnabled()

    roster.save_roster([ClientEntry("Acme")], store)
    widget.reload()

    assert widget.select_all_button.isEnabled()
    assert widget.select_none_button.isEnabled()


def test_a_save_failure_is_reported_in_the_error_banner(qapp, store, monkeypatch):
    roster.save_roster([ClientEntry("Acme", False)], store)
    widget = ClientList(on_manage=lambda: None)

    def failing_save_roster(entries, path=None):
        raise PermissionError("clients.json.tmp123 is in use by another process")

    monkeypatch.setattr(roster, "save_roster", failing_save_roster)

    widget.set_all(True)

    assert "not written" in widget.error_label.text()
    assert widget.error_label.text().startswith("Could not save — your change was not written: ")
    assert not widget.error_label.isHidden()
    assert load_roster(store)[0].included is False


def test_set_all_writes_the_roster_exactly_once(qapp, store, monkeypatch):
    roster.save_roster(
        [ClientEntry("Acme", False), ClientEntry("Beta", False)], store)
    widget = ClientList(on_manage=lambda: None)

    save_calls = []
    real_save_roster = roster.save_roster

    def counting_save_roster(entries, path=None):
        save_calls.append(1)
        return real_save_roster(entries, path)

    monkeypatch.setattr(roster, "save_roster", counting_save_roster)

    widget.set_all(True)

    assert save_calls == [1]


def test_buttons_keep_their_labels(qapp, store):
    roster.save_roster([ClientEntry("Acme")], store)
    widget = ClientList(on_manage=lambda: None)
    assert widget.title() == "Clients"
    assert (widget.select_all_button.text(), widget.select_none_button.text(),
            widget.manage_button.text()) == ("Select all", "Select none", "Manage clients…")
