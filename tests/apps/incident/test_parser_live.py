import re
import pytest
from incident_scraper.portal.async_browser import AsyncBrowser
from incident_scraper.portal.tradedesk_login import tradedesk_login_once
from incident_scraper.creds import load_credentials
from incident_scraper.parser import extract_incident_fields
from incident_scraper.models import build_incident

_STATUSES = {"New", "In Progress", "Investigating", "Review", "Closed"}

@pytest.mark.live
async def test_incident_837_extracts_valid_shapes():
    """Verify the parser extracts the three field TYPES correctly against the
    real SPA (disabled input, dropdown span, date parsing) by asserting SHAPE,
    not specific values — avoids committing real incident/customer data."""
    base, user, pw = load_credentials()
    br = await AsyncBrowser(headless=True, base=base).open()
    try:
        assert await tradedesk_login_once(br, user, pw)
        pg = await br.new_page()
        await pg.goto(f"{base}/timeledger/incidents/837", wait_until="domcontentloaded")
        await pg.wait_for_timeout(3500)
        raw = await extract_incident_fields(pg)
        rec = build_incident(raw, {"incident_id": "837"})
        # input field extracted (numeric portal id)
        assert rec["portal_id"] and rec["portal_id"].isdigit()
        # dropdown extracted (valid status enum)
        assert rec["status"] in _STATUSES
        # dropdown extracted (non-empty category)
        assert rec["category"]
        # date input extracted + normalized to ISO
        assert re.match(r"^\d{4}-\d{2}-\d{2}$", rec["created_date"] or "")
        # another input field extracted (non-empty), value not asserted (PII)
        assert isinstance(rec["created_by"], str) and rec["created_by"].strip()
    finally:
        await br.close()
