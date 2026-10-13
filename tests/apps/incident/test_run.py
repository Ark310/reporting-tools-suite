from incident_scraper.run import scrape

class FakeOps:
    """Stands in for the live browser+portal: yields list rows + per-id raw detail."""
    def __init__(self, rows, details):
        self.rows = rows; self.details = details
    async def discover(self):
        return self.rows
    async def detail(self, iid):
        return self.details[iid]

async def test_scrape_counts_new(tmp_path):
    rows = [{"incident_id": "1", "created_on": "07/01/2026", "severity": "Minor"},
            {"incident_id": "2", "created_on": "07/02/2026", "severity": "Major"}]
    details = {"1": {"fields": {}, "dropdowns": {"Incident Status": "Closed"},
                     "textareas": {}, "faults": [], "title": "t1"},
               "2": {"fields": {}, "dropdowns": {"Incident Status": "New"},
                     "textareas": {}, "faults": [], "title": "t2"}}
    ops = FakeOps(rows, details)
    summary = await scrape(tmp_path, "2026-07-17", portal_ops=ops)
    assert summary == {"discovered": 2, "new": 2, "updated": 0,
                       "unchanged": 0, "failed": 0, "failed_ids": []}
    assert (tmp_path / "data" / "incident_1.json").exists()

async def test_scrape_detects_update_second_run(tmp_path):
    rows = [{"incident_id": "1", "created_on": "07/01/2026"}]
    d_new = {"1": {"fields": {}, "dropdowns": {"Incident Status": "Review"},
                   "textareas": {}, "faults": [], "title": "t"}}
    await scrape(tmp_path, "2026-07-17", portal_ops=FakeOps(rows, d_new))
    d_closed = {"1": {"fields": {}, "dropdowns": {"Incident Status": "Closed"},
                      "textareas": {}, "faults": [], "title": "t"}}
    summary = await scrape(tmp_path, "2026-07-18", portal_ops=FakeOps(rows, d_closed))
    assert summary["updated"] == 1

async def test_empty_parse_is_failed_not_stored(tmp_path):
    """A detail page that didn't render (no detail-only fields) must be counted as
    failed and NOT written, even when list-row data (created_on) is present."""
    rows = [{"incident_id": "1", "created_on": "07/01/2026"}]
    empty = {"1": {"fields": {}, "dropdowns": {}, "textareas": {}, "faults": [], "title": ""}}
    summary = await scrape(tmp_path, "2026-07-17", portal_ops=FakeOps(rows, empty))
    assert summary["failed"] == 1
    assert summary["failed_ids"] == ["1"]
    assert summary["new"] == 0
    assert not (tmp_path / "data" / "incident_1.json").exists()

async def test_scrape_reports_progress(tmp_path):
    rows = [{"incident_id": "1", "created_on": "07/01/2026"},
            {"incident_id": "2", "created_on": "07/02/2026"}]
    details = {"1": {"fields": {}, "dropdowns": {"Incident Status": "Closed"},
                     "textareas": {}, "faults": [], "title": "t"},
               "2": {"fields": {}, "dropdowns": {"Incident Status": "New"},
                     "textareas": {}, "faults": [], "title": "t"}}
    seen = []
    await scrape(tmp_path, "2026-07-17", portal_ops=FakeOps(rows, details),
                 on_progress=lambda done, total, stats: seen.append((done, total)))
    assert seen[-1] == (2, 2)          # final progress reaches total
    assert all(t == 2 for _, t in seen)

def test_main_returns_2_on_credentials_error(monkeypatch, tmp_path):
    import incident_scraper.run as run
    def boom(*_a, **_k):
        raise RuntimeError("No portal username found; configure credentials first.")
    monkeypatch.setattr(run, "load_credentials", boom)
    assert run.main(["--output", str(tmp_path)]) == 2


class _FakeOps:
    """Minimal portal_ops stand-in: discovery rows in, detail dicts out."""

    def __init__(self, rows, fail=()):
        self.rows = rows
        self.fail = set(fail)

    async def discover(self):
        return self.rows

    async def detail(self, iid):
        if iid in self.fail:
            raise TimeoutError("nope")
        return {"title": f"T{iid}", "fields": {},
                "dropdowns": {"Incident Status": "Closed"},
                "textareas": {}, "faults": []}

    async def close(self):
        pass


def test_progress_callback_receives_running_stats(tmp_path):
    import asyncio
    from incident_scraper.run import scrape
    ops = _FakeOps([{"incident_id": "1"}, {"incident_id": "2"}])
    seen = []
    asyncio.run(scrape(tmp_path, "2026-07-27", portal_ops=ops,
                       on_progress=lambda d, t, st: seen.append((d, t, dict(st)))))
    assert [s[0] for s in seen] == [1, 2]
    assert all(s[1] == 2 for s in seen)
    assert seen[-1][2]["new"] == 2
    assert set(seen[-1][2]) == {"new", "updated", "unchanged", "failed"}


def test_each_incident_logs_one_line_with_counter_and_outcome(tmp_path, caplog):
    import asyncio
    import logging
    from incident_scraper.run import scrape
    ops = _FakeOps([{"incident_id": "7", "title": "Backup job failure"}])
    with caplog.at_level(logging.INFO, logger="incident_scraper"):
        asyncio.run(scrape(tmp_path, "2026-07-27", portal_ops=ops))
    lines = [r.getMessage() for r in caplog.records]
    assert "[1/1] #7 Backup job failure -> new" in lines
    assert any("Discovered 1 incident" in ln for ln in lines)


def test_a_failed_incident_logs_one_line_naming_the_error(tmp_path, caplog):
    import asyncio
    import logging
    from incident_scraper.run import scrape
    ops = _FakeOps([{"incident_id": "9", "title": "Login timeout"}], fail={"9"})
    with caplog.at_level(logging.INFO, logger="incident_scraper"):
        summary = asyncio.run(scrape(tmp_path, "2026-07-27", portal_ops=ops))
    assert summary["failed"] == 1
    assert any("[1/1] #9 Login timeout -> failed (TimeoutError)" in r.getMessage()
               for r in caplog.records)


def test_exactly_one_line_is_logged_per_incident(tmp_path, caplog):
    import asyncio
    import logging
    import re
    from incident_scraper.run import scrape
    ops = _FakeOps([{"incident_id": str(i)} for i in range(1, 6)], fail={"3"})
    with caplog.at_level(logging.INFO, logger="incident_scraper"):
        asyncio.run(scrape(tmp_path, "2026-07-27", portal_ops=ops))
    counted = [r.getMessage() for r in caplog.records
               if re.match(r"^\[\d+/5\] #", r.getMessage())]
    assert len(counted) == 5
    # Also bound the TOTAL, so a reinstated old-style duplicate warning (which would
    # not match the counter regex) cannot slip past unnoticed.
    phase_lines = [r.getMessage() for r in caplog.records
                   if not re.match(r"^\[\d+/5\] #", r.getMessage())]
    assert len(caplog.records) == 5 + len(phase_lines)
    assert len(phase_lines) == 3, phase_lines      # discovering, discovered, scraping


def test_a_non_viable_parse_logs_the_reason_not_an_exception_name(tmp_path, caplog):
    """The two failure paths feed the same log call: a raised exception contributes its
    class name, a viable-but-empty parse contributes 'empty/partial parse'. Both are
    intentional - naming the real cause beats inventing an exception name."""
    import asyncio
    import logging
    from incident_scraper.run import scrape

    class Ops:
        async def discover(self):
            return [{"incident_id": "5", "title": "Ghost record"}]

        async def detail(self, iid):
            # Succeeds, but carries no detail-only field, so _is_viable() rejects it.
            return {"title": "Ghost record", "fields": {}, "dropdowns": {},
                    "textareas": {}, "faults": []}

        async def close(self):
            pass

    with caplog.at_level(logging.INFO, logger="incident_scraper"):
        summary = asyncio.run(scrape(tmp_path, "2026-07-27", portal_ops=Ops()))
    assert summary["failed"] == 1
    assert summary["failed_ids"] == ["5"]
    assert any("[1/1] #5 Ghost record -> failed (empty/partial parse)" in r.getMessage()
               for r in caplog.records)
