import logging
from incident_scraper.gui import worker

def test_log_bridge_forwards_records():
    seen = []
    handler = worker.install_log_bridge(seen.append)
    try:
        logging.getLogger("incident_scraper").warning("hello %s", "world")
        assert any("hello world" in m for m in seen)
    finally:
        logging.getLogger("incident_scraper").removeHandler(handler)


def test_log_bridge_lines_carry_a_clock_time():
    """Spec 7.1's sample live-log line starts with a time, and the persisted run log
    already has one. Without this the GUI pane was the only surface without it."""
    import re
    seen = []
    handler = worker.install_log_bridge(seen.append)
    try:
        logging.getLogger("incident_scraper").info("[1/1] #7 Backup job failure -> new")
    finally:
        logging.getLogger("incident_scraper").removeHandler(handler)
    assert seen, "nothing was bridged"
    assert re.match(r"^\d{2}:\d{2}:\d{2} INFO ", seen[-1]), seen[-1]
    # the outcome marker must survive the new prefix - it drives the log colouring
    from incident_scraper.gui.main_window import _colour_for
    assert _colour_for(seen[-1]) == "#1f7a4d"

def test_worker_report_only_skips_scrape(monkeypatch, tmp_path):
    import incident_scraper.gui.worker as w
    calls = {"scrape": 0, "report": 0}
    def no_scrape(*a, **k):
        calls["scrape"] += 1
        raise AssertionError("scrape must not run when do_scrape=False")
    def fake_report(*a, **k):
        calls["report"] += 1
        return {"xlsx": "x", "html": "h", "total": 0}
    monkeypatch.setattr(w, "scrape", no_scrape)
    monkeypatch.setattr(w, "build_report", fake_report)
    wk = w.ReportWorker(output_dir=str(tmp_path), do_scrape=False, do_report=True)
    wk.run()   # emits finished with no connected slots -> harmless no-op
    assert calls == {"scrape": 0, "report": 1}

def test_worker_constructs_without_qapp(tmp_path):
    # ReportWorker is a QObject but must be importable/constructible for wiring.
    w = worker.ReportWorker(output_dir=str(tmp_path), run_date="2026-07-20",
                            workers=2, do_report=True, pseudonymize=False)
    assert w.output_dir == str(tmp_path) and w.do_report is True

def test_worker_forwards_weights(monkeypatch, tmp_path):
    import incident_scraper.gui.worker as w
    seen = {}
    monkeypatch.setattr(w, "build_report", lambda *a, **k: seen.update(k) or
                        {"xlsx": "x", "html": "h", "total": 0})
    wk = w.ReportWorker(output_dir=str(tmp_path), do_scrape=False, do_report=True,
                        weights={"quality": 0.9}, reason_weights={"X": 2.0},
                        sentiment_weights={"resolution": 0.8})
    wk.run()
    assert seen["weights"] == {"quality": 0.9}
    assert seen["reason_weights"] == {"X": 2.0}
    assert seen["sentiment_weights"] == {"resolution": 0.8}

def test_progress_signal_carries_stats(tmp_path):
    from incident_scraper.gui.worker import ReportWorker
    w = ReportWorker(output_dir=str(tmp_path), do_scrape=False, do_report=False)
    got = []
    w.progress.connect(lambda d, t, st: got.append((d, t, st)))
    w.progress.emit(3, 10, {"new": 1, "updated": 2, "unchanged": 0, "failed": 0})
    assert got == [(3, 10, {"new": 1, "updated": 2, "unchanged": 0, "failed": 0})]

def test_generated_at_is_stamped_when_the_report_is_built_not_at_construction(monkeypatch, tmp_path):
    """__init__ runs when the user clicks Run; run() finishes after a scrape that can
    take minutes. Stamping at construction would date the report to the click."""
    import incident_scraper.gui.worker as w
    seen = {}
    monkeypatch.setattr(w, "build_report",
                        lambda *a, **k: seen.update(k) or {"xlsx": "x", "html": "h", "total": 0})
    wk = w.ReportWorker(output_dir=str(tmp_path), do_scrape=False, do_report=True,
                        scope="2026-07")
    assert wk.generated_at is None          # not resolved at construction
    wk.run()
    assert seen["generated_at"] is not None  # resolved at build time
    assert seen["scope"] == "2026-07"        # scope forwarding, previously uncovered

def test_generated_at_is_resolved_after_the_scrape_not_at_the_top_of_run(monkeypatch, tmp_path):
    """Stronger than the test above: that one only pins run() vs. __init__, so
    hoisting the default to the TOP of run() still passes it. But the top of run()
    is before the scrape, which over 344 incidents is the same defect - a report
    stamped with when the run started, not when it was built. A fake clock that only
    advances inside the scrape pins the resolution to after the scrape completes."""
    import incident_scraper.gui.worker as w
    from datetime import datetime as real_datetime

    started = real_datetime(2026, 7, 27, 10, 0, 0)
    finished = real_datetime(2026, 7, 27, 10, 47, 30)   # a 47-minute scrape
    clock = {"now": started}

    class FakeDatetime:
        @staticmethod
        def now():
            return clock["now"]

    async def fake_scrape(*a, **k):
        clock["now"] = finished
        return {"new": 0, "updated": 0, "unchanged": 0, "failed": 0}

    seen = {}
    monkeypatch.setattr(w, "datetime", FakeDatetime)
    monkeypatch.setattr(w, "scrape", fake_scrape)
    monkeypatch.setattr(w, "build_report",
                        lambda *a, **k: seen.update(k) or {"xlsx": "x", "html": "h", "total": 0})
    wk = w.ReportWorker(output_dir=str(tmp_path), do_scrape=True, do_report=True)
    wk.run()
    assert seen.get("generated_at") == finished.isoformat(timespec="seconds"), (
        "generated_at was resolved before the scrape finished; got "
        f"{seen.get('generated_at')!r}, expected {finished.isoformat(timespec='seconds')!r}")


def test_an_explicit_generated_at_still_wins(monkeypatch, tmp_path):
    import incident_scraper.gui.worker as w
    seen = {}
    monkeypatch.setattr(w, "build_report",
                        lambda *a, **k: seen.update(k) or {"xlsx": "x", "html": "h", "total": 0})
    wk = w.ReportWorker(output_dir=str(tmp_path), do_scrape=False, do_report=True,
                        generated_at="2026-07-27T10:54:11")
    wk.run()
    assert seen["generated_at"] == "2026-07-27T10:54:11"

def test_handlers_are_detached_even_when_the_run_raises(tmp_path, monkeypatch):
    """The finally: block exists precisely so a raising body cannot leak handlers.
    Without it, the old code removed the bridge handler on the error path and again
    at the end, and leaked it entirely if finished.emit raised."""
    import logging
    import incident_scraper.gui.worker as w

    def boom(*a, **k):
        raise RuntimeError("build exploded")

    monkeypatch.setattr(w, "build_report", boom)
    lg = logging.getLogger("incident_scraper")
    before = list(lg.handlers)
    wk = w.ReportWorker(output_dir=str(tmp_path), do_scrape=False, do_report=True)
    wk.run()                                  # failed signal has no connected slots
    assert list(lg.handlers) == before, [type(h).__name__ for h in lg.handlers]
