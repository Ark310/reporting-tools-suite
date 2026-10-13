import json
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QLabel

from reporting_suite import credit


def test_splash_shows_credit_and_finishes(qapp):
    from reporting_suite.shell.splash import AnimatedSplash, TOTAL_MS
    s = AnimatedSplash()
    done = []
    s.start(lambda: done.append(1))
    texts = [l.text() for l in s.findChildren(QLabel)]
    assert credit.CREDIT in texts and "v2.0.0" in " ".join(texts)
    loop = QEventLoop()
    QTimer.singleShot(TOTAL_MS + 800, loop.quit)
    loop.exec()
    assert done == [1]


def test_manifest_skips_empty_fragments_and_icon_sizes():
    from PIL import Image
    assets = Path(__file__).resolve().parents[2] / "reporting_suite" / "assets"
    man = json.loads((assets / "splash" / "manifest.json").read_text())
    assert man["frags"] and all(
        Image.open(assets / "splash" / f["file"]).getchannel("A").getbbox()
        for f in man["frags"])
    sizes = set(Image.open(assets / "suite.ico").info["sizes"])
    assert {(s, s) for s in (16, 24, 32, 48, 64, 128, 256)} <= sizes
