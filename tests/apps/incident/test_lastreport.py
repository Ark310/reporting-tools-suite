import json
from incident_scraper.gui.lastreport import read_last_report


def _report_files(tmp_path):
    (tmp_path / "report.html").write_text("<html></html>", encoding="utf-8")
    (tmp_path / "incidents.xlsx").write_bytes(b"x")


def _manifest(tmp_path, **kw):
    payload = {"generated_at": "2026-07-27T10:54:11", "scope": "all",
               "scope_label": "All time", "records": 344, "version": "1.1.0",
               "html": str(tmp_path / "report.html"),
               "xlsx": str(tmp_path / "incidents.xlsx")}
    payload.update(kw)
    (tmp_path / "last_report.json").write_text(json.dumps(payload), encoding="utf-8")


def test_none_when_no_report_exists(tmp_path):
    assert read_last_report(tmp_path) is None


def test_none_when_only_a_manifest_exists_without_its_files(tmp_path):
    _manifest(tmp_path)
    assert read_last_report(tmp_path) is None


def test_reads_the_manifest(tmp_path):
    _report_files(tmp_path)
    _manifest(tmp_path)
    info = read_last_report(tmp_path)
    assert info["label"] == "Mon 27 Jul 2026, 10:54 AM"
    assert info["generated_at"] == "2026-07-27T10:54:11"
    assert info["records"] == 344
    assert info["scope_label"] == "All time"
    assert info["version"] == "1.1.0"
    assert info["html"].endswith("report.html")
    assert info["xlsx"].endswith("incidents.xlsx")
    assert info["dir"] == str(tmp_path)


def test_scope_label_survives_a_scoped_build(tmp_path):
    _report_files(tmp_path)
    _manifest(tmp_path, scope="2026-07", scope_label="July 2026", records=42)
    info = read_last_report(tmp_path)
    assert info["scope_label"] == "July 2026"
    assert info["records"] == 42


def test_falls_back_to_file_mtime_when_the_manifest_is_missing(tmp_path):
    _report_files(tmp_path)
    info = read_last_report(tmp_path)
    assert info is not None
    assert info["records"] is None
    assert info["version"] is None
    assert info["scope_label"] == "All time"
    assert info["label"]                       # a formatted timestamp, not empty


def test_falls_back_when_the_manifest_is_corrupt(tmp_path):
    _report_files(tmp_path)
    (tmp_path / "last_report.json").write_text("{not json", encoding="utf-8")
    info = read_last_report(tmp_path)
    assert info is not None
    assert info["records"] is None


def test_falls_back_when_the_manifest_is_json_but_not_an_object(tmp_path):
    _report_files(tmp_path)
    (tmp_path / "last_report.json").write_text("[1, 2, 3]", encoding="utf-8")
    info = read_last_report(tmp_path)
    assert info is not None
    assert info["records"] is None


def test_reports_only_the_files_that_exist(tmp_path):
    (tmp_path / "report.html").write_text("<html></html>", encoding="utf-8")
    info = read_last_report(tmp_path)
    assert info["html"].endswith("report.html")
    assert info["xlsx"] == ""


def test_tolerates_a_missing_output_directory(tmp_path):
    assert read_last_report(tmp_path / "nope") is None


def test_returned_paths_are_absolute(tmp_path, monkeypatch):
    """The GUI passes these to os.startfile, which resolves relative paths against
    the process CWD - wrong for a packaged exe launched from a shortcut. Pin absolute."""
    import os
    from pathlib import Path
    _report_files(tmp_path)
    monkeypatch.chdir(tmp_path)               # make a relative arg meaningful
    info = read_last_report(".")              # deliberately relative
    assert Path(info["html"]).is_absolute(), info["html"]
    assert Path(info["xlsx"]).is_absolute(), info["xlsx"]
    assert Path(info["dir"]).is_absolute(), info["dir"]
    assert os.path.exists(info["html"])       # and it actually points at the file
