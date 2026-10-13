"""Run each app's calculation pipeline on fixed inputs and dump canonical JSON.

    python tests/golden/capture.py --source original --out <dir>   # ../Projects to Compile/<project>
    python tests/golden/capture.py --source suite    --out <dir>   # suite/apps
    python tests/golden/capture.py --stage-downloader              # (re)build the synthetic billing workbooks

Inputs come from tests/golden/.data/inputs (gitignored; real staff and client data).

Every app runs in its own child process so the original and suite copies never
share sys.modules. The child:
  * never writes bytecode (-B and PYTHONDONTWRITEBYTECODE=1), so the originals stay
    byte-identical;
  * gets APPDATA / LOCALAPPDATA / USERPROFILE / HOME pointed at a throwaway folder,
    so no app reads or writes the operator's real settings;
  * refuses to report a result unless every app module it loaded came from the
    requested source tree (a harness that compared the suite against itself would
    pass vacuously).

What is compared is DATA, not presentation: workbook cell values (with credit rows
removed), the JSON payload embedded in the incident dashboard, the model objects the
calculation code returns, and the billing CSV text.
"""
from __future__ import annotations

import argparse
import enum
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path, PurePath

HERE = Path(__file__).resolve().parent
SUITE = HERE.parent.parent
ORIG = SUITE.parent / "Projects to Compile"
DATA = HERE / ".data"
INPUTS = DATA / "inputs"
BASELINE = DATA / "baseline"
CREDIT_MARKER = "Developed by Abdul Raqeeb Khatri & Claude"
# A line holding the marker is treated as a credit line only while it is short
# enough to BE a credit line. A longer line is data that happens to contain the
# marker; it is kept, so it shows up as a diff for a human to look at rather than
# being silently discarded.
CREDIT_LINE_MAX = len(CREDIT_MARKER) + 200

APPS = ("incident", "rmx", "wtr", "downloader")
PACKAGES = {"incident": "incident_scraper", "rmx": "rmx", "wtr": "wtr",
            "downloader": "report_downloader"}
ROOTS = {
    "original": {"incident": ORIG / "Incident Report Scraper",
                 "rmx": ORIG / "resource-matrix",
                 "wtr": ORIG / "Weekly Time Reports",
                 "downloader": ORIG / "Report Downloader"},
    "suite": {k: SUITE / "apps" for k in APPS},
}

# Fixed clock for everything that would otherwise read today's date.
GENERATED_AT = "2026-01-01T00:00:00"
INCIDENT_TODAY = "2026-10-01"
RMX_FALLBACK_AS_OF = date(2026, 9, 22)
DOWNLOADER_START = date(2026, 9, 1)

# Inputs the incident runner builds a report from: the original project's
# synthetic test store, and a real scrape store for breadth.
INCIDENT_STORES = ("incident_store", "incident_store_real")
# Keys inside an embedded JSON payload that are presentation, not data.
PRESENTATION_KEYS = {"slice-data": ("palette",)}

# The five billing workbooks, built with tests/apps/downloader/test_billing.py's
# _make_workbook and the exact arguments those tests use.
DOWNLOADER_WORKBOOKS = {
    "happy_path": dict(offshore=247.33, onshore=48.68),
    "premier_services": dict(offshore=100.0, onshore=50.0, premier=25.5),
    "premier_absent": dict(offshore=100.0, onshore=50.0),
    "blank_location_nonzero": dict(offshore=100.0, onshore=50.0, blank_col_value=15.0),
    "decimal_precision": dict(offshore=0.1, onshore=0.2),
}


# ------------------------------------------------------------------ canonical

def _strip_credit(text: str) -> str | None:
    """Remove credit lines from `text`. None when nothing but credit was there."""
    if CREDIT_MARKER not in text:
        return text
    lines = text.splitlines(keepends=True)
    kept = [ln for ln in lines
            if not (CREDIT_MARKER in ln and len(ln.strip()) <= CREDIT_LINE_MAX)]
    if len(kept) == len(lines):
        return text                       # marker only inside long data lines
    if not "".join(kept).strip():
        return None                       # the whole string was a credit line
    return "".join(kept)


def _public_properties(obj) -> dict:
    out = {}
    for klass in reversed(type(obj).__mro__):
        for name, attr in vars(klass).items():
            if isinstance(attr, property) and not name.startswith("_"):
                try:
                    out[name] = getattr(obj, name)
                except Exception as exc:  # noqa: BLE001 - record, do not hide
                    out[name] = _Raised(type(exc).__name__)
    return out


class _Raised(str):
    """Marks a property that raised, so the fact is compared too."""


def canonical(obj):
    """A JSON-safe, order-stable form of `obj` with credit text removed.

    Dataclasses contribute their fields AND their public properties: utilisation,
    per-head averages and the like are properties, and they are exactly the
    metrics that must not move. Unknown types raise rather than fall back to
    repr(), which could embed a memory address or hide a real value.
    """
    if isinstance(obj, _Raised):
        return f"<raises {str(obj)}>"
    if isinstance(obj, str):
        return _strip_credit(obj)
    if isinstance(obj, enum.Enum):
        return f"{type(obj).__name__}.{obj.name}"
    if isinstance(obj, (bool, int)) or obj is None:
        return obj
    if isinstance(obj, float):
        if math.isnan(obj):
            return "NaN"
        if math.isinf(obj):
            return "Infinity" if obj > 0 else "-Infinity"
        return round(obj, 9) + 0.0
    if isinstance(obj, Decimal):
        return f"Decimal:{obj}"
    if isinstance(obj, (datetime, date, time)):
        return obj.isoformat()
    if isinstance(obj, PurePath):
        return obj.name                   # full paths differ between runs; names do not
    if is_dataclass(obj) and not isinstance(obj, type):
        raw = {f.name: getattr(obj, f.name) for f in fields(obj)}
        raw.update(_public_properties(obj))
        return canonical(raw)
    if isinstance(obj, Mapping):
        out = {}
        for key, item in sorted(obj.items(), key=lambda kv: str(canonical(kv[0]))):
            value = canonical(item)
            if value is None and isinstance(item, str):
                continue                  # a credit-only string
            out[str(canonical(key))] = value
        return out
    if isinstance(obj, (list, tuple)):
        out = []
        for item in obj:
            value = canonical(item)
            if value is None and isinstance(item, str):
                continue                  # a credit-only string
            out.append(value)
        return out
    if isinstance(obj, (set, frozenset)):
        items = [canonical(v) for v in obj]
        return sorted(items, key=lambda v: json.dumps(v, sort_keys=True))
    raise TypeError(f"canonical(): no rule for {type(obj).__module__}.{type(obj).__qualname__}")


# --------------------------------------------------------------- xlsx / html

def _cell(value):
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    return value


def _is_credit_cell(value) -> bool:
    return isinstance(value, str) and CREDIT_MARKER in value


def xlsx_values(path) -> dict:
    """Every sheet's cell values (formulas as written), minus credit rows.

    A row is dropped when any of its cells contains the credit marker. Then
    trailing empty cells per row and trailing all-empty rows per sheet go, so a
    credit row added below (or beside) the data leaves no trace.
    """
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=False)
    try:
        sheets = {}
        for ws in wb.worksheets:
            rows = []
            for row in ws.iter_rows():
                values = [_cell(c.value) for c in row]
                if any(_is_credit_cell(v) for v in values):
                    continue
                while values and values[-1] is None:
                    values.pop()
                rows.append(values)
            while rows and not rows[-1]:
                rows.pop()
            sheets[ws.title] = rows
        return {"sheetnames": list(wb.sheetnames), "sheets": sheets}
    finally:
        wb.close()


_SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)
_ATTR_RE = re.compile(r'([a-zA-Z_:-]+)\s*=\s*"([^"]*)"')


def html_data(html: str) -> dict:
    """The JSON payload(s) embedded as <script type="application/json" id=...>.

    incident_scraper.report.html_dashboard embeds exactly one:
    <script type="application/json" id="slice-data">. Nothing else on the page is
    read. Presentation keys inside a payload (the colour palette) are dropped.
    """
    found = {}
    for match in _SCRIPT_RE.finditer(html):
        attrs = dict(_ATTR_RE.findall(match.group(1)))
        if attrs.get("type", "").lower() != "application/json":
            continue
        name = attrs.get("id") or f"json-{len(found)}"
        payload = json.loads(match.group(2))
        if isinstance(payload, dict):
            for key in PRESENTATION_KEYS.get(name, ()):
                payload.pop(key, None)
        found[name] = payload
    if not found:
        raise ValueError("no <script type=\"application/json\"> payload in the report")
    return found


# -------------------------------------------------------------------- runners

def run_incident(tmp: Path) -> dict:
    from incident_scraper.report_build import build_report
    out = {}
    for name in INCIDENT_STORES:
        store = tmp / name
        shutil.copytree(INPUTS / name, store)
        res = build_report(store, generated_at=GENERATED_AT, version="X",
                           today=INCIDENT_TODAY)
        manifest = json.loads((store / "last_report.json").read_text(encoding="utf-8"))
        out[name] = {
            "result": {k: res[k] for k in ("total", "scope", "scope_label", "generated_at")},
            "manifest": {k: v for k, v in manifest.items() if k not in ("html", "xlsx")},
            "xlsx": xlsx_values(store / "incidents.xlsx"),
            "html_data": html_data((store / "report.html").read_text(encoding="utf-8")),
        }
    return out


def run_rmx(tmp: Path) -> dict:
    """The matrix MainWindow._refresh builds, for every month the export holds.

    Mirrors gui/main_window.py _selected_period + _refresh: per month, the
    whole-month window with Basis.FULL_MONTH and the month-so-far window with
    Basis.TO_DATE; each Attribution mode's planned-hours rewrite; only=None (no
    roster filter). "Today" is pinned to the export's snapshot date.

    Three calendar passes:
      no_calendar     holidays=None, leave=[]   (the GUI with nothing saved)
      empty_calendar  holidays=(),   leave=()   (calendar path, no entries)
      portal_calendar holidays and leave loaded via rmx.store.calendar_store
    """
    import calendar as _calendar
    from dataclasses import replace

    from rmx.core.assemble import Basis, Period, build_matrix
    from rmx.core.attribution import Attribution, planned_for_window, planned_hours
    from rmx.core.limits import check_period
    from rmx.data.ledger import hours_by_user
    from rmx.data.periods import months_available, rows_for_period
    from rmx.data.source import CsvSource
    from rmx.store.calendar_store import load_holidays, load_leave

    loaded = CsvSource(INPUTS / "rmx").load()
    months = months_available(loaded.employees)
    if not months or not loaded.ledger:
        raise RuntimeError("rmx inputs hold no months or no ledger rows")
    as_of = loaded.as_of or RMX_FALLBACK_AS_OF
    days = [e.task_date for e in loaded.ledger]
    covered = (min(days), max(days))

    saved_holidays = load_holidays(INPUTS / "rmx_calendar")
    saved_leave = load_leave(INPUTS / "rmx_calendar")
    if not saved_holidays or not saved_leave:
        raise RuntimeError("rmx_calendar inputs are empty; the calendar pass would be vacuous")
    passes = {"no_calendar": (None, []), "empty_calendar": ((), ()),
              "portal_calendar": (saved_holidays, saved_leave)}

    def label(day):
        return f"{_calendar.month_name[day.month]} {day.year}"

    out = {"as_of": as_of, "covered": list(covered), "months": months,
           "employee_rows": len(loaded.employees), "ledger_rows": len(loaded.ledger),
           "matrices": {}}
    for first in months:
        last = date(first.year, first.month, _calendar.monthrange(first.year, first.month)[1])
        so_far = min(last, as_of) if as_of >= first else last
        windows = {
            Basis.FULL_MONTH: Period(first, last, f"{label(first)} (whole month)"),
            Basis.TO_DATE: Period(first, so_far, f"{label(first)} up to {so_far:%d %b %Y}"),
        }
        for basis, period in windows.items():
            verdict = check_period(period, covered, today=as_of)
            key = f"{first.isoformat()}|{basis.name}"
            if not verdict.ok:
                out["matrices"][key] = {"verdict": verdict}
                continue
            month_rows = rows_for_period(loaded.employees, period)
            ledger = hours_by_user(loaded.ledger, period.start, period.end)
            for mode in Attribution:
                if mode is not Attribution.PORTAL_AS_IS:
                    employees = [replace(row, allocated_hours=planned_hours(
                        row, period.start, period.end, mode).hours) for row in month_rows]
                else:
                    employees = [replace(row, allocated_hours=planned_for_window(
                        row, period.start, period.end).hours) for row in month_rows]
                for pass_name, (holidays, leave) in passes.items():
                    matrix = build_matrix(employees, ledger, period, basis, only=None,
                                          holidays=holidays, leave=leave)
                    out["matrices"][f"{key}|{mode.name}|{pass_name}"] = {
                        "verdict": verdict, "matrix": matrix}
    return out


def run_wtr(tmp: Path) -> dict:
    """The WeeklyReport build_report returns for each replay_samples.SAMPLES week.

    Same steps as replay_samples.replay(): read the sample's raw export sheet,
    derive the roster from it, normalise, build. Also captures the workbook the
    engine writes for that report.
    """
    sys.path.insert(0, str(INPUTS / "wtr_scripts"))
    import replay_samples as rs

    out = {}
    for i, sample in enumerate(rs.SAMPLES):
        workbook = INPUTS / "wtr_samples" / sample.workbook.relative_to(rs.SAMPLE_ROOT)
        if not workbook.exists():
            raise FileNotFoundError(f"wtr sample week {sample.label!r} is not staged")
        records = rs.read_export_sheet(workbook)
        roster = rs._roster_from_records(records)
        if not roster:
            raise RuntimeError(f"wtr sample week {sample.label!r} yields no roster")
        rows, devs = rs.rows_from_dicts(records)
        report = rs.build_report(ledger_rows=rows, leaves=[], calendar_entries=[],
                                 roster=roster, monday=sample.monday, settings=rs.Settings())
        written = rs.write_workbook(report, tmp / f"week{i}.xlsx")
        out[sample.label] = {"monday": sample.monday, "records": len(records),
                             "normalize_deviations": devs, "report": report,
                             "workbook": xlsx_values(written)}
    return out


def run_downloader(tmp: Path) -> dict:
    from report_downloader.billing import (classify_extraction, extract_billing_data,
                                           write_billing_csv)
    paths = sorted((INPUTS / "downloader").glob("*.xlsx"))
    if len(paths) != len(DOWNLOADER_WORKBOOKS):
        raise RuntimeError("downloader inputs are not staged; run --stage-downloader")
    rows = [extract_billing_data(p, p.stem) for p in paths]
    csv = write_billing_csv(rows, tmp, DOWNLOADER_START)
    return {"rows": rows, "classification": [classify_extraction(r) for r in rows],
            "csv_name": csv.name, "csv": csv.read_bytes().decode("utf-8")}


RUNNERS = {"incident": run_incident, "rmx": run_rmx, "wtr": run_wtr,
           "downloader": run_downloader}


# ------------------------------------------------------------- child process

def _under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _check_provenance(app: str, root: Path) -> None:
    """Every app module loaded must come from `root`; none from the other tree."""
    other = [SUITE / "apps"] if _under(root, ORIG) else [ORIG]
    package = sys.modules.get(PACKAGES[app])
    if package is None or not _under(Path(package.__file__), root):
        raise RuntimeError(f"{PACKAGES[app]} was not imported from {root}")
    for name, module in list(sys.modules.items()):
        path = getattr(module, "__file__", None)
        if path and any(_under(Path(path), tree) for tree in other):
            raise RuntimeError(f"module {name} leaked in from {path}")


def child(app: str, root: str, out: str) -> None:
    sys.path.insert(0, root)
    with tempfile.TemporaryDirectory(prefix=f"golden-{app}-") as t:
        result = canonical(RUNNERS[app](Path(t)))
    _check_provenance(app, Path(root))
    Path(out).write_text(json.dumps(result, indent=1, sort_keys=True, ensure_ascii=False),
                         encoding="utf-8")


def run_child(app: str, source: str, out: Path) -> None:
    """Capture one app from one source tree in an isolated child process."""
    root = ROOTS[source][app]
    out = Path(out).resolve()
    if not root.is_dir():
        raise FileNotFoundError(root)
    with tempfile.TemporaryDirectory(prefix="golden-home-") as home:
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        env.update({
            "PYTHONDONTWRITEBYTECODE": "1",
            "QT_QPA_PLATFORM": "offscreen",
            "HOME": home,
            "USERPROFILE": home,
            "APPDATA": str(Path(home) / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(Path(home) / "AppData" / "Local"),
        })
        for sub in ("AppData/Roaming", "AppData/Local"):
            (Path(home) / sub).mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--child",
                        app, str(root), str(out)],
                       check=True, env=env, cwd=home)


# -------------------------------------------------------------- anti-vacuity

MIN_BYTES = 1024
MIN_NONZERO_NUMBERS = {"incident": 200, "rmx": 5000, "wtr": 500, "downloader": 8}


def nonzero_numbers(data) -> int:
    if isinstance(data, bool):
        return 0
    if isinstance(data, (int, float)):
        return int(data != 0)
    if isinstance(data, str):
        return int(data.startswith("Decimal:") and data != "Decimal:0")
    if isinstance(data, dict):
        return sum(nonzero_numbers(v) for v in data.values())
    if isinstance(data, list):
        return sum(nonzero_numbers(v) for v in data)
    return 0


def substance_problems(app: str, path: Path) -> list[str]:
    """Why a captured JSON is too thin to prove anything (empty list when fine)."""
    problems = []
    size = path.stat().st_size
    if size <= MIN_BYTES:
        problems.append(f"{path.name} is only {size} bytes")
    data = json.loads(path.read_text(encoding="utf-8"))
    numbers = nonzero_numbers(data)
    if numbers < MIN_NONZERO_NUMBERS[app]:
        problems.append(f"{path.name} holds {numbers} non-zero numbers, "
                        f"fewer than {MIN_NONZERO_NUMBERS[app]}")
    if app == "incident":
        for store in INCIDENT_STORES:
            part = data.get(store) or {}
            if not part.get("result", {}).get("total"):
                problems.append(f"incident {store}: no incidents in the report")
            if not part.get("html_data", {}).get("slice-data", {}).get("slices"):
                problems.append(f"incident {store}: dashboard slice data is empty")
            if len(part.get("xlsx", {}).get("sheets", {})) < 2:
                problems.append(f"incident {store}: workbook has fewer than 2 sheets")
    elif app == "rmx":
        built = [m["matrix"] for m in data.get("matrices", {}).values() if "matrix" in m]
        if not built or not any(m["company"]["headcount"] for m in built):
            problems.append("rmx: no matrix with any headcount")
        if not any(m["company"]["utilisation"] for m in built):
            problems.append("rmx: no matrix with a utilisation figure")
    elif app == "wtr":
        weeks = list(data.values())
        if len(weeks) < 5:
            problems.append(f"wtr: only {len(weeks)} sample weeks")
        for week in weeks:
            if not week["report"]["members"] or not week["report"]["grand_total"]:
                problems.append("wtr: a sample week has no members or no hours")
    elif app == "downloader":
        if len(data.get("rows", [])) != len(DOWNLOADER_WORKBOOKS):
            problems.append("downloader: wrong number of billing rows")
        if data.get("csv", "").count("\n") < len(DOWNLOADER_WORKBOOKS):
            problems.append("downloader: billing CSV is short")
    return problems


# ------------------------------------------------------------------ staging

def stage_downloader() -> None:
    """Build the five billing workbooks with the billing tests' own helper."""
    import importlib.util
    sys.path.insert(0, str(SUITE / "apps"))
    spec = importlib.util.spec_from_file_location(
        "golden_test_billing", SUITE / "tests" / "apps" / "downloader" / "test_billing.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    target = INPUTS / "downloader"
    target.mkdir(parents=True, exist_ok=True)
    for name, kwargs in DOWNLOADER_WORKBOOKS.items():
        module._make_workbook(target, filename=f"{name}.xlsx", **kwargs)
    print(f"staged {len(DOWNLOADER_WORKBOOKS)} workbooks in {target}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", choices=sorted(ROOTS))
    ap.add_argument("--out")
    ap.add_argument("--app", action="append", choices=APPS,
                    help="capture only this app (repeatable); default all four")
    ap.add_argument("--child", nargs=3, metavar=("APP", "ROOT", "OUT"),
                    help=argparse.SUPPRESS)
    ap.add_argument("--stage-downloader", action="store_true")
    a = ap.parse_args(argv)
    if a.child:
        child(*a.child)
        return 0
    if a.stage_downloader:
        stage_downloader()
        return 0
    if not (a.source and a.out):
        ap.error("--source and --out are required")
    out = Path(a.out).resolve()           # the child runs from its own temp cwd
    out.mkdir(parents=True, exist_ok=True)
    failed = False
    for app in a.app or APPS:
        target = out / f"{app}.json"
        run_child(app, a.source, target)
        problems = substance_problems(app, target)
        for line in problems:
            print(f"VACUOUS: {line}", file=sys.stderr)
        failed = failed or bool(problems)
        print(f"{app}: {target.stat().st_size:,} bytes")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
