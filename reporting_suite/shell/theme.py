"""Brand palette and global QSS."""
import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPalette, QPen

PALETTE = {"brand": "#51639e", "brand_deep": "#3f4f82", "warm": "#de9b6f",
           "bg": "#eef1f7", "text": "#1e2536", "muted": "#6b7480", "border": "#cdd3e3",
           "surface": "#ffffff", "stripe": "#f7f8fb", "header": "#e4e8f2",
           "ok": "#3f8f5b"}


_ICON_CACHE: dict = {}


def _icon(kind: str, color: str) -> str:
    """Render a small glyph (down/up arrow, check) to a PNG in the temp dir; return a QSS-safe path."""
    key = (kind, color)
    if key not in _ICON_CACHE:
        d = Path(tempfile.gettempdir()) / "reporting_suite_theme"
        d.mkdir(exist_ok=True)
        path = d / f"{kind}_{color.lstrip('#')}.png"
        img = QImage(32, 32, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        g = QPainter(img)
        g.setRenderHint(QPainter.Antialiasing)
        g.setPen(QPen(QColor(color), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        pts = {"down": [(8, 12), (16, 21), (24, 12)], "up": [(8, 21), (16, 12), (24, 21)],
               "check": [(7, 17), (13, 23), (25, 9)]}[kind]
        path_ = QPainterPath(QPointF(*pts[0]))
        for x, y in pts[1:]:
            path_.lineTo(x, y)
        g.drawPath(path_)
        g.end()
        img.save(str(path))
        _ICON_CACHE[key] = path.as_posix()
    return _ICON_CACHE[key]


def stylesheet() -> str:
    p = PALETTE
    return f"""
    QWidget {{ color: {p['text']}; font-family: 'Segoe UI'; font-size: 10pt; }}
    QMainWindow, QDialog {{ background: {p['bg']}; }}
    QTabWidget::pane {{ border: 1px solid {p['border']}; border-radius: 8px; background: {p['surface']}; top: -1px; }}
    QTabBar {{ background: transparent; }}
    QTabBar::tab {{ padding: 8px 16px; margin-right: 2px; color: {p['muted']}; background: transparent; border-bottom: 3px solid transparent; }}
    QTabBar::tab:selected {{ color: {p['brand_deep']}; border-bottom: 3px solid {p['brand']}; font-weight: 600; }}
    QTabBar::tab:hover {{ color: {p['brand']}; }}
    QPushButton {{ background: {p['brand']}; color: white; border: none; border-radius: 6px; padding: 6px 14px; }}
    QPushButton:hover {{ background: {p['brand_deep']}; }}
    QPushButton:disabled {{ background: #b7bfd6; color: #eef1f7; }}
    QPushButton[secondary="true"] {{ background: {p['surface']}; color: {p['brand_deep']}; border: 1px solid {p['brand']}; }}
    QPushButton[secondary="true"]:hover {{ background: {p['header']}; }}
    QPushButton[link="true"] {{ background: transparent; color: {p['brand']}; padding: 2px 0; text-align: left; }}
    QPushButton[link="true"]:hover {{ color: {p['brand_deep']}; text-decoration: underline; }}
    QPushButton[link="true"]:disabled {{ background: transparent; color: #b7bfd6; }}
    QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
        background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 3px 6px;
        min-height: 22px; selection-background-color: {p['brand']}; selection-color: white; }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border: 1px solid {p['brand']}; }}
    QDateEdit, QComboBox {{ padding-right: 24px; min-width: 6em; }}
    QSpinBox, QDoubleSpinBox {{ padding-right: 22px; }}
    QDateEdit::drop-down, QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right;
        width: 20px; border: none; border-left: 1px solid {p['border']}; }}
    QDateEdit::down-arrow, QComboBox::down-arrow {{ image: url({_icon('down', p['muted'])}); width: 12px; height: 12px; }}
    QComboBox QAbstractItemView {{ background: {p['surface']}; border: 1px solid {p['border']};
        selection-background-color: {p['brand']}; selection-color: white; outline: 0; }}
    QCheckBox, QRadioButton {{ spacing: 6px; background: transparent; }}
    QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {p['border']};
        background: white; border-radius: 4px; }}
    QRadioButton::indicator {{ border-radius: 9px; }}
    QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{
        width: 18px; border: none; border-left: 1px solid {p['border']}; background: transparent; }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({_icon('up', p['muted'])}); width: 10px; height: 10px; }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({_icon('down', p['muted'])}); width: 10px; height: 10px; }}
    QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border: 1px solid {p['brand']}; }}
    QCheckBox::indicator:checked {{ background-color: {p['brand']}; border: 1px solid {p['brand']};
        image: url({_icon('check', '#ffffff')}); }}
    QRadioButton::indicator:checked {{ background-color: {p['brand']}; border: 3px solid white;
        outline: 1px solid {p['brand']}; }}
    QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ background: {p['header']}; }}
    QScrollArea, QAbstractScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QTableView, QTreeView, QListView, QPlainTextEdit, QTextEdit {{ background: {p['surface']}; }}
    QFrame[frameShape="6"], QFrame[frameShape="1"] {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 6px; }}
    QFrame[frameShape="6"] QLabel, QFrame[frameShape="1"] QLabel {{ background: transparent; border: none; }}
    QSplitter::handle {{ background: {p['border']}; }}
    QSplitter::handle:horizontal {{ width: 1px; }}
    QSplitter::handle:vertical {{ height: 1px; }}
    QMenuBar {{ background: {p['surface']}; color: {p['text']}; }}
    QMenuBar::item:selected {{ background: {p['header']}; }}
    QMenu {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['border']}; }}
    QMenu::item {{ padding: 5px 22px; }}
    QMenu::item:selected {{ background: {p['brand']}; color: white; }}
    QMenu::separator {{ height: 1px; background: {p['border']}; margin: 4px 8px; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
    QScrollBar::handle {{ background: {p['border']}; border-radius: 4px; min-height: 24px; min-width: 24px; }}
    QScrollBar::handle:hover {{ background: {p['muted']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; background: none; border: none; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QTableView, QTreeView, QListView {{ background: {p['surface']}; alternate-background-color: {p['stripe']};
        border: 1px solid {p['border']}; border-radius: 6px; gridline-color: {p['border']}; }}
    QHeaderView::section {{ background: {p['header']}; color: {p['brand_deep']}; padding: 4px 6px; border: none; font-weight: 600; }}
    QProgressBar {{ border: 1px solid {p['border']}; border-radius: 6px; background: {p['surface']}; text-align: center; }}
    QProgressBar::chunk {{ background: {p['warm']}; border-radius: 5px; }}
    QGroupBox {{ border: 1px solid {p['border']}; border-radius: 8px; margin-top: 14px; padding: 8px; background: {p['surface']}; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: {p['brand_deep']}; font-weight: 600; }}
    QToolTip {{ background: {p['text']}; color: white; border: none; padding: 4px 8px; }}
    QFrame[card="true"] {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 12px; }}
    QFrame[card="true"] QLabel {{ background: transparent; border: none; }}
    QFrame#header {{ background: {p['surface']}; border-bottom: 1px solid {p['border']}; }}
    QFrame#header QLabel {{ background: transparent; }}
    QFrame#header QLabel[pill="true"] {{ background: {p['header']}; }}
    QLabel[pill="true"] {{ background: {p['header']}; color: {p['brand_deep']}; border-radius: 10px; padding: 2px 10px; font-size: 9pt; font-weight: 600; }}
    QWidget#homeRoot, QScrollArea#homeScroll {{ background: {p['surface']}; border: none; }}
    """


def build_palette() -> QPalette:
    p = PALETTE
    pal = QPalette()
    muted = QColor(p["muted"])
    greys = {QPalette.Light: "#ffffff", QPalette.Midlight: "#e9ecf3", QPalette.Mid: "#b7bfd6",
             QPalette.Dark: "#8d96ad", QPalette.Shadow: "#6b7480"}
    for group in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
        dis = group == QPalette.Disabled
        txt = muted if dis else QColor(p["text"])
        for role, col in ((QPalette.Window, p["bg"]), (QPalette.Base, p["surface"]),
                          (QPalette.AlternateBase, p["stripe"]), (QPalette.Button, p["surface"]),
                          (QPalette.Highlight, "#b7bfd6" if dis else p["brand"]),
                          (QPalette.HighlightedText, "#ffffff"),
                          (QPalette.ToolTipBase, p["text"]), (QPalette.ToolTipText, "#ffffff"),
                          (QPalette.Link, p["brand"]), (QPalette.LinkVisited, p["brand_deep"]),
                          *greys.items()):
            pal.setColor(group, role, QColor(col))
        for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
            pal.setColor(group, role, txt)
        pal.setColor(group, QPalette.PlaceholderText, muted)
    return pal


def apply(app) -> None:
    app.setStyle("Fusion")
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme") and hasattr(Qt, "ColorScheme"):
        hints.setColorScheme(Qt.ColorScheme.Light)
    app.setPalette(build_palette())
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(stylesheet())
