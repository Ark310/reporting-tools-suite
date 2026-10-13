import pytest
from incident_scraper.run import scrape

@pytest.mark.live
async def test_full_scrape_smoke(tmp_path):
    summary = await scrape(tmp_path, "2026-07-17", workers=4)
    assert summary["discovered"] >= 300
    assert summary["failed"] < summary["discovered"] * 0.1  # <10% failures
    assert (tmp_path / "state" / "scraped_incidents.json").exists()
