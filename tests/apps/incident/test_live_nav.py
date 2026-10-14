"""_LiveOps detail navigation against a fake Playwright page/context.

The portal now sends every direct load of /timeledger/incidents/<id> to
/unauthorized, so details must be reached by in-app (router) navigation from a
tab that has loaded the list page. These fakes model that portal: goto() on a
detail address lands on /unauthorized, router navigation renders the detail,
optionally after a few polls of stale (previous incident) values.
"""
import asyncio

import pytest

import incident_scraper.discovery as discovery
from incident_scraper import parser
from incident_scraper import run as runmod
from incident_scraper.run import _LiveOps

BASE = "https://portal.example.test"
LIST = "/timeledger/incidents"


def _raw(iid, portal_id, status="Closed"):
    return {"title": "Portal", "faults": [],
            "fields": {"Portal ID": portal_id, "Client Name": f"C{iid}"},
            "dropdowns": {"Incident Status": status},
            "textareas": {"Description": f"desc {iid}"}}


_EMPTY = {"fields": {}, "dropdowns": {}, "textareas": {}, "faults": [], "title": ""}


class FakePage:
    def __init__(self, browser, n):
        self.browser, self.n = browser, n
        self.url = "about:blank"
        self.closed = False
        self.gotos, self.navs = [], []
        self.shown = None          # raw dict currently rendered (None on the list)
        self.last = None           # last incident rendered in this tab
        self.stale_polls = 0
        self.pending = None

    def _path(self):
        return self.url[len(BASE):] if self.url.startswith(BASE) else self.url

    async def goto(self, url, **_kw):
        self.gotos.append(url)
        path = url[len(BASE):]
        if path != LIST:            # the portal blocks deep links to details
            self.url, self.shown = BASE + "/unauthorized", None
        else:
            self.url, self.shown = url, None

    async def wait_for_timeout(self, _ms):
        await asyncio.sleep(0)

    async def wait_for_selector(self, *_a, **_kw):
        return None

    async def evaluate(self, js, arg=None):
        b = self.browser
        if js == runmod._ROUTER_NAV_JS:
            self.navs.append(arg)
            if (self.n, arg) in b.unauthorized_on:
                b.unauthorized_on.discard((self.n, arg))
                self.url, self.shown = BASE + "/unauthorized", None
                return None
            prev = self.shown
            self.url = BASE + arg
            if arg == LIST:
                self.shown = self.pending = None
            else:
                iid = arg.rsplit("/", 1)[-1]
                # Angular may keep the old component on screen for a while.
                self.stale_polls = b.stale_polls
                self.pending = b.details[iid]
                self.shown = prev if b.stale_polls else self.pending
                if not b.stale_polls:
                    self.last = self.pending
            return None
        if js == runmod._DETAIL_GONE_JS:
            return self.shown is None
        if js == parser._EXTRACT_JS:
            if self._path().startswith(LIST + "/"):
                if self.stale_polls:            # still showing the old values
                    self.stale_polls -= 1
                    return self.last or _EMPTY
                self.shown = self.last = self.pending
                return self.shown
            return _EMPTY
        raise AssertionError(f"unexpected evaluate: {js[:60]!r}")

    async def close(self):
        self.closed = True


class FakeBrowser:
    def __init__(self, details, stale_polls=0, unauthorized_on=()):
        self.details = details
        self.stale_polls = stale_polls
        self.unauthorized_on = set(unauthorized_on)
        self.pages = []
        self.closed = False

    async def new_page(self):
        p = FakePage(self, len(self.pages))
        self.pages.append(p)
        return p

    async def close(self):
        self.closed = True


def _ops(browser, rows, workers=2):
    ops = _LiveOps(BASE, "", "", workers)
    ops._br = browser                      # skip the real sign-in
    ops._rows = {r["incident_id"]: r for r in rows}
    ops.poll_ms = 1
    return ops


def _detail_gotos(browser):
    return [u for p in browser.pages for u in p.gotos if u != BASE + LIST]


async def test_discover_remembers_rows_by_id(monkeypatch):
    rows = [{"incident_id": "7", "portal_id": "P7"}]

    async def fake_discover_all(page, base):
        return rows
    monkeypatch.setattr(discovery, "discover_all", fake_discover_all)
    br = FakeBrowser({})
    ops = _LiveOps(BASE, "", "", 2)
    ops._br = br
    assert await ops.discover() == rows
    assert ops._rows == {"7": rows[0]}


async def test_detail_uses_router_navigation_never_goto_detail():
    rows = [{"incident_id": "5", "portal_id": "P-5"}]
    br = FakeBrowser({"5": _raw("5", "P-5")})
    ops = _ops(br, rows)
    raw = await ops.detail("5")
    assert raw["fields"]["Portal ID"] == "P-5"
    assert _detail_gotos(br) == []                      # no deep link ever
    assert br.pages[0].gotos == [BASE + LIST]           # list loaded once
    assert f"{LIST}/5" in br.pages[0].navs              # reached by the router
    await ops.close()


async def test_waits_until_portal_id_matches_stale_values():
    rows = [{"incident_id": "1", "portal_id": "P-1"},
            {"incident_id": "2", "portal_id": "P-2"}]
    br = FakeBrowser({"1": _raw("1", "P-1"), "2": _raw("2", "P-2")}, stale_polls=4)
    ops = _ops(br, rows, workers=1)
    a = await ops.detail("1")
    b = await ops.detail("2")
    assert a["fields"]["Portal ID"] == "P-1"
    assert b["fields"]["Portal ID"] == "P-2"
    assert b["textareas"]["Description"] == "desc 2"
    await ops.close()


async def test_portal_id_mismatch_returns_empty():
    rows = [{"incident_id": "3", "portal_id": "P-3"}]
    br = FakeBrowser({"3": _raw("3", "SOMETHING-ELSE")})
    ops = _ops(br, rows)
    assert await ops.detail("3") == {}
    await ops.close()


async def test_unauthorized_landing_recycles_tab_and_retries_once():
    rows = [{"incident_id": "9", "portal_id": "P-9"}]
    br = FakeBrowser({"9": _raw("9", "P-9")},
                     unauthorized_on={(0, f"{LIST}/9")})
    ops = _ops(br, rows, workers=1)
    raw = await ops.detail("9")
    assert raw["fields"]["Portal ID"] == "P-9"
    assert len(br.pages) == 2
    assert br.pages[0].closed and not br.pages[1].closed
    assert br.pages[1].gotos == [BASE + LIST]
    assert _detail_gotos(br) == []
    await ops.close()
    assert br.pages[1].closed


async def test_unauthorized_twice_gives_up_after_one_retry():
    rows = [{"incident_id": "9", "portal_id": "P-9"}]
    br = FakeBrowser({"9": _raw("9", "P-9")},
                     unauthorized_on={(0, f"{LIST}/9"), (1, f"{LIST}/9")})
    ops = _ops(br, rows, workers=1)
    assert await ops.detail("9") == {}
    assert len(br.pages) == 2          # original + exactly one recycle
    assert all(p.closed for p in br.pages)   # a tab that is turned away is dropped
    await ops.close()


async def test_pool_tabs_are_reused_and_closed():
    ids = [str(i) for i in range(1, 9)]
    rows = [{"incident_id": i, "portal_id": f"P-{i}"} for i in ids]
    br = FakeBrowser({i: _raw(i, f"P-{i}") for i in ids}, stale_polls=2)
    ops = _ops(br, rows, workers=3)
    got = await asyncio.gather(*(ops.detail(i) for i in ids))
    assert [g["fields"]["Portal ID"] for g in got] == [f"P-{i}" for i in ids]
    assert 1 <= len(br.pages) <= 3                       # never more than workers
    assert all(p.gotos == [BASE + LIST] for p in br.pages)  # list loaded once per tab
    assert sum(len(p.navs) for p in br.pages) > len(br.pages)  # tabs were reused
    await ops.close()
    assert all(p.closed for p in br.pages)
    assert br.closed


async def test_no_row_portal_id_waits_for_path_then_settles():
    rows = [{"incident_id": "4", "portal_id": ""}]
    br = FakeBrowser({"4": _raw("4", "P-4")})
    ops = _ops(br, rows)
    raw = await ops.detail("4")
    assert raw["fields"]["Portal ID"] == "P-4"
    assert _detail_gotos(br) == []
    await ops.close()


async def test_previous_incident_still_on_screen_is_never_returned():
    """Angular keeps incident 1's values on screen past the deadline while the
    address already says incident 2: the result must be {} (a failed parse),
    never incident 1's data under incident 2's id."""
    rows = [{"incident_id": "1", "portal_id": "P-1"},
            {"incident_id": "2", "portal_id": "P-2"}]
    br = FakeBrowser({"1": _raw("1", "P-1"), "2": _raw("2", "P-2")})
    ops = _ops(br, rows, workers=1)
    assert (await ops.detail("1"))["fields"]["Portal ID"] == "P-1"
    br.stale_polls = 10_000
    ops.detail_timeout_ms = 20             # 20 polls of 1 ms
    assert await ops.detail("2") == {}
    await ops.close()


async def test_dropped_tab_does_not_strand_waiting_callers():
    """A tab recycled while other incidents wait for one must not leave them
    waiting forever (all callers finish, every incident is read)."""
    ids = [str(i) for i in range(1, 7)]
    rows = [{"incident_id": i, "portal_id": f"P-{i}"} for i in ids]
    br = FakeBrowser({i: _raw(i, f"P-{i}") for i in ids},
                     unauthorized_on={(0, f"{LIST}/1"), (1, f"{LIST}/2")})
    ops = _ops(br, rows, workers=2)
    got = await asyncio.wait_for(
        asyncio.gather(*(ops.detail(i) for i in ids)), timeout=5)
    assert [g["fields"]["Portal ID"] for g in got] == [f"P-{i}" for i in ids]
    assert len([p for p in br.pages if not p.closed]) <= 2
    await ops.close()
    assert all(p.closed for p in br.pages)


async def test_tab_stuck_on_previous_incident_is_recycled():
    rows = [{"incident_id": "1", "portal_id": "P-1"},
            {"incident_id": "2", "portal_id": "P-2"}]
    br = FakeBrowser({"1": _raw("1", "P-1"), "2": _raw("2", "P-2")})
    ops = _ops(br, rows, workers=1)
    await ops.detail("1")
    stuck = br.pages[0]
    real_eval = stuck.evaluate

    async def never_leaves(js, arg=None):
        if js == runmod._DETAIL_GONE_JS:
            return False
        return await real_eval(js, arg)
    stuck.evaluate = never_leaves
    ops.detail_timeout_ms = 20
    raw = await ops.detail("2")
    assert raw["fields"]["Portal ID"] == "P-2"
    assert stuck.closed and len(br.pages) == 2 and not br.pages[1].closed
    await ops.close()


def _raw_full(portal_id, created, client, status="Closed"):
    return {"title": "Portal", "faults": [],
            "fields": {"Portal ID": portal_id, "Created Date": created,
                       "Client Name": client},
            "dropdowns": {"Incident Status": status},
            "textareas": {"Description": f"{client} {created}"}}


async def test_shared_portal_id_zero_stale_page_never_accepted():
    """Many incidents share Portal ID "0". A stale page from incident 1 must
    not be accepted for incident 2 just because the Portal ID matches."""
    rows = [{"incident_id": "1", "portal_id": "0", "created_on": "07/01/2026",
             "client": "Acme Corp"},
            {"incident_id": "2", "portal_id": "0", "created_on": "07/02/2026",
             "client": "Globex"}]
    br = FakeBrowser({"1": _raw_full("0", "07/01/2026", "Acme Corp"),
                      "2": _raw_full("0", "07/02/2026", "Globex")})
    ops = _ops(br, rows, workers=1)
    assert (await ops.detail("1"))["fields"]["Client Name"] == "Acme Corp"
    br.stale_polls = 10_000                # incident 1 stays on screen
    ops.detail_timeout_ms = 20
    assert await ops.detail("2") == {}
    br.stale_polls = 3                     # ...and once it clears, 2 is read
    ops.detail_timeout_ms = 10_000
    got = await ops.detail("2")
    assert got["fields"]["Client Name"] == "Globex"
    assert got["fields"]["Created Date"] == "07/02/2026"
    await ops.close()


async def test_same_portal_and_date_but_other_client_is_rejected():
    rows = [{"incident_id": "5", "portal_id": "0", "created_on": "07/01/2026",
             "client": "Globex"}]
    br = FakeBrowser({"5": _raw_full("0", "07/01/2026", "Acme Corp")})
    ops = _ops(br, rows)
    assert await ops.detail("5") == {}
    await ops.close()


async def test_date_and_spacing_format_differences_still_match():
    rows = [{"incident_id": "6", "portal_id": "0", "created_on": "07/01/2026",
             "client": "Acme  Corp"}]
    br = FakeBrowser({"6": _raw_full("0", "2026-07-01", " acme corp ")})
    ops = _ops(br, rows)
    got = await ops.detail("6")
    assert got["fields"]["Created Date"] == "2026-07-01"
    await ops.close()


async def test_empty_row_values_skip_only_that_check():
    rows = [{"incident_id": "8", "portal_id": "0", "created_on": "",
             "client": "Acme"}]
    br = FakeBrowser({"8": _raw_full("0", "07/09/2026", "Acme")})
    ops = _ops(br, rows)
    assert (await ops.detail("8"))["fields"]["Client Name"] == "Acme"
    await ops.close()
