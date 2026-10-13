"""Time-based rollups (week/month/year) from the created date.

The portal exposes no close date, so there are no close/turnaround metrics —
"opened" volume plus sentiment/category mix is what the data supports.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from datetime import date

def _parse(d: str | None) -> date | None:
    if not d:
        return None
    try:
        y, m, dd = (int(x) for x in str(d).split("-")[:3])
        return date(y, m, dd)
    except Exception:
        return None

def period_key(date_str: str | None, period: str) -> str | None:
    d = _parse(date_str)
    if not d:
        return None
    if period == "year":
        return f"{d.year:04d}"
    if period == "month":
        return f"{d.year:04d}-{d.month:02d}"
    if period == "week":
        iso = d.isocalendar()
        return f"{iso[0]:04d}-W{iso[1]:02d}"
    raise ValueError(f"bad period: {period}")

def period_summary(records: list[dict], period: str) -> list[dict]:
    opened = defaultdict(int)
    cats = defaultdict(Counter)
    sent = defaultdict(list)
    for r in records:
        k = period_key(r.get("created_date"), period)
        if not k:
            continue
        opened[k] += 1
        if r.get("category"):
            cats[k][r["category"]] += 1
        sent[k].append((r.get("sentiment") or {}).get("overall", 0.0))
    rows = []
    for k in sorted(opened):
        s = sent.get(k) or []
        rows.append({
            "period": k,
            "opened": opened[k],
            "avg_sentiment": round(sum(s) / len(s), 4) if s else 0.0,
            "top_category": cats[k].most_common(1)[0][0] if cats.get(k) else None,
        })
    return rows
