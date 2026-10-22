"""home_summary.json: read never raises or writes; update merges atomically."""
from __future__ import annotations

import json

from reporting_suite.shell import home_summary


def test_path_is_under_appdata(tmp_appdata):
    assert home_summary.path() == tmp_appdata / "Contoso Reporting Suite" / "home_summary.json"


def test_read_missing_does_not_write(tmp_appdata):
    assert home_summary.read() == {}
    assert not home_summary.path().exists()


def test_read_corrupt_is_empty(tmp_appdata):
    p = home_summary.path()
    p.parent.mkdir(parents=True)
    p.write_text("{nope")
    assert home_summary.read() == {}
    p.write_text("[1]")
    assert home_summary.read() == {}
    assert p.read_text() == "[1]"


def test_update_merges_and_leaves_no_temp(tmp_appdata):
    home_summary.update("rmx", last_pdf="a.pdf")
    home_summary.update("rmx", when="t")
    home_summary.update("wtr", last_xlsx="b.xlsx")
    assert home_summary.read() == {"rmx": {"last_pdf": "a.pdf", "when": "t"},
                                   "wtr": {"last_xlsx": "b.xlsx"}}
    assert [f.name for f in home_summary.path().parent.iterdir()] == ["home_summary.json"]
    json.loads(home_summary.path().read_text())


def test_update_never_raises(tmp_appdata, monkeypatch):
    import os

    def locked(*a):
        raise OSError("locked")
    monkeypatch.setattr(os, "replace", locked)
    home_summary.update("rmx", last_pdf="a.pdf")
    assert home_summary.read() == {}


def test_concurrent_updates_both_survive(tmp_appdata):
    import threading
    errors = []

    def run(app):
        for i in range(25):
            home_summary.update(app, n=i)
    ts = [threading.Thread(target=run, args=(a,)) for a in ("rmx", "wtr")]
    [t.start() for t in ts]
    [t.join() for t in ts]
    data = home_summary.read()
    assert data["rmx"]["n"] == 24 and data["wtr"]["n"] == 24
    assert [f.name for f in home_summary.path().parent.iterdir()] == ["home_summary.json"]
    assert not errors
