"""CLI orchestration: discover all incidents, scrape each detail concurrently,
upsert with change detection. Live browser wiring is injectable (portal_ops) so
the orchestration is unit-testable offline."""
from __future__ import annotations
import argparse
import asyncio
import logging
from datetime import date
from pathlib import Path

from .creds import load_credentials
from .models import build_incident
from .state import IncidentStore

log = logging.getLogger("incident_scraper")


def _is_viable(rec: dict) -> bool:
    """A detail parse is usable only if at least one DETAIL-ONLY field came
    through. Guards against a slow/partial SPA render silently overwriting a good
    record with a near-null one. Fields sourced from the list row (portal_id,
    created_date, client, severity, category, created_by) and the always-present
    generic page <title> are NOT reliable signals that the detail body rendered —
    only fields that exist solely on the detail page are."""
    return any(rec.get(k) for k in ("status", "discovered_by", "updated_by",
                                    "initial_review_results",
                                    "resolution_immediate_actions"))


class _LiveOps:
    """Real browser-backed discovery + detail extraction."""
    def __init__(self, base, user, pw, workers):
        self.base, self.user, self.pw, self.workers = base, user, pw, workers
        self._br = None

    async def _ensure(self):
        if self._br is None:
            from .portal.async_browser import AsyncBrowser
            from reporting_suite.auth import hooks
            from reporting_suite.settings.url_policy import check
            # Checked where it is used, before a browser opens (suite spec 11.4).
            self.base = check("support", self.base)
            self._br = await AsyncBrowser(headless=True, base=self.base).open()
            log.info("Signing in to the portal...")
            # The suite's shared Support-portal session (Settings tab), two-factor
            # code included. The broker runs on its own thread, so this loop and
            # the GUI thread are never blocked while a code is asked for.
            try:
                await hooks.attach_support_async(self._br.context, self.base)
            except RuntimeError:
                if not hooks.installed():
                    # Standalone app.py / run.py: there is no suite session to share.
                    raise RuntimeError(
                        "Run this from the Contoso Reporting Tools Suite.") from None
                raise

    async def discover(self):
        from .discovery import discover_all
        await self._ensure()
        pg = await self._br.new_page()
        try:
            return await discover_all(pg, self.base)
        finally:
            await pg.close()

    async def detail(self, iid):
        from .parser import extract_incident_fields
        await self._ensure()
        pg = await self._br.new_page()
        try:
            await pg.goto(f"{self.base}/timeledger/incidents/{iid}",
                          wait_until="domcontentloaded")
            await pg.wait_for_timeout(3000)
            return await extract_incident_fields(pg)
        finally:
            await pg.close()

    async def close(self):
        if self._br:
            await self._br.close()


async def scrape(output_dir, run_date, *, workers=4,
                 portal_ops=None, creds_loader=None, on_progress=None) -> dict:
    creds_loader = creds_loader or load_credentials
    ops = portal_ops
    own = False
    if ops is None:
        base, user, pw = creds_loader()
        ops = _LiveOps(base, user, pw, workers)
        own = True

    store = IncidentStore(Path(output_dir)); store.load()
    summary = {"discovered": 0, "new": 0, "updated": 0,
               "unchanged": 0, "failed": 0, "failed_ids": []}
    try:
        log.info("Discovering incidents (All tab)...")
        rows = await ops.discover()
        summary["discovered"] = len(rows)
        total = summary["discovered"]
        log.info("Discovered %d incident%s", total, "" if total == 1 else "s")
        row_by_id = {r["incident_id"]: r for r in rows}
        sem = asyncio.Semaphore(max(1, workers))
        done = 0
        log.info("Scraping details with %d worker%s...", max(1, workers),
                 "" if workers == 1 else "s")

        async def work(iid):
            async with sem:
                try:
                    raw = await ops.detail(iid)
                    rec = build_incident(raw, row_by_id.get(iid))
                    if not _is_viable(rec):
                        return iid, None, "empty/partial parse"
                    return iid, rec, None
                except Exception as exc:
                    return iid, None, type(exc).__name__

        def _stats():
            return {k: summary[k] for k in ("new", "updated", "unchanged", "failed")}

        for coro in asyncio.as_completed([work(r["incident_id"]) for r in rows]):
            iid, rec, err = await coro
            done += 1
            row_title = (row_by_id.get(iid) or {}).get("title") or ""
            if rec is None:
                summary["failed"] += 1
                summary["failed_ids"].append(iid)
                log.warning("[%d/%d] #%s %s -> failed (%s)", done, total, iid,
                            row_title or "(no detail returned)", err)
            else:
                outcome = store.upsert(rec, run_date)
                summary[outcome] += 1
                log.info("[%d/%d] #%s %s -> %s", done, total, iid,
                         rec.get("title") or row_title, outcome)
            if on_progress:
                on_progress(done, total, _stats())
    finally:
        store.flush()
        if own:
            await ops.close()
    return summary


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="Contoso Incident Report Scraper (core)")
    ap.add_argument("--output", default="output", help="output directory")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--run-date", default=date.today().isoformat())
    ap.add_argument("--settings", default=None,
                    help="ignored; portal credentials come from the "
                         "Contoso Reporting Suite's Settings tab")
    ap.add_argument("--max-failure-rate", type=float, default=0.5,
                    help="return non-zero if failed/discovered exceeds this")
    args = ap.parse_args(argv)
    from . import runlog
    file_handler = runlog.open_run_log(args.output, stamp=runlog.stamp_now())
    try:
        summary = asyncio.run(scrape(
            args.output, args.run_date, workers=args.workers,
            creds_loader=lambda: load_credentials(args.settings)))
    except RuntimeError as exc:
        print(f"Error: {exc}")
        return 2
    finally:
        runlog.close_run_log(file_handler)
    print(f"Discovered {summary['discovered']} | new {summary['new']} | "
          f"updated {summary['updated']} | unchanged {summary['unchanged']} | "
          f"failed {summary['failed']}")
    disc = summary["discovered"]
    if disc and summary["failed"] / disc > args.max_failure_rate:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
