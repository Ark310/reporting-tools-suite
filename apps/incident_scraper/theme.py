"""Contoso brand theme (palette + app-wide QSS). Vendored from the KB scraper;
asset_path resolves to this package's assets/ (or sys._MEIPASS/assets when frozen).
Import-light (PySide6 + stdlib only)."""
from __future__ import annotations
import sys
from pathlib import Path

PALETTE = {
    "brand": "#51639e", "brand_deep": "#3f4f82", "warm": "#de9b6f",
    "bg": "#eef1f7", "surface": "#ffffff", "surface_2": "#f6f8fc",
    "border": "#dfe4ee", "text": "#1e2536", "muted": "#6b7480",
}
FONT_STACK = "'Segoe UI', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"

def asset_path(name: str) -> "Path | None":
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS) / "assets"
    else:
        base = Path(__file__).parent / "assets"
    p = base / name
    return p if p.exists() else None

def app_stylesheet() -> str:
    P = PALETTE
    return f"""
    QWidget {{ background: {P['bg']}; color: {P['text']}; font-family: {FONT_STACK}; font-size: 13px; }}
    QGroupBox {{ background: {P['surface']}; border: 1px solid {P['border']}; border-radius: 8px; margin-top: 8px; padding: 8px; }}
    QPlainTextEdit, QLineEdit, QTableWidget, QSpinBox, QComboBox {{ background: {P['surface']}; border: 1px solid {P['border']}; border-radius: 6px; }}
    QHeaderView::section {{ background: {P['surface_2']}; color: {P['muted']}; border: 0; padding: 6px; }}
    QPushButton {{ background: {P['surface']}; border: 1px solid {P['border']}; border-radius: 6px; padding: 6px 12px; }}
    QPushButton:hover {{ border-color: {P['brand']}; }}
    QPushButton#PrimaryButton {{ background: {P['brand']}; color: white; border: 0; font-weight: bold; }}
    QPushButton#PrimaryButton:hover {{ background: {P['brand_deep']}; }}
    QProgressBar {{ border: 0; background: #e4e8f2; border-radius: 6px; height: 10px; text-align: center; }}
    QProgressBar::chunk {{ background: {P['brand']}; border-radius: 6px; }}
    QLabel#Pill {{ background: {P['surface_2']}; color: {P['brand']}; border: 1px solid {P['border']};
                   border-radius: 9px; padding: 1px 8px; font-size: 11px; font-weight: bold; }}
    QLabel#H1 {{ font-size: 16px; font-weight: bold; color: {P['brand_deep']}; }}
    QLabel#H2 {{ font-size: 13px; font-weight: bold; color: {P['brand_deep']}; }}
    QLabel#Hint {{ color: {P['muted']}; font-size: 11px; }}
    QFrame#Card {{ background: {P['surface']}; border: 1px solid {P['border']};
                   border-radius: 8px; padding: 6px; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px;
                        color: {P['muted']}; font-weight: bold; }}
    QPlainTextEdit#LogPane {{ font-family: Consolas, 'Cascadia Mono', monospace;
                              font-size: 12px; padding: 6px; }}
    QPushButton:focus, QComboBox:focus, QRadioButton:focus {{ border: 1px solid {P['brand']}; }}
    QSplitter::handle {{ background: {P['border']}; width: 3px; }}
    """
