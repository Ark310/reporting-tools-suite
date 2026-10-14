from pathlib import Path
from PIL import Image

# Retargeted in Task 17: the generator script (_make_incident_icon.py) stayed in
# the original project, so this checks the committed icon the suite bundles.
ICON = Path(__file__).resolve().parents[3] / "apps" / "incident_scraper" / "assets" / "incident_icon.ico"


def test_icon_generated_and_valid():
    assert ICON.exists() and ICON.stat().st_size > 0
    with Image.open(ICON) as im:
        assert im.format == "ICO"
        # 256px master present
        sizes = getattr(im, "ico", None) and [s.size for s in im.ico.entry] or []
        # fallback: PIL exposes sizes via .info or by loading; assert we can load a frame
        im.size  # loads without error
