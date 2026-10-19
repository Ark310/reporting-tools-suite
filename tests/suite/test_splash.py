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


def test_close_fires_on_finished_once_and_start_is_idempotent(qapp):
    from reporting_suite.shell.splash import AnimatedSplash
    s = AnimatedSplash()
    done = []
    s.start(lambda: done.append(1))
    s.start(lambda: done.append(2))
    s.close()
    s.close()
    assert done == [1]


def test_finish_callback_runs_before_window_closes(qapp):
    from PySide6.QtWidgets import QApplication, QWidget
    from reporting_suite.shell.splash import AnimatedSplash
    prev = QApplication.quitOnLastWindowClosed()
    QApplication.setQuitOnLastWindowClosed(True)
    emitted = []
    qapp.lastWindowClosed.connect(lambda: emitted.append(1))
    dummy = QWidget()
    try:
        s = AnimatedSplash()
        s.start(dummy.show)
        s.close()
        assert dummy.isVisible() and emitted == []
    finally:
        dummy.hide()
        QApplication.setQuitOnLastWindowClosed(prev)
        qapp.lastWindowClosed.disconnect()


def test_raising_callback_still_closes_splash_and_logs(qapp, caplog):
    import logging
    from reporting_suite.shell.splash import AnimatedSplash
    s = AnimatedSplash()

    def boom():
        raise RuntimeError("callback failed")
    s.start(boom)
    with caplog.at_level(logging.ERROR, logger="reporting_suite"):
        s.close()
    assert not s.isVisible()
    assert any(r.exc_info and "callback failed" in str(r.exc_info[1]) for r in caplog.records)
