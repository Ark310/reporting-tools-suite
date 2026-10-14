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
from .normalize import blank_if_placeholder, parse_date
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


_LIST_PATH = "/timeledger/incidents"

# In-app (Angular router) navigation. The portal sends every direct load or full
# reload of a detail address to /unauthorized, but the router renders it fine
# from a tab that has loaded the list page. Clicks nothing on the page.
_ROUTER_NAV_JS = r"""
(path) => {
  history.pushState({}, '', path);
  window.dispatchEvent(new PopStateEvent('popstate', {state: {}}));
}
"""

# True once the incident editor component has been torn down (back on the list).
_DETAIL_GONE_JS = "() => !document.querySelector('app-incident-edit')"


def _norm_id(v) -> str:
    return " ".join(str(v or "").split()).casefold()


def _date_key(v) -> str:
    """A date compared leniently: ISO when either side parses (also from a
    leading date in a date-time), else the normalised text."""
    s = _norm_id(v)
    if not s:
        return ""
    for cand in (s, s.split(" ")[0], s.split("t")[0]):
        d = parse_date(cand)
        if d:
            return d
    return s


def _expected(row) -> dict:
    """What the detail page must show to be THIS incident. Each check comes
    from the discovery row and is skipped only when the row's value is empty
    (many incidents share Portal ID "0", so it can't be the only check)."""
    row = row or {}
    exp = {"portal_id": _norm_id(blank_if_placeholder(row.get("portal_id"))),
           "created": _date_key(blank_if_placeholder(row.get("created_on"))),
           "client": _norm_id(blank_if_placeholder(row.get("client")))}
    return {k: v for k, v in exp.items() if v}


def _matches(raw: dict, exp: dict) -> bool:
    f = raw.get("fields") or {}
    d = raw.get("dropdowns") or {}
    shown = {"portal_id": _norm_id(blank_if_placeholder(f.get("Portal ID"))),
             "created": _date_key(blank_if_placeholder(f.get("Created Date"))),
             "client": _norm_id(blank_if_placeholder(
                 f.get("Client Name") or d.get("Client Name")))}
    return all(shown[k] == v for k, v in exp.items())


def _path_of(url: str) -> str:
    from urllib.parse import urlsplit
    return urlsplit(url or "").path.rstrip("/")


class _BadTab(Exception):
    """A tab is unusable: turned away to /unauthorized or /login, or stuck on
    the previous incident. It is closed and replaced."""


class _LiveOps:
    """Real browser-backed discovery + detail extraction.

    Details are opened by router navigation from a small pool (at most
    `workers`) of warm tabs that have loaded the list page; a tab is never sent
    to a detail address with goto(). Each detail is accepted only once the
    page's Portal ID, Created Date and Client Name all equal what discovery
    listed for that incident (each checked when the list row has it)."""
    detail_timeout_ms = 10_000     # max wait for the right incident to render
    poll_ms = 250
    settle_ms = 500                # extra settle once the right incident shows
    no_pid_settle_ms = 3_500       # fixed settle when the row had nothing to check

    def __init__(self, base, user, pw, workers):
        self.base, self.user, self.pw, self.workers = base, user, pw, workers
        self._br = None
        self._rows: dict = {}
        self._idle: list = []          # warm tabs on the list page, free to use
        self._tabs: set = set()        # every open pooled tab (idle or busy)
        self._slots: asyncio.Semaphore | None = None   # caps the pool at workers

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
            rows = await discover_all(pg, self.base)
        finally:
            await pg.close()
        # Kept so detail() can check it rendered the incident it asked for.
        self._rows = {r["incident_id"]: r for r in rows}
        return rows

    # ---- warm-tab pool -------------------------------------------------------
    @staticmethod
    def _signed_out(page) -> bool:
        path = _path_of(page.url).lower()
        return path.endswith("/unauthorized") or path.endswith("/login")

    async def _open_tab(self):
        """A new tab that has loaded the incident list (the only goto we use)."""
        pg = await self._br.new_page()
        self._tabs.add(pg)
        try:
            await pg.goto(f"{self.base.rstrip('/')}{_LIST_PATH}",
                          wait_until="domcontentloaded")
            try:
                await pg.wait_for_selector("table tbody tr", timeout=15_000)
            except Exception:
                await pg.wait_for_timeout(1500)
            if self._signed_out(pg):
                raise _BadTab()
        except BaseException:
            await self._drop(pg)
            raise
        return pg

    async def _drop(self, pg) -> None:
        self._tabs.discard(pg)
        try:
            await pg.close()
        except Exception:
            pass

    # ---- navigation ----------------------------------------------------------
    async def _router_nav(self, pg, path: str) -> None:
        await pg.evaluate(_ROUTER_NAV_JS, path)

    async def _back_to_list(self, pg) -> bool:
        """Leave the previous incident so its editor (and its values) is torn
        down before the next one is opened. False if it would not go away."""
        if (_path_of(pg.url).endswith(_LIST_PATH)
                and await pg.evaluate(_DETAIL_GONE_JS)):
            return True
        await self._router_nav(pg, _LIST_PATH)
        for _ in range(max(1, self.detail_timeout_ms // self.poll_ms)):
            if self._signed_out(pg):
                raise _BadTab()
            if await pg.evaluate(_DETAIL_GONE_JS):
                return True
            await pg.wait_for_timeout(self.poll_ms)
        return False

    async def _read_detail(self, pg, iid: str) -> dict:
        """Router-navigate to the incident and return its fields once the page
        provably shows THIS incident; {} if it never does."""
        from .parser import extract_incident_fields
        if not await self._back_to_list(pg):
            raise _BadTab()            # stuck on the old incident: recycle it
        await self._router_nav(pg, f"{_LIST_PATH}/{iid}")
        want = _expected(self._rows.get(iid))
        for _ in range(max(1, self.detail_timeout_ms // self.poll_ms)):
            await pg.wait_for_timeout(self.poll_ms)
            if self._signed_out(pg):
                raise _BadTab()
            if not _path_of(pg.url).endswith(f"/{iid}"):
                continue
            if not want:
                # Nothing on the list row to check against: the address
                # is right, so give the editor a fixed time to fill in.
                await pg.wait_for_timeout(self.no_pid_settle_ms)
                if self._signed_out(pg):
                    raise _BadTab()
                return await extract_incident_fields(pg)
            raw = await extract_incident_fields(pg)
            if not _matches(raw, want):
                continue
            # Right incident. Let the rest of the form fill, then re-check it
            # is still the same incident before accepting the values.
            await pg.wait_for_timeout(self.settle_ms)
            again = await extract_incident_fields(pg)
            if _matches(again, want):
                return again
            return {}
        return {}

    async def detail(self, iid):
        await self._ensure()
        iid = str(iid)
        if self._slots is None:
            self._slots = asyncio.Semaphore(max(1, self.workers))
        # A slot is a tab: whoever holds one reuses an idle warm tab or opens
        # one, so there are never more than `workers` tabs, and a dropped tab
        # frees its slot (no caller is left waiting for a tab that is gone).
        async with self._slots:
            for attempt in (1, 2):
                pg = None
                try:
                    pg = self._idle.pop() if self._idle else await self._open_tab()
                    raw = await self._read_detail(pg, iid)
                except _BadTab:
                    # Session expired, tab turned away or stuck: recycle the
                    # tab and retry this incident once in a fresh one.
                    if pg is not None:
                        await self._drop(pg)
                    if attempt == 2:
                        log.warning("#%s: portal turned the tab away twice", iid)
                        return {}
                    continue
                except BaseException:
                    if pg is not None:
                        await self._drop(pg)
                    raise
                self._idle.append(pg)
                return raw
        return {}

    async def close(self):
        for pg in list(self._tabs):
            await self._drop(pg)
        self._idle.clear()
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
