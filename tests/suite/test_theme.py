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
