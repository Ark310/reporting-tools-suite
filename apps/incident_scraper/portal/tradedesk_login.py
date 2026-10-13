"""Login for portal.contoso.example (Angular SPA). Adapted from
Knowledge Base/scraper/portal/{tradedesk_portal_async,base_portal}.py — verified
working against the same portal during recon (2026-07-17)."""
from __future__ import annotations
import re

def looks_like_login(html: str) -> bool:
    h = (html or "").lower()
    return ("sign in" in h or "/login" in h) and "floating-dropdown" not in h

async def tradedesk_login_once(browser, username: str, password: str) -> bool:
    """Log in once on the shared context; cookie is shared by all tabs."""
    base = browser.base
    page = await browser.new_page()
    try:
        await page.goto(f"{base}/login", wait_until="domcontentloaded")
        await page.get_by_role("textbox", name=re.compile("user", re.I)).fill(username)
        await page.get_by_role("textbox", name=re.compile("pass", re.I)).fill(password)
        await page.get_by_role("button", name=re.compile(r"^\s*sign in\s*$", re.I)).click()
        await page.wait_for_load_state("domcontentloaded")
        await page.wait_for_timeout(2_000)
        return not looks_like_login(await page.content())
    finally:
        await page.close()
