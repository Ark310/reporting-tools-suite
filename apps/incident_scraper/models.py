"""Normalized incident record assembly from raw detail + list-row data."""
from __future__ import annotations
from .normalize import parse_date, blank_if_placeholder, clean

def _first(*vals):
    for v in vals:
        if v not in (None, ""):
            return v
    return None

def build_incident(raw: dict, list_row: dict | None = None) -> dict:
    row = list_row or {}
    d = raw.get("dropdowns", {})
    f = raw.get("fields", {})
    t = raw.get("textareas", {})

    faults = []
    for fr in raw.get("faults", []):
        faults.append({
            "individual": blank_if_placeholder(fr.get("individual")),
            "marked_by": blank_if_placeholder(fr.get("marked_by")),
            "fault": blank_if_placeholder(fr.get("fault")),
            "reason": blank_if_placeholder(fr.get("reason")),
            "comment": clean(fr.get("comment")),
        })

    return {
        "incident_id": clean(row.get("incident_id")) or None,
        "portal_id": _first(blank_if_placeholder(f.get("Portal ID")),
                            blank_if_placeholder(row.get("portal_id"))),
        "title": _first(blank_if_placeholder(row.get("title")),
                        blank_if_placeholder(raw.get("title"))),
        "client_name": _first(blank_if_placeholder(d.get("Client Name")),
                              blank_if_placeholder(row.get("client"))),
        "status": blank_if_placeholder(d.get("Incident Status")),
        "assigned_to": _first(blank_if_placeholder(d.get("Assigned To")),
                              blank_if_placeholder(row.get("assigned_to"))),
        "severity": _first(blank_if_placeholder(d.get("Severity")),
                           blank_if_placeholder(row.get("severity"))),
        "category": _first(blank_if_placeholder(d.get("Category")),
                           blank_if_placeholder(row.get("category"))),
        "discovered_by": blank_if_placeholder(d.get("Discovered By")),
        "created_date": _first(parse_date(f.get("Created Date")),
                               parse_date(row.get("created_on"))),
        "created_by": _first(blank_if_placeholder(f.get("Created By")),
                             blank_if_placeholder(row.get("created_by"))),
        "updated_by": blank_if_placeholder(f.get("Updated By")),
        "description": _first(clean(t.get("Description")),
                              clean(row.get("description"))) or "",
        "initial_review_results": clean(t.get("Initial Review Results")),
        "resolution_immediate_actions": clean(t.get("Resolution / Immediate Actions")),
        "fault_details": faults,
    }
