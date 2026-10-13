"""Brand palette and global QSS."""
from PySide6.QtGui import QFont

PALETTE = {"brand": "#51639e", "brand_deep": "#3f4f82", "warm": "#de9b6f",
           "bg": "#eef1f7", "text": "#1e2536", "muted": "#6b7480", "border": "#cdd3e3",
           "surface": "#ffffff", "stripe": "#f7f8fb", "header": "#e4e8f2",
           "ok": "#3f8f5b"}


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
        background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 4px 6px; }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border: 1px solid {p['brand']}; }}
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


def apply(app) -> None:
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(stylesheet())
