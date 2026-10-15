"""Dev-only end-to-end live smoke test of all four apps through the suite's shared sign-in.

One 2FA code (branded dialog) for the whole run. Everything downloaded goes to a temp
folder that is deleted at the end. Prints counts and pass/fail only — no names, no values.
Never bundled.
"""
import asyncio
import queue
import shutil
import sys
import tempfile
import threading
import traceback
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "apps")]

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from reporting_suite.auth import hooks, portals  # noqa: E402
from reporting_suite.auth.broker import SessionBroker  # noqa: E402
from reporting_suite.auth.code_prompt import GuiCodeProvider  # noqa: E402
from reporting_suite.settings import secrets, store  # noqa: E402
from reporting_suite.settings.url_policy import check  # noqa: E402
from reporting_suite.shell import theme  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def record(name, ok, detail):
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)


def step(name):
    def wrap(fn):
        def run(*a):
            try:
                fn(*a)
            except Exception as e:
                record(name, False, f"{type(e).__name__}: {str(e)[:200]}")
                traceback.print_exc(limit=3)
        return run
    return wrap


@step("Resource Matrix")
def smoke_rmx(tmp: Path):
    from rmx.data.source import CsvSource
    from rmx.gui.refresh import REPORTS
    from rmx.portal.browser import PortalBrowser
    from rmx.portal.scrape import fetch_all
    base = check("support", store.load()["support_url"])
    into = tmp / "rmx"
    with PortalBrowser(base, headless=True) as br:
        hooks.attach_support(br.context, br.base)
        res = fetch_all(br, REPORTS, into)
    loaded = CsvSource(into).load()
    ok = bool(res.exports) and len(loaded.employees) > 0 and not res.problems
    record("Resource Matrix", ok,
           f"exports={sorted(res.exports)} holidays={len(res.holidays)} leave={len(res.leave)} "
           f"users={len(res.users)} employees_rows={len(loaded.employees)} ledger_rows={len(loaded.ledger)} "
           f"problems={len(res.problems)}{' -> ' + '; '.join(p[:120] for p in res.problems) if res.problems else ''}")


@step("Weekly Time Ledger")
def smoke_wtr(tmp: Path):
    from wtr import cli
    out = tmp / "wtr"
    rc = cli.run(["--output", str(out), "--pdf"])
    files = sorted(p.suffix for p in out.rglob("*") if p.is_file())
    xlsx = next(out.rglob("*.xlsx"), None)
    credit = False
    if xlsx:
        from openpyxl import load_workbook
        ws = load_workbook(xlsx)["General Report"]
        credit = any("Developed by Abdul Raqeeb Khatri & Claude" in str(c.value or "")
                     for row in ws.iter_rows() for c in row)
    record("Weekly Time Ledger", rc == 0 and ".xlsx" in files and ".pdf" in files and credit,
           f"exit={rc} files={files} credit_row={credit}")


@step("Incident Reports")
def smoke_incident(tmp: Path):
    """The Run button's real path: scrape() into a COPY of the user's store, then build_report()."""
    from incident_scraper import appconfig
    from incident_scraper.report_build import build_report
    from incident_scraper.run import scrape
    src = Path(appconfig.load()["output_dir"])
    work = tmp / "incident"
    if src.exists():
        shutil.copytree(src, work, ignore=shutil.ignore_patterns("logs", "*.xlsx", "*.html"))
    else:
        work.mkdir(parents=True)
    summary = asyncio.run(scrape(work, date.today().isoformat(), workers=4))
    out = build_report(work, generated_at=date.today().isoformat())
    html = (work / "report.html").read_text(encoding="utf-8") if (work / "report.html").exists() else ""
    credit = "Developed by Abdul Raqeeb Khatri &amp; Claude" in html or "Developed by Abdul Raqeeb Khatri & Claude" in html
    ok = (summary["discovered"] > 0 and summary["failed"] <= max(3, summary["discovered"] // 50)
          and (work / "incidents.xlsx").exists() and credit)
    record("Incident Reports", ok,
           f"discovered={summary['discovered']} new={summary['new']} updated={summary['updated']} "
           f"unchanged={summary['unchanged']} failed={summary['failed']} xlsx={(work / 'incidents.xlsx').exists()} "
           f"html_credit={credit}")


@step("Report Downloader")
def smoke_rd(tmp: Path):
    from report_downloader.events import LogEvent, LogLevel, SummaryEvent
    from report_downloader.qt.suite_automation import SuiteAutomation
    from report_downloader.reports import TOTAL_EFFORT
    from report_downloader.roster import load_roster
    from report_downloader.worker import JobSpec, run_job
    cfg = store.load()
    url = check("reports", cfg["reports_url"])
    user = cfg["reports_username"]
    client = next(c.name for c in load_roster() if c.included)
    today = date.today()
    end = today.replace(day=1) - timedelta(days=1)
    start = end.replace(day=1)
    dirs = {k: tmp / "rd" / k for k in ("pdf", "xlsx", "mom", "bill")}
    spec = JobSpec(url=url, username=user, password=secrets.load_password("reports", user),
                   clients=[client], reports=[TOTAL_EFFORT], start_date=start, end_date=end,
                   output_dir_effort_pdf=dirs["pdf"], output_dir_effort_excel=dirs["xlsx"],
                   output_dir_momentum=dirs["mom"], output_dir_billing=dirs["bill"], headless=True)
    q: queue.Queue = queue.Queue()
    run_job(spec, SuiteAutomation(), q, threading.Event())
    events = []
    while not q.empty():
        events.append(q.get())
    errors = [e for e in events if isinstance(e, LogEvent) and e.level == LogLevel.ERROR]
    summary = next((e for e in events if isinstance(e, SummaryEvent)), None)
    files = sorted(p.suffix for p in (tmp / "rd").rglob("*") if p.is_file())
    credit = any(isinstance(e, LogEvent) and "Developed by Abdul Raqeeb Khatri & Claude" in e.message for e in events)
    ok = ".pdf" in files and ".xlsx" in files and ".csv" in files and not errors
    record("Report Downloader", ok,
           f"files={files} successes={len(summary.successes) if summary else '?'} "
           f"failures={len(summary.failures) if summary else '?'} error_lines={len(errors)} credit_in_log={credit}")


class Done(QObject):
    finished = Signal(str)


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    theme.apply(app)
    provider = GuiCodeProvider()
    prompts = []

    def counting(attempt, reason=""):
        prompts.append(attempt)
        return provider(attempt, reason)

    broker = SessionBroker({"support": portals.support_sign_in(counting)})
    hooks.install(broker, lambda: {"support": store.load()["support_url"],
                                   "reports": store.load()["reports_url"]})
    from reporting_suite.adapters.downloader import _disconnect_reports
    hooks.on_shutdown(_disconnect_reports)  # same end-of-session disconnect the suite does
    done = Done()

    def worker():
        tmp = Path(tempfile.mkdtemp(prefix="suite_smoke_"))
        try:
            only = [a for a in sys.argv[1:] if not a.startswith("-")]
            steps = {"rmx": smoke_rmx, "wtr": smoke_wtr, "incident": smoke_incident, "rd": smoke_rd}
            for fn in ([steps[o] for o in only] or steps.values()):
                fn(tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            print("temp outputs deleted:", not tmp.exists(), flush=True)
        record("Single 2FA prompt", len(prompts) == 1, f"code prompts shown={len(prompts)}")
        passed = sum(ok for _, ok, _ in RESULTS)
        done.finished.emit(f"{passed}/{len(RESULTS)} checks passed.\n\n" +
                           "\n".join(f"{'✔' if ok else '✘'} {n}" for n, ok, _ in RESULTS))

    def finish(text):
        QMessageBox.information(None, "End-to-end smoke test", text)
        app.quit()

    done.finished.connect(finish)
    threading.Thread(target=worker, daemon=True).start()
    rc = app.exec()
    hooks.run_shutdown()
    return 0 if all(ok for _, ok, _ in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
