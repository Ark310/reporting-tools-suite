import json
import re

from incident_scraper.report.html_dashboard import render

def _ctx():
    rec = {"incident_id": "101", "portal_id": "10001", "title": "T-101",
           "client_name": "Sample Client A", "status": "Review", "assigned_to": None,
           "severity": "Minor", "category": "Policy Breach", "discovered_by": "CSQA",
           "created_date": "2026-01-05", "created_by": "Creator One",
           "updated_by": "Resolver One", "description": "d",
           "initial_review_results": "", "resolution_immediate_actions": "fixed",
           "fault_details": [{"individual": "Person X", "marked_by": "Reviewer A",
                              "fault": None, "reason": "Negligence", "comment": ""}],
           "sentiment": {"description": 0.0, "initial_review": 0.0, "resolution": 0.3,
                         "comments": 0.0, "overall": 0.1, "label": "positive"}}
    ctx = {
        "generated_at": "2026-07-20 10:00", "version": "1.0.1", "pseudonymized": False,
        "today": "2026-07-20", "records": [rec], "scope_label": "All time",
        "change_log": [{"incident_id": "101", "field": "status", "old": "New",
                        "new": "Review", "detected_at": "2026-07-20"}],
        "weights": {"effort": {"quality": 0.45, "volume": 0.25, "recurrence": 0.30},
                    "reason": {"Negligence": 3.0},
                    "sentiment": {"description": 0.25, "initial_review": 0.20,
                                  "resolution": 0.45, "comments": 0.10}},
        "kpis": {"total": 1, "by_status": {"Review": 1}, "open_count": 1,
                 "new_this_run": 1, "updated_this_run": 1, "avg_sentiment": 0.1},
        "periods": {"week": [], "month": [{"period": "2026-01", "opened": 1,
                    "avg_sentiment": 0.1, "top_category": "Policy Breach"}], "year": []},
        "leaderboards": {"creators": [("Creator One", 1)], "resolvers": [],
                         "discoverers": [("CSQA", 1)], "category_mix": [("Policy Breach", 1)],
                         "severity_mix": [("Minor", 1)], "reason_mix": [("Negligence", 1)],
                         "client_mix": [("Sample Client A", 1)],
                         "troublemakers": [{"individual": "Person X", "marks": 1,
                                            "weighted": 3.0, "reasons": {"Negligence": 1}}]},
        "effort": [],
        "backlog": {"open_count": 1,
                    "oldest": [{"incident_id": "101", "age_days": 196, "status": "Review",
                                "category": "Policy Breach", "severity": "Minor",
                                "assigned_to": None, "client_name": "Sample Client A",
                                "title": "T-101"}],
                    "by_category": [("Policy Breach", 1)], "by_severity": [("Minor", 1)],
                    "by_assignee": [("(unassigned)", 1)], "by_client": [("Sample Client A", 1)]},
    }
    # A single incident dated 2026-01-05 belongs to all four slice keys, and since it
    # is the only record, every slice's aggregate is identical to the top-level one
    # computed above. This mirrors what build_context (Task 3) would produce.
    slice_payload = {"kpis": ctx["kpis"], "periods": ctx["periods"],
                      "leaderboards": ctx["leaderboards"], "effort": ctx["effort"],
                      "backlog": ctx["backlog"], "incident_ids": ["101"],
                      "change_log": ctx["change_log"]}
    ctx["slices"] = {key: slice_payload for key in ("all", "2026", "2026-01", "2026-01-05")}
    ctx["slice_tree"] = {"2026": {"2026-01": ["2026-01-05"]}}
    return ctx

def test_self_contained_and_no_close_date():
    html = render(_ctx())
    assert html.lstrip().lower().startswith("<!doctype html>")
    # Task 8 adds an inline filter <script>, so self-containment is checked by the
    # absence of resource-LOADING syntax (src=, an http(s)/protocol-relative href,
    # a url(http...) in CSS, @import) rather than by the absence of <script> itself
    # or by a blanket "no URL text anywhere" search, which would false-positive on
    # a URL mentioned in incident narrative and false-negative on a protocol-
    # relative reference that never spells out "http".
    assert not re.search(r'\bsrc\s*=', html)
    assert not re.search(r'\bhref\s*=\s*["\']https?://', html, re.I)
    assert not re.search(r'\bhref\s*=\s*["\']//', html, re.I)    # protocol-relative
    assert not re.search(r'url\(\s*["\']?https?://', html, re.I)
    assert "@import" not in html
    for banned in ("turnaround", "Closed date", "closed date"):
        assert banned.lower() not in html.lower()

def test_hidden_generator_stamp_in_meta():
    from html import escape
    from reporting_suite.credit import STAMP
    html = render(_ctx())
    assert f'<meta name="generator" content="{escape(STAMP)}">' in html

def test_structure_nav_sections_and_drilldown():
    html = render(_ctx())
    assert "<nav" in html
    for anchor in ("#overview", "#trends", "#people", "#backlog", "#methodology", "#details"):
        assert anchor in html
    assert html.count("<details") >= 6          # collapsible sections + per-incident
    assert "196" in html                        # age of the oldest open incident
    assert "(unassigned)" in html
    assert "Person X" in html

def test_methodology_shows_configured_weights():
    html = render(_ctx())
    assert "How these numbers are calculated" in html
    assert "0.45" in html and "3.0" in html      # effort quality + Negligence weights

def test_methodology_escapes_weight_values():
    # weights come from user-editable config; a non-numeric value must not inject markup
    ctx = _ctx()
    ctx["weights"]["reason"] = {"Negligence": "<b>bad</b>"}
    html = render(ctx)
    assert "<b>bad</b>" not in html
    assert "&lt;b&gt;bad&lt;/b&gt;" in html

def test_escaping():
    ctx = _ctx()
    ctx["leaderboards"]["creators"] = [("A & <b>", 1)]
    html = render(ctx)
    assert "A &amp; &lt;b&gt;" in html

def test_blank_fault_rows_render_as_an_explicit_message():
    from incident_scraper.report.html_dashboard import _details_section
    rec = {"incident_id": "9", "title": "T", "description": "d",
           "fault_details": [{"individual": "", "marked_by": "", "fault": "",
                              "reason": "", "comment": ""}],
           "sentiment": {"overall": 0.0, "label": "neutral"}}
    html = _details_section([rec])
    assert "No incident details recorded for this incident." in html
    assert "<th>Individual</th>" not in html

def test_real_fault_rows_still_render_a_table():
    from incident_scraper.report.html_dashboard import _details_section
    rec = {"incident_id": "9", "title": "T", "description": "d",
           "fault_details": [{"individual": "Person One", "marked_by": "Manager",
                              "fault": "Yes", "reason": "Negligence", "comment": "c"}],
           "sentiment": {"overall": 0.0, "label": "neutral"}}
    html = _details_section([rec])
    assert "<th>Individual</th>" in html
    assert "No incident details recorded" not in html

def test_empty_narrative_fields_say_what_is_missing():
    from incident_scraper.report.html_dashboard import _details_section
    rec = {"incident_id": "9", "title": "T", "description": "",
           "initial_review_results": "", "resolution_immediate_actions": "",
           "fault_details": [], "sentiment": {"overall": 0.0, "label": "neutral"}}
    html = _details_section([rec])
    assert "No description recorded" in html
    assert "No initial review recorded" in html
    assert "No resolution recorded" in html

def test_no_details_wording_comes_from_the_shared_constant():
    """Guards against the wording drifting: the report must build its message from
    faults.NO_DETAILS, not retype it. Without this, editing the constant (e.g. when
    Task 6 wires it into the Excel) would silently desync the two surfaces."""
    from incident_scraper.report.faults import NO_DETAILS
    from incident_scraper.report.html_dashboard import _details_section
    rec = {"incident_id": "9", "title": "T", "description": "d",
           "fault_details": [], "sentiment": {"overall": 0.0, "label": "neutral"}}
    assert NO_DETAILS in _details_section([rec])

def test_incident_blocks_carry_their_incident_id_for_slice_filtering():
    """data-inc is load-bearing for Task 8's per-slice show/hide, so pin it here."""
    from incident_scraper.report.html_dashboard import _details_section
    rec = {"incident_id": "41", "title": "T", "description": "d",
           "fault_details": [], "sentiment": {"overall": 0.0, "label": "neutral"}}
    assert "data-inc='41'" in _details_section([rec])


def _html(records, **kw):
    from incident_scraper.report.context import build_context
    from incident_scraper.report.html_dashboard import render
    ctx = build_context(records, kw.pop("change_log", []),
                        generated_at="2026-07-27T10:54:11", version="1.1.0",
                        pseudonymized=False, today="2026-07-27", **kw)
    return render(ctx)


def _rec_h(iid, created, **kw):
    base = {"incident_id": iid, "title": f"T{iid}", "status": "Closed",
            "created_date": created, "client_name": "Client A",
            "category": "Policy Breach", "severity": "Minor", "created_by": "C1",
            "assigned_to": "R1", "updated_by": "R1", "discovered_by": "CSQA",
            "description": "d", "initial_review_results": "",
            "resolution_immediate_actions": "fixed well", "fault_details": [],
            "first_seen": "2026-07-27"}
    base.update(kw)
    return base


def _embedded_slices(html):
    m = re.search(r"<script type=\"application/json\" id=\"slice-data\">(.*?)</script>",
                  html, re.S)
    assert m, "slice-data block missing"
    return json.loads(m.group(1))


def test_slice_data_is_embedded_and_parses():
    html = _html([_rec_h("1", "2026-07-22"), _rec_h("2", "2026-08-01")])
    data = _embedded_slices(html)
    assert set(data["slices"]) >= {"all", "2026", "2026-07", "2026-08"}
    assert data["slices"]["2026-07"]["kpis"]["total"] == 1
    assert data["tree"] == {"2026": {"2026-07": ["2026-07-22"],
                                     "2026-08": ["2026-08-01"]}}
    assert data["labels"]["2026-07"] == "July 2026"


def test_a_title_containing_a_script_end_tag_cannot_break_the_block():
    html = _html([_rec_h("1", "2026-07-22", title="</script><b>boom</b>")])
    data = _embedded_slices(html)          # would raise if the block was terminated
    assert data["slices"]["all"]["kpis"]["total"] == 1
    assert "</script><b>boom</b>" not in html


def test_filter_bar_container_and_chip_rows_exist():
    html = _html([_rec_h("1", "2026-07-22")])
    assert 'id="fbar"' in html
    for rid in ("f-years", "f-months", "f-days"):
        assert f'id="{rid}"' in html


def test_all_dynamic_regions_are_present():
    html = _html([_rec_h("1", "2026-07-22")])
    for rid in ("r-tiles", "r-status", "r-monthly-bars", "r-category", "r-severity",
                "r-reason", "r-client", "r-week", "r-month", "r-year",
                "r-creators", "r-resolvers", "r-discoverers", "r-troublemakers",
                "r-effort", "r-bl-tiles", "r-bl-oldest", "r-bl-category",
                "r-bl-severity", "r-bl-assignee", "r-bl-client", "r-changes",
                "r-details", "r-crumb"):
        assert f"id='{rid}'" in html or f'id="{rid}"' in html, rid


def test_report_reads_normally_with_every_script_stripped():
    """The no-JS fallback required by spec 4.3."""
    html = _html([_rec_h("1", "2026-07-22"), _rec_h("2", "2026-08-01")])
    stripped = re.sub(r"<script.*?</script>", "", html, flags=re.S)
    assert "Total incidents" in stripped
    assert "Policy Breach" in stripped
    assert "Contoso Incident Report" in stripped
    assert "<script" not in stripped


def test_details_blocks_carry_their_incident_id():
    html = _html([_rec_h("41", "2026-07-22")])
    assert "data-inc='41'" in html


def test_methodology_documents_the_filter_semantics():
    html = _html([_rec_h("1", "2026-07-22")])
    assert "window-relative" in html
    assert "measured from today" in html


def test_filter_css_is_present():
    html = _html([_rec_h("1", "2026-07-22")])
    assert ".fbar" in html
    assert ".chip" in html


def test_every_dynamic_region_is_wired_into_the_filter_js():
    """The region ids in render() and the patch keys in _FILTER_JS are hand-typed
    in two different languages. If they drift, a filtered section silently keeps
    showing stale numbers - no error, no failing test. This pins them together.

    Comments are stripped first: a commented-out patch line is not wiring, and a
    naive text search would count it as though it were.
    """
    from incident_scraper.report import html_dashboard as hd
    js = re.sub(r'/\*.*?\*/', '', hd._FILTER_JS, flags=re.S)   # block comments
    js = re.sub(r'^\s*//.*$', '', js, flags=re.M)              # line comments
    patch_keys = set(re.findall(r"patch\['([\w-]+)'\]", js))
    html = _html([_rec_h("1", "2026-07-22")])
    region_ids = set(re.findall(r"<div id='(r-[\w-]+)'>", html))
    # r-details is deliberately not patched: its cards are fully rendered already
    # and showDetails() only toggles their visibility.
    assert region_ids - patch_keys == {"r-details"}, region_ids - patch_keys
    assert patch_keys - region_ids == set(), patch_keys - region_ids
