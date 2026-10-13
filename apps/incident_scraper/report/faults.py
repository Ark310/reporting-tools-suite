"""What counts as a real incident-detail (fault) row.

The portal emits a blank placeholder row for most incidents, so a non-empty
fault_details list does NOT mean there are details: in the current store only 55 of
353 rows carry content and 295 of 344 incidents are placeholders only. Both writers
(report and Excel) import this one predicate so they can never disagree about
whether an incident has details.

marked_by is not a content field: a row naming only who marked it, with no
individual, fault, reason or comment, records no detail.
"""
from __future__ import annotations

FAULT_FIELDS = ("individual", "fault", "reason", "comment")
NO_DETAILS = "No incident details recorded"


def real_faults(record: dict) -> list[dict]:
    """The fault rows of `record` that carry actual content, in original order."""
    return [row for row in (record.get("fault_details") or [])
            if any(str(row.get(field) or "").strip() for field in FAULT_FIELDS)]
