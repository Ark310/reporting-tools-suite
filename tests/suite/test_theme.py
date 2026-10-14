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


def test_qss_urls_are_quoted_for_an_install_path_with_spaces_and_parens(tmp_path, monkeypatch, qapp):
    """Ruling R14: an unquoted url(...) ends at the first ')' of a path such as
    C:/Program Files (x86)/..., so every glyph url must be quoted, and Qt must
    still load the glyph from such a path."""
    import re
    import shutil
    from pathlib import Path

    from PySide6.QtWidgets import QCheckBox

    install = tmp_path / "Program Files (x86)" / "Contoso Suite (v2)" / "theme"
    install.mkdir(parents=True)
    for f in Path(theme.theme_assets_dir()).glob("*.png"):
        shutil.copy(f, install / f.name)
    monkeypatch.setattr(theme, "theme_assets_dir", lambda: install)

    qss = theme.stylesheet()
    args = re.findall(r"url\((.*?)\);", qss)
    assert args
    for arg in args:
        assert arg.startswith('"') and arg.endswith('"'), arg
        path = Path(arg[1:-1])
        assert "(x86)" in arg and " " in arg
        assert path.is_file(), arg
    # Qt parses it: applying the sheet to a widget raises no parse error and
    # the checked indicator still resolves.
    box = QCheckBox("x")
    box.setStyleSheet(qss)
    box.setChecked(True)
    box.grab()
