"""The Manage clients dialog: confirmations, and the destructive-action gate.

1:1 Qt port of the Tk test_roster_dialog.py. Tk -> Qt mapping used throughout:
status_var.get() -> status_label.text(); status_label.cget("style") ==
"Error.TLabel"/"Ok.TLabel" -> status_kind == "error"/"ok"; d.winfo_exists()
-> not d.closed; the wraplength <Configure> test -> status_label.wordWrap().
"""
from __future__ import annotations

import pytest

from report_downloader import roster
from report_downloader.qt.roster_dialog import RosterDialog
from report_downloader.roster import ClientEntry, load_roster


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: path)
    roster.save_roster([ClientEntry("Acme"), ClientEntry("Beta")], path)
    return path


def dialog(*, answers=(), confirms=(), calls=None):
    """A dialog with the modal seams stubbed. Never opens a real modal."""
    replies = list(answers)
    yeses = list(confirms)

    def prompt(*a, **k):
        if calls is not None:
            calls.append(("prompt", a, k))
        return replies.pop(0) if replies else None

    def confirm(*a, **k):
        if calls is not None:
            calls.append(("confirm", a, k))
        return yeses.pop(0) if yeses else False

    return RosterDialog(prompt=prompt, confirm=confirm)


def test_add_appends_the_client_and_confirms(qapp, store):
    calls = []
    d = dialog(answers=["Meridian"], calls=calls)

    d.do_add()

    assert [e.name for e in d.entries] == ["Acme", "Beta", "Meridian"]
    assert d.status_label.text() == '✓ Added "Meridian"'
    assert calls[0][1][:2] == ("Add client", "Client name:")
    assert d.listbox.count() == 3


def test_add_rejects_a_duplicate_with_an_inline_error(qapp, store):
    d = dialog(answers=["ACME"])

    d.do_add()

    assert "already" in d.status_label.text()
    assert d.status_kind == "error"
    assert len(d.entries) == 2


def test_add_cancelled_changes_nothing(qapp, store):
    d = dialog(answers=[None])

    d.do_add()

    assert len(d.entries) == 2
    assert d.status_label.text() == ""


def test_rename_reports_both_names(qapp, store):
    calls = []
    d = dialog(answers=["Acme Global"], calls=calls)
    d.select("Acme")

    d.do_rename()

    assert d.status_label.text() == '✓ Renamed "Acme" → "Acme Global"'
    assert calls[0][1][:2] == ("Rename client", "New name:")
    assert calls[0][2]["initialvalue"] == "Acme"


def test_remove_asks_first_and_does_nothing_when_declined(qapp, store):
    calls = []
    d = dialog(confirms=[False], calls=calls)
    d.select("Acme")

    d.do_remove()

    assert [e.name for e in d.entries] == ["Acme", "Beta"]
    assert calls[0][1][:2] == ("Remove client", 'Remove "Acme" from the roster?')


def test_remove_drops_the_client_once_confirmed(qapp, store):
    d = dialog(confirms=[True])
    d.select("Acme")

    d.do_remove()

    assert [e.name for e in d.entries] == ["Beta"]
    assert d.status_label.text() == '✓ Removed "Acme"'


def test_an_action_with_nothing_selected_says_so(qapp, store):
    d = dialog()

    d.do_rename()
    assert d.status_label.text() == "Select a client to rename."
    d.do_remove()
    assert d.status_label.text() == "Select a client to remove."


def test_save_writes_the_roster_and_confirms_the_count(qapp, store):
    d = dialog(answers=["Meridian"])
    d.do_add()

    d.do_save()

    assert [e.name for e in load_roster(store)] == ["Acme", "Beta", "Meridian"]
    assert d.status_label.text() == "✓ Saved — 3 clients"
    assert d.status_kind == "ok"


def test_save_reports_a_write_failure_instead_of_a_silent_no_op(qapp, store, monkeypatch):
    d = dialog(answers=["Meridian"])
    d.do_add()

    def failing_save_roster(entries, path=None):
        raise PermissionError("clients.json.tmp123 is in use by another process")

    monkeypatch.setattr(roster, "save_roster", failing_save_roster)

    d.do_save()

    assert "not written" in d.status_label.text()
    assert d.status_kind == "error"
    assert d.dirty is True
    assert [e.name for e in load_roster(store)] == ["Acme", "Beta"]


def test_edits_are_not_written_until_save(qapp, store):
    d = dialog(answers=["Meridian"])

    d.do_add()

    assert [e.name for e in load_roster(store)] == ["Acme", "Beta"]


def test_a_stale_confirmation_never_sits_beneath_unsaved_edits(qapp, store):
    d = dialog(answers=["Meridian"])
    d.do_save()
    assert d.status_label.text().startswith("✓ Saved")

    d.do_add()

    assert not d.status_label.text().startswith("✓ Saved")


def test_closing_with_unsaved_edits_asks_before_discarding(qapp, store):
    calls = []
    d = dialog(answers=["Meridian"], confirms=[False], calls=calls)
    d.do_add()

    d.do_close()

    assert not d.closed          # declined, so the dialog stays open
    assert calls[-1][1][:2] == ("Discard changes", "You have unsaved changes. Discard them?")


def test_closing_with_no_edits_just_closes(qapp, store):
    d = dialog()

    d.do_close()

    assert d.closed


def test_escape_or_the_window_close_goes_through_the_same_gate(qapp, store):
    d = dialog(answers=["Meridian"], confirms=[False])
    d.do_add()
    d.reject()
    assert not d.closed


@pytest.fixture
def corrupt_store(tmp_path, monkeypatch):
    path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: path)
    path.write_text('{"clients": "not-a-list"}', encoding="utf-8")
    return path


def test_a_corrupt_roster_opens_empty_with_the_reason_shown(qapp, corrupt_store):
    d = dialog()

    assert d.entries == []
    assert corrupt_store.name in d.status_label.text()
    assert d.status_kind == "error"


def test_save_refuses_to_overwrite_an_unreadable_roster_file(qapp, corrupt_store):
    original = corrupt_store.read_text(encoding="utf-8")
    d = dialog(answers=["Meridian"])
    d.do_add()

    d.do_save()

    assert corrupt_store.read_text(encoding="utf-8") == original
    assert d.status_kind == "error"
    assert not d.status_label.text().startswith("✓ Saved")
    assert d.status_label.text().startswith("Save refused")
    assert corrupt_store.name in d.status_label.text()


def test_cancelling_an_edit_does_not_wipe_the_load_error_banner(qapp, corrupt_store):
    d = dialog(answers=[None])

    d.do_add()

    assert corrupt_store.name in d.status_label.text()
    assert d.status_kind == "error"


def test_the_status_label_wraps(qapp, store):
    d = dialog()
    assert d.status_label.wordWrap()


def test_buttons_keep_their_labels(qapp, store):
    d = dialog()
    assert d.windowTitle() == "Manage clients"
    assert [b.text() for b in d.action_buttons] == ["Add…", "Rename…", "Remove", "Save", "Close"]
