from pathlib import Path
import pytest
from playwright.async_api import async_playwright
from incident_scraper.discovery import extract_list_rows

FIXTURE = Path(__file__).parent / "fixtures" / "incidents_list_fixture.html"

@pytest.fixture
async def page():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, channel="chrome")
        pg = await browser.new_page()
        await pg.set_content(FIXTURE.read_text(encoding="utf-8"))
        yield pg
        await browser.close()

async def test_rows_extracted_and_filtered(page):
    rows = await extract_list_rows(page)
    ids = [r["incident_id"] for r in rows]
    assert ids == ["843", "841"]  # non-numeric header row dropped

async def test_full_description_from_title_attr(page):
    rows = await extract_list_rows(page)
    assert rows[0]["description"].endswith("multiple reminders sent.")
    assert rows[0]["portal_id"] == "20001"
    assert rows[0]["created_on"] == "07/13/2026"
    assert rows[1]["created_by"] == "Test Author"
    assert rows[1]["category"] == "QA Issue"
