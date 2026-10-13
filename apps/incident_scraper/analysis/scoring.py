"""Leaderboards + a transparent effort composite score."""
from __future__ import annotations
from collections import Counter, defaultdict

_DEFAULT_WEIGHTS = {"quality": 0.45, "volume": 0.25, "recurrence": 0.30}
_DEFAULT_REASON_WEIGHTS = {"Negligence": 3.0}

def count_by(records, key) -> list[tuple[str, int]]:
    c = Counter()
    for r in records:
        v = r.get(key)
        if v:
            c[v] += 1
    return c.most_common()

def creators(records): return count_by(records, "created_by")
def discoverers(records): return count_by(records, "discovered_by")
def category_mix(records): return count_by(records, "category")
def severity_mix(records): return count_by(records, "severity")

def reason_mix(records) -> list[tuple[str, int]]:
    """Most common fault reasons across all incident fault rows."""
    c = Counter()
    for r in records:
        for fd in (r.get("fault_details") or []):
            if fd.get("reason"):
                c[fd["reason"]] += 1
    return c.most_common()

def client_mix(records) -> list[tuple[str, int]]:
    return count_by(records, "client_name")

def _resolver_name(r) -> str | None:
    return r.get("assigned_to") or r.get("updated_by")

def resolvers(records) -> list[tuple[str, int]]:
    c = Counter()
    for r in records:
        if (r.get("status") or "") == "Closed":
            n = _resolver_name(r)
            if n:
                c[n] += 1
    return c.most_common()

def troublemakers(records, reason_weights=None) -> list[dict]:
    rw = {**_DEFAULT_REASON_WEIGHTS, **(reason_weights or {})}
    marks = defaultdict(int)
    weighted = defaultdict(float)
    reasons = defaultdict(Counter)
    for r in records:
        for fd in (r.get("fault_details") or []):
            ind = fd.get("individual")
            if not ind:
                continue
            marks[ind] += 1
            reason = fd.get("reason") or "Unspecified"
            weighted[ind] += rw.get(reason, 1.0)
            reasons[ind][reason] += 1
    out = [{"individual": k, "marks": marks[k], "weighted": round(weighted[k], 2),
            "reasons": dict(reasons[k])} for k in marks]
    out.sort(key=lambda d: (-d["weighted"], -d["marks"], d["individual"]))
    return out

def _normalize(d: dict[str, float]) -> dict[str, float]:
    if not d:
        return {}
    lo, hi = min(d.values()), max(d.values())
    if hi == lo:
        return {k: 1.0 for k in d}
    return {k: (v - lo) / (hi - lo) for k, v in d.items()}

def effort_scores(records, weights=None) -> list[dict]:
    w = {**_DEFAULT_WEIGHTS, **(weights or {})}
    quality, volume, recurrence = {}, {}, {}
    fault_by_person = defaultdict(int)
    for r in records:
        for fd in (r.get("fault_details") or []):
            if fd.get("individual"):
                fault_by_person[fd["individual"]] += 1
    closed = [r for r in records if (r.get("status") or "") == "Closed" and _resolver_name(r)]
    for r in closed:
        p = _resolver_name(r)
        res = r.get("resolution_immediate_actions") or ""
        qual = min(len(res) / 300.0, 1.0) * (1 + max((r.get("sentiment") or {}).get("resolution", 0.0), 0))
        quality[p] = quality.get(p, 0.0) + qual
        volume[p] = volume.get(p, 0.0) + 1
        recurrence[p] = -float(fault_by_person.get(p, 0))   # fewer faults -> higher
    if not volume:
        return []
    comp = {"quality": _normalize(quality), "volume": _normalize(volume),
            "recurrence": _normalize(recurrence)}
    active = {c: w[c] for c in comp if comp[c] and w.get(c)}
    wsum = sum(active.values()) or 1.0
    out = []
    for p in volume:
        parts = {c: round(comp[c].get(p, 0.0), 4) for c in comp}
        score = sum(comp[c].get(p, 0.0) * active.get(c, 0.0) for c in active) / wsum * 100
        out.append({"person": p, **parts, "score": round(score, 1)})
    out.sort(key=lambda d: -d["score"])
    return out
