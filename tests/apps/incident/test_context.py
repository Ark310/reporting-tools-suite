from incident_scraper.report.context import build_context

def _rec(iid, status="Closed", created="2026-01-05", client="Sample Client A",
         sent_text="great fix, thorough"):
    return {"incident_id": iid, "status": status, "created_date": created,
            "client_name": client, "category": "Policy Breach", "severity": "Minor",
            "created_by": "Creator One", "assigned_to": "Resolver One",
            "updated_by": "Resolver One", "discovered_by": "CSQA",
            "description": "", "initial_review_results": "",
            "resolution_immediate_actions": sent_text, "fault_details": [],
            "first_seen": "2026-01-05", "title": f"T-{iid}"}

def _ctx(recs, **kw):
    return build_context(recs, [], generated_at="2026-07-20 10:00", version="1.0.1",
                         pseudonymized=False, today="2026-07-20", **kw)

def test_context_shape_and_no_turnaround():
    ctx = _ctx([_rec("1"), _rec("2", status="Review")])
    assert ctx["kpis"]["total"] == 2
    assert ctx["kpis"]["open_count"] == 1
    assert "tracked_turnaround_avg" not in ctx["kpis"]
    assert set(ctx["periods"]) == {"week", "month", "year"}
    assert "closed" not in ctx["periods"]["month"][0]
    for k in ("creators", "reason_mix", "client_mix", "troublemakers"):
        assert k in ctx["leaderboards"]
    assert set(ctx["backlog"]) == {"open_count", "oldest", "by_category",
                                   "by_severity", "by_assignee", "by_client"}
    assert ctx["backlog"]["open_count"] == 1
    assert ctx["today"] == "2026-07-20"

def test_context_exposes_resolved_weights():
    ctx = _ctx([_rec("1")], weights={"quality": 0.9})
    assert ctx["weights"]["effort"]["quality"] == 0.9
    assert ctx["weights"]["effort"]["volume"] == 0.25      # default filled in
    assert ctx["weights"]["reason"]["Negligence"] == 3.0
    assert ctx["weights"]["sentiment"]["resolution"] == 0.45


def test_context_exposes_slices_and_tree():
    ctx = _ctx([_rec("1", created="2026-01-05"), _rec("2", created="2026-02-06")])
    assert set(ctx["slices"]) == {"all", "2026", "2026-01", "2026-02",
                                  "2026-01-05", "2026-02-06"}
    assert ctx["slice_tree"] == {"2026": {"2026-01": ["2026-01-05"],
                                          "2026-02": ["2026-02-06"]}}
    assert ctx["slices"]["all"]["kpis"]["total"] == 2
    assert ctx["slices"]["2026-01"]["kpis"]["total"] == 1


def test_slice_payload_matches_a_full_build_over_the_same_subset():
    """The invariant that guarantees the dashboard agrees with the Excel."""
    jan = _rec("1", created="2026-01-05")
    feb = _rec("2", created="2026-02-06")
    full = _ctx([jan, feb])
    subset_only = _ctx([_rec("1", created="2026-01-05")])
    got = full["slices"]["2026-01"]
    assert got["kpis"]["total"] == subset_only["kpis"]["total"]
    assert got["kpis"]["by_status"] == subset_only["kpis"]["by_status"]
    assert got["kpis"]["open_count"] == subset_only["kpis"]["open_count"]
    assert got["kpis"]["avg_sentiment"] == subset_only["kpis"]["avg_sentiment"]
    assert got["periods"] == subset_only["periods"]
    assert got["leaderboards"] == subset_only["leaderboards"]
    assert got["effort"] == subset_only["effort"]
    assert got["backlog"] == subset_only["backlog"]


def test_slice_carries_its_own_incident_ids_and_change_log():
    ctx = build_context(
        [_rec("1", created="2026-01-05"), _rec("2", created="2026-02-06")],
        [{"incident_id": "1", "field": "status", "old": "New", "new": "Closed",
          "detected_at": "2026-07-20"},
         {"incident_id": "2", "field": "status", "old": "New", "new": "Review",
          "detected_at": "2026-07-20"}],
        generated_at="2026-07-20T10:00:00", version="1.1.0",
        pseudonymized=False, today="2026-07-20")
    jan = ctx["slices"]["2026-01"]
    assert jan["incident_ids"] == ["1"]
    assert [e["incident_id"] for e in jan["change_log"]] == ["1"]


def test_run_markers_are_global_not_per_slice():
    """An old slice must not treat its own newest record as 'this run'."""
    old = _rec("1", created="2020-01-05"); old["first_seen"] = "2020-01-05"
    new = _rec("2", created="2026-07-22"); new["first_seen"] = "2026-07-27"
    ctx = _ctx([old, new])
    assert ctx["slices"]["2026-07"]["kpis"]["new_this_run"] == 1
    assert ctx["slices"]["2020-01"]["kpis"]["new_this_run"] == 0


def test_sentiment_enrichment_runs_exactly_once_for_the_whole_build(monkeypatch):
    import incident_scraper.report.context as ctxmod
    calls = {"n": 0}
    real = ctxmod._sent.enrich

    def counting(records, weights=None):
        calls["n"] += 1
        return real(records, weights)

    monkeypatch.setattr(ctxmod._sent, "enrich", counting)
    _ctx([_rec(str(i), created=f"2026-0{(i % 3) + 1}-0{(i % 5) + 1}") for i in range(6)])
    assert calls["n"] == 1


def test_slice_change_log_tail_keeps_the_most_recent_entries_in_order():
    """Guards a real ordering trap. If entries are grouped by incident before the
    tail is taken, the list becomes incident-major and [-50:] keeps stale entries
    for one incident while dropping newer ones for another. Needs >1 entry per
    incident AND >50 entries total to bite -- one entry per incident cannot expose it.
    """
    recs = [_rec("1", created="2026-01-05"), _rec("2", created="2026-01-06")]
    # 60 entries alternating between the two incidents, oldest first.
    log = [{"incident_id": "1" if i % 2 else "2", "field": "status",
            "old": "New", "new": f"S{i}",
            "detected_at": f"2026-07-27T00:{i:02d}:00"} for i in range(60)]
    ctx = build_context(recs, log, generated_at="2026-07-27T10:00:00", version="1.1.0",
                        pseudonymized=False, today="2026-07-27")
    jan = ctx["slices"]["2026-01"]        # holds both incidents, so all 60 entries
    assert len(jan["change_log"]) == 50
    # The 50 most recent of the 60, still chronological.
    assert [e["new"] for e in jan["change_log"]] == [f"S{i}" for i in range(10, 60)]
