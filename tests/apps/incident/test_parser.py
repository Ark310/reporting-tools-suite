from pathlib import Path
import pytest
from playwright.async_api import async_playwright
from incident_scraper.parser import extract_incident_fields

FIXTURE = Path(__file__).parent / "fixtures" / "incident_detail_fixture.html"

@pytest.fixture
async def page():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, channel="chrome")
        pg = await browser.new_page()
        await pg.set_content(FIXTURE.read_text(encoding="utf-8"))
        yield pg
        await browser.close()

async def test_extract_dropdowns_and_inputs(page):
    raw = await extract_incident_fields(page)
    assert raw["dropdowns"]["Incident Status"] == "Closed"
    assert raw["dropdowns"]["Severity"] == "Minor"
    assert raw["dropdowns"]["Client Name"] == "Sample Client Co"
    assert raw["fields"]["Portal ID"] == "10001"
    assert raw["fields"]["Created Date"] == "01/15/2026"
    assert raw["fields"]["Created By"] == "Test Creator"

async def test_extract_textareas(page):
    raw = await extract_incident_fields(page)
    assert raw["textareas"]["Initial Review Results"] == "Sample initial review note."
    assert "dashboard widgets" in raw["textareas"]["Resolution / Immediate Actions"]

async def test_extract_faults(page):
    raw = await extract_incident_fields(page)
    assert len(raw["faults"]) == 1
    f = raw["faults"][0]
    assert f["marked_by"] == "Sample Reviewer"
    assert f["reason"] == "Negligence"
