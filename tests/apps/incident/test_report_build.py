from pathlib import Path
from incident_scraper.report_build import build_report

STORE = Path(__file__).parent / "fixtures" / "mini_store"

def test_build_report_writes_both(tmp_path):
    # copy the synthetic mini-store into tmp output dir
    import shutil
    out = tmp_path / "out"
    shutil.copytree(STORE, out)
    res = build_report(out, generated_at="2026-07-20 10:00", version="1.0.0", today="2026-07-20")
    assert Path(res["xlsx"]).exists()
    assert Path(res["html"]).exists()
    assert res["total"] == 2
    html = Path(res["html"]).read_text("utf-8")
    assert "INTERNAL ONLY" in html and "http" not in html

def test_build_report_pseudonymized(tmp_path):
    import shutil, json
    out = tmp_path / "out"
    shutil.copytree(STORE, out)
    res = build_report(out, generated_at="2026-07-20 10:00", pseudonymize=True, today="2026-07-20")
    html = Path(res["html"]).read_text("utf-8")
    assert "Sample Client A" not in html          # real client name replaced
    assert "Client-0" in html
    assert (out / "state" / "client_key.json").exists()
    # xlsx must also be scrubbed — including the title column, which embeds the
    # client name (e.g. "SAMPLE-1 - Sample Client A - ...")
    from openpyxl import load_workbook
    wb = load_workbook(res["xlsx"])
    raw = wb["Raw Incidents"]
    cells = " ".join(str(c.value) for row in raw.iter_rows() for c in row if c.value)
    assert "Sample Client A" not in cells and "Sample Client B" not in cells
    assert "Client-0" in cells

def test_pseudonymize_scrubs_change_log_in_both_outputs(tmp_path):
    import json
    from openpyxl import load_workbook
    out = tmp_path / "out"
    (out / "data").mkdir(parents=True)
    (out / "state").mkdir(parents=True)
    (out / "data" / "incident_1.json").write_text(json.dumps({
        "incident_id": "1", "client_name": "Sample Client A", "status": "Closed",
        "title": "T - Sample Client A - x", "created_date": "2026-01-01",
        "fault_details": []}), encoding="utf-8")
    # a change-log row whose diff values embed the real client name
    (out / "state" / "change_log.jsonl").write_text(json.dumps({
        "incident_id": "1", "field": "title", "old": "T - Sample Client A - x",
        "new": "T2 - Sample Client A - y", "detected_at": "2026-01-02"}) + "\n",
        encoding="utf-8")
    res = build_report(out, generated_at="2026-07-20 10:00", pseudonymize=True, today="2026-07-20")
    html = Path(res["html"]).read_text("utf-8")
    wb = load_workbook(res["xlsx"])
    changelog = " ".join(str(c.value) for row in wb["Change Log"].iter_rows()
                         for c in row if c.value)
    assert "Sample Client A" not in html
    assert "Sample Client A" not in changelog
    assert "Client-001" in changelog

def test_build_report_replaces_stale_outputs(tmp_path):
    import shutil
    out = tmp_path / "out"
    shutil.copytree(STORE, out)
    (out / "incidents.xlsx").write_text("STALE", encoding="utf-8")
    (out / "report.html").write_text("STALE", encoding="utf-8")
    res = build_report(out, generated_at="2026-07-20 10:00", today="2026-07-20")
    assert "STALE" not in Path(res["html"]).read_text("utf-8")
    assert Path(res["xlsx"]).stat().st_size > 100     # real workbook, not the stub


import json
import pytest


def _store(tmp_path, *dates):
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    for i, d in enumerate(dates, start=1):
        (data / f"incident_{i}.json").write_text(json.dumps({
            "incident_id": str(i), "title": f"T{i}", "status": "Closed",
            "created_date": d, "description": "d", "fault_details": [],
            "first_seen": "2026-07-27"}), encoding="utf-8")
    return tmp_path


def test_friendly_stamp_formats_date_and_time():
    from incident_scraper.report.brand import friendly_stamp
    assert friendly_stamp("2026-07-27T10:54:11") == "Mon 27 Jul 2026, 10:54 AM"
    assert friendly_stamp("2026-07-27T09:05:00") == "Mon 27 Jul 2026, 9:05 AM"
    assert friendly_stamp("2026-07-27T13:00:00") == "Mon 27 Jul 2026, 1:00 PM"
    assert friendly_stamp("not-a-date") == "not-a-date"


def test_build_report_writes_a_manifest(tmp_path):
    from incident_scraper.report_build import build_report
    out = _store(tmp_path, "2026-07-22", "2026-08-01")
    res = build_report(out, generated_at="2026-07-27T10:54:11", version="1.1.0")
    manifest = json.loads((out / "last_report.json").read_text(encoding="utf-8"))
    assert manifest["generated_at"] == "2026-07-27T10:54:11"
    assert manifest["records"] == 2
    assert manifest["scope"] == "all"
    assert manifest["scope_label"] == "All time"
    assert manifest["version"] == "1.1.0"
    assert manifest["html"].endswith("report.html")
    assert manifest["xlsx"].endswith("incidents.xlsx")
    assert res["scope_label"] == "All time"


def test_scope_narrows_both_artifacts(tmp_path):
    from openpyxl import load_workbook
    from incident_scraper.report_build import build_report
    out = _store(tmp_path, "2026-07-22", "2026-08-01")
    res = build_report(out, generated_at="2026-07-27T10:54:11", scope="2026-07")
    assert res["total"] == 1
    assert res["scope_label"] == "July 2026"
    ws = load_workbook(out / "incidents.xlsx")["Raw Incidents"]
    ids = [ws.cell(row=r, column=1).value for r in range(2, ws.max_row + 1)]
    assert ids == ["1"]
    html = (out / "report.html").read_text(encoding="utf-8")
    assert "July 2026" in html
    assert "T2" not in html            # the August incident must not appear anywhere


def test_empty_scope_is_refused_and_leaves_the_previous_report_intact(tmp_path):
    from incident_scraper.report_build import build_report, EmptyScopeError
    out = _store(tmp_path, "2026-07-22")
    build_report(out, generated_at="2026-07-27T10:54:11")
    before = {name: (out / name).read_bytes()
              for name in ("report.html", "incidents.xlsx", "last_report.json")}
    with pytest.raises(EmptyScopeError) as exc:
        build_report(out, generated_at="2026-07-27T11:00:00", scope="2020-01")
    assert "January 2020" in str(exc.value)
    for name, data in before.items():
        assert (out / name).read_bytes() == data, name


def test_report_header_shows_date_and_time(tmp_path):
    from incident_scraper.report_build import build_report
    out = _store(tmp_path, "2026-07-22")
    build_report(out, generated_at="2026-07-27T10:54:11")
    assert "Mon 27 Jul 2026, 10:54 AM" in (out / "report.html").read_text(encoding="utf-8")


def test_empty_scope_message_is_console_safe(tmp_path):
    """The CLI prints this via print(); a non-ASCII character raises
    UnicodeEncodeError under a legacy console code page (e.g. cp437), turning a
    clean 'Error: ...' + exit 2 into a traceback + exit 1."""
    from incident_scraper.report_build import build_report, EmptyScopeError
    out = _store(tmp_path, "2026-07-22")
    with pytest.raises(EmptyScopeError) as exc:
        build_report(out, generated_at="2026-07-27T10:54:11", scope="2015-01")
    str(exc.value).encode("cp437")     # raises UnicodeEncodeError if not console-safe


def _change_log(out, rows):
    state = out / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "change_log.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_scope_narrows_the_change_log_too(tmp_path):
    """The change log must be filtered by the same scope as the records, or a
    scoped report would show changes for incidents it does not contain."""
    from openpyxl import load_workbook
    from incident_scraper.report_build import build_report
    out = _store(tmp_path, "2026-07-22", "2026-08-01")     # incident 1 July, 2 August
    _change_log(out, [
        {"incident_id": "1", "field": "status", "old": "New", "new": "Closed",
         "detected_at": "2026-07-27"},
        {"incident_id": "2", "field": "status", "old": "New", "new": "Review",
         "detected_at": "2026-07-27"},
    ])
    build_report(out, generated_at="2026-07-27T10:54:11", scope="2026-07")
    ws = load_workbook(out / "incidents.xlsx")["Change Log"]
    ids = [ws.cell(row=r, column=1).value for r in range(2, ws.max_row + 1)]
    assert ids == ["1"], ids           # incident 2's change row must be filtered out


def test_a_failed_write_leaves_the_previous_artifacts_intact(tmp_path, monkeypatch):
    """v1.0.1 deleted both artifacts before writing either, so a mid-build failure
    destroyed the good report. Building to temp files and swapping means a failed
    write leaves the previous report untouched."""
    import incident_scraper.report_build as rb
    out = _store(tmp_path, "2026-07-22")
    rb.build_report(out, generated_at="2026-07-27T10:54:11")
    before = {n: (out / n).read_bytes() for n in ("report.html", "incidents.xlsx")}

    def boom(path, ctx):
        raise OSError("disk full")

    monkeypatch.setattr(rb, "write_html", boom)
    with pytest.raises(OSError):
        rb.build_report(out, generated_at="2026-07-27T11:00:00")
    for name, data in before.items():
        assert (out / name).read_bytes() == data, name
    assert not list(out.glob("*.tmp"))          # no temp files left behind
