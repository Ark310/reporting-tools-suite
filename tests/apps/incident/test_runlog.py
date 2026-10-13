import logging
import re
from incident_scraper import runlog


def test_writes_lines_to_a_timestamped_file(tmp_path):
    handler = runlog.open_run_log(tmp_path, stamp="2026-07-27-105411")
    try:
        logging.getLogger("incident_scraper").info("[1/1] #7 T -> new")
    finally:
        runlog.close_run_log(handler)
    path = tmp_path / "logs" / "run-2026-07-27-105411.log"
    assert path.exists()
    text = path.read_text(encoding="utf-8")
    assert "[1/1] #7 T -> new" in text
    assert "INFO" in text


def test_handler_is_detached_after_close(tmp_path):
    handler = runlog.open_run_log(tmp_path, stamp="2026-07-27-105411")
    runlog.close_run_log(handler)
    assert handler not in logging.getLogger("incident_scraper").handlers


def test_returns_none_and_does_not_raise_when_the_path_is_unusable(tmp_path):
    (tmp_path / "logs").write_text("not a directory", encoding="utf-8")
    assert runlog.open_run_log(tmp_path, stamp="2026-07-27-105411") is None


def test_close_tolerates_none():
    runlog.close_run_log(None)          # must not raise


def test_stamp_format():
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{6}", runlog.stamp_now())
