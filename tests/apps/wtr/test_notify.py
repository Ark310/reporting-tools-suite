"""wtr/notify — Outlook email. (The weekly Task Scheduler job and its tests were
removed with the scheduler, suite spec 11.3.)

**No test in this file sends an email.** The module takes an injected seam
(`dispatcher`); the real COM code path is never reached from the suite.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from wtr.notify.outlook import (
    OutlookUnavailable, default_body, default_subject, send_report,
)


def _recorder(into: list):
    def dispatcher(message):
        into.append(dict(message))
    return dispatcher


def _files(tmp_path) -> list[Path]:
    xlsx = tmp_path / "report.xlsx"
    pdf = tmp_path / "report.pdf"
    xlsx.write_bytes(b"xlsx")
    pdf.write_bytes(b"%PDF-1.4")
    return [xlsx, pdf]


# --- outlook --------------------------------------------------------------

def test_both_attachments_and_every_recipient_reach_the_message(tmp_path):
    sent: list = []
    send_report(to=["a@x.com", "b@x.com"], subject="S", body="B",
                attachments=_files(tmp_path), dispatcher=_recorder(sent))
    assert sent[0]["To"] == "a@x.com; b@x.com"
    assert sorted(Path(p).suffix for p in sent[0]["attachments"]) == [".pdf", ".xlsx"]


def test_blank_recipients_are_dropped_and_whitespace_trimmed():
    sent: list = []
    send_report(to=["  a@x.com  ", "", "   "], subject="S", body="B",
                attachments=[], dispatcher=_recorder(sent))
    assert sent[0]["To"] == "a@x.com"


def test_no_recipients_refuses_rather_than_sending_to_nobody():
    """Sending to nobody looks like success and the report never arrives."""
    with pytest.raises(ValueError, match="recipient"):
        send_report(to=[], subject="S", body="B", attachments=[],
                    dispatcher=_recorder([]))


def test_only_blank_recipients_also_refuses():
    with pytest.raises(ValueError, match="recipient"):
        send_report(to=["", "  "], subject="S", body="B", attachments=[],
                    dispatcher=_recorder([]))


def test_an_empty_subject_refuses():
    """A blank-subject mail from an automated sender is the shape of spam."""
    with pytest.raises(ValueError, match="subject"):
        send_report(to=["a@x.com"], subject="   ", body="B", attachments=[],
                    dispatcher=_recorder([]))


def test_a_missing_attachment_refuses_before_dispatching(tmp_path):
    """Mailing a manager an email that claims a report is attached, with nothing
    attached, is worse than not mailing at all."""
    sent: list = []
    with pytest.raises(FileNotFoundError):
        send_report(to=["a@x.com"], subject="S", body="B",
                    attachments=[tmp_path / "nope.xlsx"],
                    dispatcher=_recorder(sent))
    assert sent == [], "nothing may be dispatched once validation fails"


def test_a_dispatcher_failure_surfaces_as_outlook_unavailable():
    def boom(_message):
        raise OutlookUnavailable("Outlook could not be started")

    with pytest.raises(OutlookUnavailable, match="Outlook"):
        send_report(to=["a@x.com"], subject="S", body="B", attachments=[],
                    dispatcher=boom)


def test_the_sender_is_only_set_when_asked_for():
    sent: list = []
    send_report(to=["a@x.com"], subject="S", body="B", attachments=[],
                dispatcher=_recorder(sent))
    assert "SentOnBehalfOfName" not in sent[0]

    sent.clear()
    send_report(to=["a@x.com"], subject="S", body="B", attachments=[],
                sender="user@contoso.example", dispatcher=_recorder(sent))
    assert sent[0]["SentOnBehalfOfName"] == "user@contoso.example"


def test_the_body_summarises_the_week_and_names_the_flagged_count():
    """A reader who sees 22 items flagged knows to open the workbook rather than
    assuming the numbers are clean."""
    body = default_body(week="07-27 to 08-01", members=50, billable=506.71,
                        nonbillable=790.36, deviations=22)
    assert "07-27 to 08-01" in body
    assert "50" in body
    assert "506.71" in body and "790.36" in body
    assert "39.1%" in body
    assert "22" in body


def test_the_body_never_contains_a_credential():
    """This text lands in Sent Items and can be forwarded on."""
    body = default_body(week="w", members=1, billable=1.0, nonbillable=1.0,
                        deviations=0)
    lowered = body.lower()
    assert "password" not in lowered
    assert "dummy-pass" not in lowered
    assert "keyring" not in lowered


def test_the_subject_names_the_week():
    assert "07-27 to 08-01" in default_subject("07-27 to 08-01", "0.0.2")


# --- Outlook's attachment path limit --------------------------------------

def _deep_file(tmp_path, name="Contoso Time Ledger 08-03 to 08-08.xlsx"):
    """A file whose absolute path exceeds Outlook's limit, as a real deep
    output_root plus a long month/week folder pair does."""
    from wtr.notify.outlook import ATTACHMENT_PATH_LIMIT

    deep = tmp_path
    while len(str(deep / name)) <= ATTACHMENT_PATH_LIMIT + 20:
        deep = deep / "a-folder-name-of-realistic-length"
    deep.mkdir(parents=True, exist_ok=True)
    target = deep / name
    target.write_bytes(b"xlsx")
    return target


def test_an_over_long_attachment_path_is_staged_short_before_attaching(tmp_path):
    """Outlook's Attachments.Add refuses paths beyond ~256 characters and calls it
    "Path does not exist. Verify the path is correct." Measured: 272 chars failed
    and 52 succeeded for the same file, and a real weekly run hit exactly this.
    """
    from wtr.notify.outlook import ATTACHMENT_PATH_LIMIT, send_report

    deep = _deep_file(tmp_path)
    assert len(str(deep)) > ATTACHMENT_PATH_LIMIT, "the fixture must be long enough"

    sent: list = []
    send_report(to=["a@x.com"], subject="S", body="B", attachments=[deep],
                dispatcher=_recorder(sent))

    attached = Path(sent[0]["attachments"][0])
    assert len(str(attached)) <= ATTACHMENT_PATH_LIMIT, "still too long for Outlook"
    assert attached.name == deep.name, "the recipient must see the real filename"


def test_a_short_attachment_path_is_passed_through_untouched(tmp_path):
    """No copying when there is no problem to solve."""
    from wtr.notify.outlook import send_report

    xlsx = tmp_path / "report.xlsx"
    xlsx.write_bytes(b"xlsx")
    sent: list = []
    send_report(to=["a@x.com"], subject="S", body="B", attachments=[xlsx],
                dispatcher=_recorder(sent))

    assert sent[0]["attachments"][0] == str(xlsx.resolve())


def test_the_original_report_is_left_where_the_user_put_it(tmp_path):
    """Staging copies; it must never move the user's own output."""
    from wtr.notify.outlook import send_report

    deep = _deep_file(tmp_path)
    send_report(to=["a@x.com"], subject="S", body="B", attachments=[deep],
                dispatcher=_recorder([]))

    assert deep.is_file(), "the user's report was moved instead of copied"


def test_the_staged_copy_is_cleaned_up_even_when_the_send_fails(tmp_path):
    """A failed weekly send must not leave report copies accumulating in temp."""
    from wtr.notify.outlook import OutlookUnavailable, send_report

    deep = _deep_file(tmp_path)
    captured: list = []

    def failing(message):
        captured.append(Path(message["attachments"][0]))
        raise OutlookUnavailable("Outlook is not running")

    with pytest.raises(OutlookUnavailable):
        send_report(to=["a@x.com"], subject="S", body="B", attachments=[deep],
                    dispatcher=failing)

    assert not captured[0].parent.exists(), "the staging directory outlived the send"
