"""Branded multi-sheet .xlsx via openpyxl."""
from __future__ import annotations
import json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from .brand import PALETTE
from .faults import NO_DETAILS, real_faults      # shared with html_dashboard (Task 5)

_HDR_FILL = PatternFill("solid", fgColor=PALETTE["brand"].lstrip("#"))
_HDR_FONT = Font(bold=True, color="FFFFFF")
_TITLE_FONT = Font(bold=True, size=16, color=PALETTE["brand_deep"].lstrip("#"))

_NARRATIVE = (("description", "No description recorded"),
              ("initial_review_results", "No initial review recorded"),
              ("resolution_immediate_actions", "No resolution recorded"))

_MAX_CELL = 32000


def _stamp_properties(wb) -> None:
    """Embed the hidden suite credit in the workbook's document properties.
    Additive metadata only -- cell values (what golden compares) are untouched."""
    try:
        from reporting_suite.credit import STAMP, verify
        verify()
    except Exception:
        return
    props = wb.properties
    props.creator = STAMP
    props.lastModifiedBy = STAMP
    props.keywords = STAMP

def _cell(v):
    """Scalars unchanged; list/dict/tuple become JSON text (openpyxl rejects them)."""
    if isinstance(v, (list, dict, tuple)):
        return json.dumps(v, ensure_ascii=False, default=str)[:_MAX_CELL]
    return v

def _sheet(wb, title, headers, rows, *, autofilter=False):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for c in ws[1]:
        c.fill = _HDR_FILL; c.font = _HDR_FONT; c.alignment = Alignment(vertical="center")
    rows = [[_cell(v) for v in r] for r in rows]
    for r in rows:
        ws.append(r)
    ws.freeze_panes = "A2"
    for i, h in enumerate(headers, start=1):
        width = max(10, min(48, max([len(str(h))] + [len(str(r[i-1])) for r in rows if i-1 < len(r)] + [0]) + 2))
        ws.column_dimensions[get_column_letter(i)].width = width
    if autofilter and rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows)+1}"
    return ws

_NARRATIVE_COL_NAMES = ("description", "initial_review_results",
                        "resolution_immediate_actions")


def _wrap_columns(ws, headers, names, *, width=60) -> None:
    """Wrap the free-text columns so paragraph-length narrative is readable.

    The generic _sheet() width calculation caps at 48 chars, which clips long text to
    one line; these columns need real wrapping instead.
    """
    for name in names:
        if name not in headers:
            continue
        idx = headers.index(name) + 1
        ws.column_dimensions[get_column_letter(idx)].width = width
        for (cell,) in ws.iter_rows(min_row=2, min_col=idx, max_col=idx):
            cell.alignment = Alignment(wrap_text=True, vertical="top")

_RAW_COLS = ["incident_id", "portal_id", "title", "client_name", "status", "severity",
             "category", "discovered_by", "assigned_to", "created_date", "created_by",
             "updated_by", "sentiment_overall", "sentiment_label",
             "description", "initial_review_results", "resolution_immediate_actions"]

def write_workbook(path, context) -> None:
    wb = Workbook()
    _stamp_properties(wb)
    wb.remove(wb.active)
    k = context["kpis"]

    cover = wb.create_sheet("Cover")
    cover["A1"] = "Contoso Incident Report"; cover["A1"].font = _TITLE_FONT
    meta = [("Generated", context["generated_at"]), ("Version", context["version"]),
            ("Report scope", context.get("scope_label") or "All time"),
            ("Classification", "INTERNAL ONLY"),
            ("Client names", "pseudonymized" if context["pseudonymized"] else "as-is"),
            ("Total incidents", k["total"]), ("Open", k["open_count"]),
            ("Closed", k["by_status"].get("Closed", 0)),
            ("New this run", k["new_this_run"]), ("Updated this run", k["updated_this_run"]),
            ("Avg sentiment", k["avg_sentiment"])]
    for i, (label, val) in enumerate(meta, start=3):
        cover[f"A{i}"] = label; cover[f"A{i}"].font = Font(bold=True)
        cover[f"B{i}"] = val
    cover.column_dimensions["A"].width = 24; cover.column_dimensions["B"].width = 40
    try:
        from reporting_suite.credit import credit_line_for_reports
    except ImportError:
        pass
    else:
        import incident_scraper
        # One row below every existing row (the last meta row is 13), with a blank
        # spacer between: nothing above it moves.
        cover[f"A{cover.max_row + 2}"] = credit_line_for_reports(
            "Incident Report Scraper", incident_scraper.APP_VERSION)
        cover[f"A{cover.max_row}"].font = Font(italic=True, color="808080")

    raw_rows = []
    for r in context["records"]:
        s = r.get("sentiment") or {}
        raw_rows.append([r.get("incident_id"), r.get("portal_id"), r.get("title"),
                         r.get("client_name"), r.get("status"), r.get("severity"),
                         r.get("category"), r.get("discovered_by"), r.get("assigned_to"),
                         r.get("created_date"), r.get("created_by"), r.get("updated_by"),
                         s.get("overall"), s.get("label"),
                         r.get("description"), r.get("initial_review_results"),
                         r.get("resolution_immediate_actions")])
    raw_ws = _sheet(wb, "Raw Incidents", _RAW_COLS, raw_rows, autofilter=True)
    _wrap_columns(raw_ws, _RAW_COLS, _NARRATIVE_COL_NAMES)

    narrative_rows = []
    for r in context["records"]:
        texts = [str(r.get(field) or "").strip() for field, _ in _NARRATIVE]
        narrative_rows.append(
            [r.get("incident_id"), r.get("title")]
            + [text or missing for text, (_, missing) in zip(texts, _NARRATIVE)]
            + ["yes" if any(texts) else "no"])
    narrative_headers = ["incident_id", "title", "description",
                         "initial_review_results", "resolution_immediate_actions",
                         "has_details"]
    narrative_ws = _sheet(wb, "Narrative Details", narrative_headers,
                          narrative_rows, autofilter=True)
    _wrap_columns(narrative_ws, narrative_headers, _NARRATIVE_COL_NAMES)

    fault_rows = []
    for r in context["records"]:
        real = real_faults(r)
        if not real:
            # One explicit row instead of the portal's blank placeholders, so a gap
            # in the data reads as a stated fact rather than as an empty table.
            fault_rows.append([r.get("incident_id"), NO_DETAILS, None, None, None, None])
            continue
        for fd in real:
            fault_rows.append([r.get("incident_id"), fd.get("individual"), fd.get("marked_by"),
                               fd.get("fault"), fd.get("reason"), fd.get("comment")])
    _sheet(wb, "Fault Details",
           ["incident_id", "individual", "marked_by", "fault", "reason", "comment"],
           fault_rows, autofilter=True)

    lb = context["leaderboards"]
    people_rows = []
    people_rows.append(["— Creators —", "", ""])
    people_rows += [[n, c, ""] for n, c in lb["creators"]]
    people_rows.append(["— Resolvers —", "", ""])
    people_rows += [[n, c, ""] for n, c in lb["resolvers"]]
    people_rows.append(["— Effort score —", "score", ""])
    people_rows += [[e["person"], e["score"], f"q{e['quality']}/v{e['volume']}/r{e['recurrence']}"]
                    for e in context["effort"]]
    people_rows.append(["— Troublemakers —", "weighted", "reasons"])
    people_rows += [[t["individual"], t["weighted"],
                     ", ".join(f"{rn}×{n}" for rn, n in t["reasons"].items())]
                    for t in lb["troublemakers"]]
    _sheet(wb, "People", ["name", "value", "detail"], people_rows)

    trend_rows = ([["Category", n, c] for n, c in lb["category_mix"]]
                  + [["Severity", n, c] for n, c in lb["severity_mix"]]
                  + [["Discovered By", n, c] for n, c in lb["discoverers"]]
                  + [["Fault Reason", n, c] for n, c in lb["reason_mix"]]
                  + [["Client", n, c] for n, c in lb["client_mix"]])
    _sheet(wb, "Trends", ["dimension", "value", "count"], trend_rows)

    bl = context["backlog"]
    _sheet(wb, "Backlog",
           ["incident_id", "age_days", "status", "category", "severity",
            "assigned_to", "client_name", "title"],
           [[o["incident_id"], o["age_days"], o["status"], o["category"], o["severity"],
             o["assigned_to"], o["client_name"], o["title"]] for o in bl["oldest"]])

    def period_rows(pkey):
        return [[p["period"], p["opened"], p["avg_sentiment"], p["top_category"]]
                for p in context["periods"][pkey]]
    ph = ["period", "opened", "avg_sentiment", "top_category"]
    _sheet(wb, "Weekly", ph, period_rows("week"))
    _sheet(wb, "Monthly", ph, period_rows("month"))
    _sheet(wb, "Yearly", ph, period_rows("year"))

    sent_rows = []
    for r in context["records"]:
        s = r.get("sentiment") or {}
        sent_rows.append([r.get("incident_id"), s.get("description"), s.get("initial_review"),
                          s.get("resolution"), s.get("comments"), s.get("overall"), s.get("label")])
    _sheet(wb, "Sentiment",
           ["incident_id", "description", "initial_review", "resolution", "comments", "overall", "label"],
           sent_rows)

    w = context["weights"]
    meth_rows = (
        [["Sentiment", "VADER compound per field; blank fields ignored; weighted average, renormalised", ""]]
        + [["Sentiment weight", k2, v] for k2, v in w["sentiment"].items()]
        + [["Effort score", "per resolver on Closed incidents; components min-max normalised, weighted, x100", ""]]
        + [["Effort weight", k2, v] for k2, v in w["effort"].items()]
        + [["Troublemakers", "fault marks weighted by reason (unlisted reasons = 1.0)", ""]]
        + [["Reason weight", k2, v] for k2, v in w["reason"].items()]
        + [["Backlog", f"open = status present and not Closed; age = today ({context['today']}) - created_date", ""]]
        + [["Close date", "not available from the portal - no turnaround/time-to-close is reported", ""]])
    _sheet(wb, "Methodology", ["topic", "detail", "value"], meth_rows)

    chg_rows = [[c.get("incident_id"), c.get("field"), c.get("old"), c.get("new"), c.get("detected_at")]
                for c in context["change_log"]]
    _sheet(wb, "Change Log", ["incident_id", "field", "old", "new", "detected_at"], chg_rows)

    wb.save(str(path))
