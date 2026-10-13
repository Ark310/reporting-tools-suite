from incident_scraper.analysis.aggregate import period_key, period_summary

def _rec(iid, created, cat="Policy Breach", sent=0.0):
    return {"incident_id": iid, "created_date": created,
            "category": cat, "sentiment": {"overall": sent}}

def test_period_key():
    assert period_key("2026-02-10", "month") == "2026-02"
    assert period_key("2026-02-10", "year") == "2026"
    assert period_key("2026-01-01", "week").startswith("2026-W")
    assert period_key("junk", "month") is None

def test_period_summary_counts_opened_only():
    recs = [_rec("1", "2026-01-05", sent=0.4),
            _rec("2", "2026-01-20", cat="QA Issue", sent=-0.2),
            _rec("3", "2026-02-01", sent=0.1)]
    rows = period_summary(recs, "month")
    jan = next(r for r in rows if r["period"] == "2026-01")
    assert set(jan) == {"period", "opened", "avg_sentiment", "top_category"}
    assert jan["opened"] == 2
    assert round(jan["avg_sentiment"], 2) == round((0.4 + -0.2) / 2, 2)
    assert jan["top_category"] in {"Policy Breach", "QA Issue"}
    assert [r["period"] for r in rows] == ["2026-01", "2026-02"]

def test_unparseable_dates_ignored():
    assert period_summary([_rec("1", None), _rec("2", "junk")], "month") == []
