"""The application palette.

Weekly Time Reports derives its GUI colours from the workbook's openpyxl ARGB
constants, so the window and the workbook cannot disagree about Contoso's
colour. This app writes a CSV rather than a workbook, so there is no ARGB
source to derive from — these values are stated here, and this module is the
one definition of them. No hex literal belongs anywhere else in the app.

The suite's global QSS (reporting_suite/shell/theme.py) styles every widget; the Qt
panel reads only the semantic colours below (OK, ERROR, MUTED, LOG_*). The Tk
theme builder that used to live here went with the Tk GUI.
"""
from __future__ import annotations

BRAND = "#51639e"
BRAND_DEEP = "#3f4f82"
WARM = "#de9b6f"          # accent: the progress bar
HEADER_BG = "#f7f8fb"     # near-white, so the logo's dark navy ink reads
BORDER = "#d4d8e4"
SURFACE = "#eceef5"       # muted fill: progress trough, scrollbar
PAPER = "#ffffff"         # the white ground most widgets sit on
INK = "#1a1a1a"           # default foreground text
MUTED = "#5a6070"
OK = "#1e7a4a"            # confirmation lines
ERROR = "#9c0006"         # matches the workbook's red text in the sibling app
LOG_ERROR = "#aa0000"     # log pane error lines (Tk gui.py's "#a00")
LOG_WARNING = "#b07000"   # log pane warning lines
NOTICE_BG = "#fbf1ea"     # warm notice banner ground (matches the suite welcome banner)

# --- type scale -------------------------------------------------------------
# Five steps, each a clear jump rather than a 1px nudge, so hierarchy reads
# from size before weight. Nothing below CAPTION for real content.
TITLE_PX = 21
HEADING_PX = 16
BODY_PX = 14
CAPTION_PX = 12
MICRO_PX = 11

LOGO_HEIGHT = 40          # masthead logo, in pixels

# --- spacing ----------------------------------------------------------------
# One 4px base unit, so padding has a rhythm instead of a per-widget guess.
UNIT = 4
TIGHT = UNIT              # 4  — inside a control
SNUG = UNIT * 2           # 8  — between related controls
ROOMY = UNIT * 3          # 12 — between groups
LOOSE = UNIT * 4          # 16 — between sections

FONT_FAMILY = "Segoe UI"


def font(size_px: int, weight: str = "normal") -> tuple[str, int, str]:
    """A Tk font spec at a pixel size.

    Tk reads a NEGATIVE size as pixels and a positive one as points, so the
    negation is what makes the px scale above mean what it says.
    """
    return (FONT_FAMILY, -size_px, weight)
