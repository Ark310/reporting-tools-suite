"""Incident list discovery: click the All filter, maximize page size, paginate,
and collect list-level fields (incl. full description from each row's title attr)."""
from __future__ import annotations
import logging
import re

log = logging.getLogger("incident_scraper")

_ROWS_JS = r"""
() => {
  const norm = s => (s || '').replace(/\s+/g, ' ').trim();
  const rows = [];
  document.querySelectorAll('table tbody tr').forEach(tr => {
    const cells = Array.from(tr.querySelectorAll('td'));
    if (!cells.length) return;
    const btn = cells[0].querySelector('button');
    const id = norm(btn ? btn.textContent : cells[0].textContent);
    const cell = i => cells[i] ? norm(cells[i].getAttribute('title') || cells[i].textContent) : '';
    rows.push({
      incident_id: id,
      description: cells[1] ? norm(cells[1].getAttribute('title') || cells[1].textContent) : '',
      portal_id: cell(2), client: cell(3), created_by: cell(4),
      created_on: cell(5), severity: cell(6), category: cell(7), assigned_to: cell(8),
    });
  });
  return rows.filter(r => /^\d+$/.test(r.incident_id));
}
"""

async def extract_list_rows(page) -> list[dict]:
    return await page.evaluate(_ROWS_JS)

async def _click_all_tab(page) -> None:
    for loc in (
        page.get_by_role("button", name=re.compile(r"^\s*All\b", re.I)),
        page.locator("xpath=//*[self::button or self::a or self::li]"
                     "[starts-with(normalize-space(.), 'All')]"),
    ):
        try:
            if await loc.count():
                await loc.first.click()
                await page.wait_for_timeout(1200)
                return
        except Exception:
            continue

async def _set_page_size_100(page) -> None:
    try:
        sel = page.locator("select").first
        if await sel.count():
            await sel.select_option("100")
            await page.wait_for_timeout(1200)
    except Exception:
        pass

_ALL_TOTAL_JS = r"""
() => {
  for (const e of document.querySelectorAll('button, a, li, [role=tab]')) {
    const m = (e.textContent || '').match(/\bAll\s+(\d+)\b/i);
    if (m) return parseInt(m[1], 10);
  }
  return 0;
}
"""

async def _all_total(page) -> int:
    """Authoritative incident count from the 'All NNN' tab (0 if not found)."""
    try:
        return int(await page.evaluate(_ALL_TOTAL_JS))
    except Exception:
        return 0

async def _next_page(page) -> bool:
    for loc in (
        page.get_by_role("button", name=re.compile(r"next", re.I)),
        page.locator("[aria-label='Next']"),
        page.locator("li.next a, a[rel='next']"),
    ):
        try:
            if await loc.count():
                el = loc.first
                if await el.is_enabled():
                    await el.click()
                    return True
        except Exception:
            continue
    return False

async def discover_all(page, base: str) -> list[dict]:
    await page.goto(f"{base.rstrip('/')}/timeledger/incidents",
                    wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    await _click_all_tab(page)
    await _set_page_size_100(page)
    target = await _all_total(page)            # authoritative total from the All tab
    seen: dict[str, dict] = {}
    stagnant = 0
    for page_no in range(1, 61):                # hard safety cap on page count
        before = len(seen)
        for r in await extract_list_rows(page):
            seen[r["incident_id"]] = r
        log.info("  list page %d: %d incidents collected%s", page_no, len(seen),
                 f" of {target}" if target else "")
        if target and len(seen) >= target:
            break
        stagnant = stagnant + 1 if len(seen) == before else 0
        if stagnant >= 3:                       # tolerate a transient empty render
            break
        if not await _next_page(page):
            break
        await page.wait_for_timeout(800)
    if target and len(seen) < target:
        log.warning("discovery collected %d of %d incidents (All-tab total) - "
                    "possible incomplete crawl", len(seen), target)
    return [seen[k] for k in sorted(seen, key=int)]
