"""QThread-friendly worker bridging the async scrape + report build to Qt signals."""
from __future__ import annotations
import asyncio
import logging
from datetime import date, datetime
from PySide6.QtCore import QObject, Signal, Slot

from ..run import scrape
from ..report_build import build_report
from .. import runlog

log = logging.getLogger("incident_scraper")

class _EmitHandler(logging.Handler):
    def __init__(self, emit_callable):
        super().__init__()
        self._emit = emit_callable
    def emit(self, record):
        try:
            self._emit(self.format(record))
        except Exception:
            pass

def install_log_bridge(emit_callable) -> logging.Handler:
    """Attach a handler forwarding incident_scraper log lines to emit_callable.
    Returns the handler so the caller can remove it later."""
    handler = _EmitHandler(emit_callable)
    # Timestamped to match spec 7.1's sample line and the run log file's own format.
    # Time only, no date: the pane is a live view of the run happening now, and the
    # date is already on every line of the persisted log beside it.
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S"))
    lg = logging.getLogger("incident_scraper")
    lg.setLevel(logging.INFO)
    lg.addHandler(handler)
    return handler

class ReportWorker(QObject):
    progress = Signal(int, int, dict)   # done, total, running stats
    message = Signal(str)
    finished = Signal(dict)         # summary + report paths
    failed = Signal(str)

    def __init__(self, output_dir, run_date=None, workers=4,
                 do_report=True, do_scrape=True, pseudonymize=False, version=None,
                 weights=None, reason_weights=None, sentiment_weights=None,
                 scope="all", generated_at=None):
        super().__init__()
        import incident_scraper
        self.output_dir = output_dir
        self.run_date = run_date or date.today().isoformat()
        # Store as given (possibly None) and resolve the default in run(), NOT here.
        # __init__ happens when the user clicks Run; run() finishes after the scrape,
        # which can take many minutes over 344 incidents. Defaulting here would stamp
        # the report with "when Run was clicked" rather than "when the report was
        # built", and would disagree with report_build.main(), which resolves the
        # default immediately before calling build_report.
        self.generated_at = generated_at
        self.workers = workers
        self.do_report = do_report
        self.do_scrape = do_scrape
        self.pseudonymize = pseudonymize
        self.version = version or incident_scraper.APP_VERSION
        self.weights = weights
        self.reason_weights = reason_weights
        self.sentiment_weights = sentiment_weights
        self.scope = scope or "all"

    @Slot()
    def run(self):
        handler = install_log_bridge(self.message.emit)
        file_handler = runlog.open_run_log(self.output_dir, stamp=runlog.stamp_now())
        try:
            result = {"summary": None}
            if self.do_scrape:
                self.message.emit("Starting scrape...")
                result["summary"] = asyncio.run(scrape(
                    self.output_dir, self.run_date, workers=self.workers,
                    on_progress=lambda d, t, st: self.progress.emit(d, t, dict(st))))
            if self.do_report:
                self.message.emit("Building report...")
                # Resolve the timestamp HERE, not in __init__: the scrape above may
                # have taken minutes, and the report should be stamped with when it
                # was built. Matches report_build.main()'s behaviour. An explicitly
                # supplied generated_at still wins, which is what tests rely on.
                generated_at = (self.generated_at
                                or datetime.now().isoformat(timespec="seconds"))
                result["report"] = build_report(
                    self.output_dir, generated_at=generated_at,
                    version=self.version, pseudonymize=self.pseudonymize,
                    weights=self.weights, reason_weights=self.reason_weights,
                    sentiment_weights=self.sentiment_weights, scope=self.scope)
            self.message.emit("Done.")
            self.finished.emit(result)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        finally:
            log.removeHandler(handler)
            runlog.close_run_log(file_handler)
