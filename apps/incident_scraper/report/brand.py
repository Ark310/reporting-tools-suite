"""Contoso brand tokens (single source for both writers)."""
PALETTE = {
    "brand": "#51639e", "brand_deep": "#3f4f82", "warm": "#de9b6f",
    "bg": "#eef1f7", "surface": "#ffffff", "surface_2": "#f6f8fc",
    "border": "#dfe4ee", "text": "#1e2536", "muted": "#6b7480",
    "pos": "#3f8f5b", "neg": "#c0504d", "neutral": "#9aa3b2",
}
FONT_STACK = "'Segoe UI', system-ui, -apple-system, Segoe, Roboto, Helvetica, Arial, sans-serif"

from datetime import datetime


def friendly_stamp(iso: str) -> str:
    """'2026-07-27T10:54:11' -> 'Mon 27 Jul 2026, 10:54 AM'.

    Built field by field rather than with a single strftime because %d and %I
    both zero-pad and stripping that with a blanket replace also mangles the day.
    Returns the input unchanged if it is not a parseable timestamp.
    """
    try:
        dt = datetime.fromisoformat(str(iso))
    except Exception:
        return str(iso)
    hour = dt.strftime("%I").lstrip("0") or "12"
    return (f"{dt.strftime('%a')} {dt.day} {dt.strftime('%b')} {dt.year}, "
            f"{hour}:{dt.strftime('%M %p')}")
