import pytest
from incident_scraper.portal.async_browser import AsyncBrowser
from incident_scraper.portal.tradedesk_login import tradedesk_login_once
from incident_scraper.creds import load_credentials

@pytest.mark.live
async def test_login_succeeds():
    base, user, pw = load_credentials()
    br = await AsyncBrowser(headless=True, base=base).open()
    try:
        assert await tradedesk_login_once(br, user, pw) is True
    finally:
        await br.close()
