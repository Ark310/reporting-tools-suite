import pytest
from incident_scraper.portal.async_browser import AsyncBrowser
from incident_scraper.portal.tradedesk_login import tradedesk_login_once
from incident_scraper.creds import load_credentials
from incident_scraper.discovery import discover_all

@pytest.mark.live
async def test_discover_all_reaches_full_count():
    base, user, pw = load_credentials()
    br = await AsyncBrowser(headless=True, base=base).open()
    try:
        assert await tradedesk_login_once(br, user, pw)
        pg = await br.new_page()
        rows = await discover_all(pg, base)
        # recon on 2026-07-17 showed ~338 total; allow growth, require a real crawl
        assert len(rows) >= 300
        assert all(r["incident_id"].isdigit() for r in rows)
    finally:
        await br.close()
