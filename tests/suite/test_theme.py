from PySide6.QtGui import QColor, QPalette

from reporting_suite.shell import theme


def test_apply_forces_light_fusion(qapp):
    theme.apply(qapp)
    pal = qapp.palette()
    assert pal.color(QPalette.Base).lightness() > 200
    assert pal.color(QPalette.Window).lightness() > 200
    assert pal.color(QPalette.Text) == QColor(theme.PALETTE["text"])
    # the stylesheet wraps the style in a proxy; drop it to inspect the real base style
    qapp.setStyleSheet("")
    assert qapp.style().objectName().lower() == "fusion"
    qapp.setStyleSheet(theme.stylesheet())


def test_qss_covers_controls():
    qss = theme.stylesheet()
    for token in ("QCheckBox::indicator", "QSplitter::handle", "QDateEdit::drop-down", "QScrollBar"):
        assert token in qss


def test_qss_urls_are_loadable_assets(qapp):
    import re
    from PySide6.QtGui import QImage
    urls = re.findall(r"url\(([^)]+)\)", theme.stylesheet())
    assert urls
    from pathlib import Path
    for u in urls:
        p = Path(u.strip("\"'"))
        assert p.is_file(), u
        assert not QImage(str(p)).isNull(), u


def test_stylesheet_writes_nothing(tmp_path, monkeypatch):
    for k in ("TEMP", "TMP", "TMPDIR"):
        monkeypatch.setenv(k, str(tmp_path))
    import tempfile
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    theme.stylesheet()
    assert list(tmp_path.iterdir()) == []
