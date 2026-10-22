"""Contoso brand colours and asset lookup. Vendored from the KB scraper;
asset_path resolves to this package's assets/ (or the bundle's merged assets/ when frozen: reporting_suite.shell.paths).
Import-light (PySide6 + stdlib only).

In the Contoso Reporting Suite the app-wide stylesheet that used to live here is
gone: the suite theme (reporting_suite.shell.theme) styles every tab. The colour
constants stay for the few inline colours the app sets itself."""
from __future__ import annotations
from pathlib import Path

PALETTE = {
    "brand": "#51639e", "brand_deep": "#3f4f82", "warm": "#de9b6f",
    "bg": "#eef1f7", "surface": "#ffffff", "surface_2": "#f6f8fc",
    "border": "#dfe4ee", "text": "#1e2536", "muted": "#6b7480",
}
FONT_STACK = "'Segoe UI', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"

def asset_path(name: str) -> "Path | None":
    from reporting_suite.shell.paths import bundled_assets, is_frozen
    if is_frozen():
        base = bundled_assets()
    else:
        base = Path(__file__).parent / "assets"
    p = base / name
    return p if p.exists() else None
