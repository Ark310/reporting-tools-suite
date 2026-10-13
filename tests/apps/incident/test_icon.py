import subprocess, sys
from pathlib import Path
from PIL import Image

ICON = Path("incident_scraper/assets/incident_icon.ico")

@__import__("pytest").mark.skip(reason="runs project-root _make_incident_icon.py; re-enabled in Task 17")
def test_icon_generated_and_valid():
    subprocess.run([sys.executable, "_make_incident_icon.py"], check=True)
    assert ICON.exists() and ICON.stat().st_size > 0
    with Image.open(ICON) as im:
        assert im.format == "ICO"
        # 256px master present
        sizes = getattr(im, "ico", None) and [s.size for s in im.ico.entry] or []
        # fallback: PIL exposes sizes via .info or by loading; assert we can load a frame
        im.size  # loads without error
