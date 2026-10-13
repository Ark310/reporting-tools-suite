"""Filter slices derived from created_date.

Every incident belongs to four keys — "all", its year, its year-month and its
year-month-day — so the report can be narrowed by any of them. Each granularity
level partitions the record set, which is why embedding all of them costs roughly
four times one payload rather than N times.

An incident with a missing or unparseable created_date belongs to "all" and
"unknown" only. It is never silently dropped: the report surfaces the unknown
count so a data problem is visible rather than invisible.
"""
from __future__ import annotations
import calendar

from .aggregate import _parse

ALL_KEY = "all"
UNKNOWN_KEY = "unknown"


def slice_keys_for_record(rec: dict) -> list[str]:
    """Every slice key this record belongs to, broadest first."""
    d = _parse(rec.get("created_date"))
    if not d:
        return [ALL_KEY, UNKNOWN_KEY]
    y = f"{d.year:04d}"
    ym = f"{y}-{d.month:02d}"
    return [ALL_KEY, y, ym, f"{ym}-{d.day:02d}"]


def build_slice_index(records: list[dict]) -> dict[str, list[int]]:
    """key -> positions in `records`. Only keys with at least one record appear."""
    index: dict[str, list[int]] = {}
    for i, rec in enumerate(records):
        for key in slice_keys_for_record(rec):
            index.setdefault(key, []).append(i)
    return index


def slice_tree(index: dict[str, list[int]]) -> dict[str, dict[str, list[str]]]:
    """{year: {year-month: [year-month-day, ...]}} for the filter chips, ascending.
    ALL_KEY and UNKNOWN_KEY are excluded — they are rendered separately."""
    tree: dict[str, dict[str, list[str]]] = {}
    for key in index:
        if key in (ALL_KEY, UNKNOWN_KEY):
            continue
        parts = key.split("-")
        year = parts[0]
        months = tree.setdefault(year, {})
        if len(parts) >= 2:
            months.setdefault(f"{year}-{parts[1]}", [])
        if len(parts) == 3:
            months[f"{year}-{parts[1]}"].append(key)
    return {y: {m: sorted(days) for m, days in sorted(tree[y].items())}
            for y in sorted(tree)}


def label_for(key: str) -> str:
    """Human label for a slice key."""
    if key == ALL_KEY:
        return "All time"
    if key == UNKNOWN_KEY:
        return "No created date"
    parts = key.split("-")
    if len(parts) == 1:
        return parts[0]
    month = calendar.month_name[int(parts[1])]
    if len(parts) == 2:
        return f"{month} {parts[0]}"
    return f"{int(parts[2])} {month} {parts[0]}"


def available_tree(output_dir) -> dict[str, dict[str, list[str]]]:
    """The chip tree present in the scrape store, for the GUI scope selector.

    Only the store READ is guarded: an unreadable store returns {} so the GUI
    degrades to All-time-only rather than failing to launch. The aggregation below
    is pure and must never raise for well-formed input, so it stays outside the
    guard — wrapping it too would turn a future bug into a silent "no data".
    """
    from .store_reader import load_records
    try:
        records = load_records(output_dir)
    except Exception:
        return {}
    return slice_tree(build_slice_index(records))
