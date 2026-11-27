"""Blur and annotate the raw user-guide screenshots (Task 20).

Reads docs/user-guide/raw-screens/<id>.png + <id>.json (from capture_screens.py)
and docs/user-guide/callouts.yaml, then writes docs/user-guide/screens/<id>.png
and <id>.legend.json (callout number -> label).

1. Every "blur" rect in the JSON gets a Gaussian blur of radius >= 12 (applied
   twice, so even large text is unreadable).
2. The screenshot is framed on a light margin, so callouts near an edge have room.
3. Numbered callouts: 28 px brand-colour (#51639e) circles with a white bold
   number, and warm (#de9b6f) arrows towards the centre of the target rect,
   stopping just inside its edge so the arrow never covers what it points at.
   A circle sits outside its target ("side": right/left/below/above, or an
   explicit "at": [x, y] in screenshot coordinates).

Usage:  .venv/Scripts/python scripts/annotate.py [screen-id ...]
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "user-guide"
RAW = GUIDE / "raw-screens"
OUT = GUIDE / "screens"
CALLOUTS = GUIDE / "callouts.yaml"

BLUR_RADIUS = 14            # the brief's minimum is 12
BRAND = "#51639e"
WARM = "#de9b6f"
MARGIN = 44
FRAME_BG = "#f3f5fa"
FRAME_LINE = "#c9cfdc"
DIAMETER = 28
GAP = 26                    # circle edge to target edge


def font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    for name in (("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def blur_regions(img: Image.Image, rects: list) -> Image.Image:
    for x, y, w, h in rects:
        box = (max(0, x), max(0, y), min(img.width, x + w), min(img.height, y + h))
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        region = img.crop(box)
        for _ in range(2):
            region = region.filter(ImageFilter.GaussianBlur(BLUR_RADIUS))
        img.paste(region, box)
    return img


def _overlaps_circle(c, placed) -> bool:
    return any(math.hypot(c[0] - p[0], c[1] - p[1]) < DIAMETER + 6 for p in placed)


def _inside(c, rect) -> bool:
    x, y, w, h = rect
    r = DIAMETER / 2 + 4
    return x - r < c[0] < x + w + r and y - r < c[1] < y + h + r


def place(rect, side, size, placed, avoid) -> tuple[float, float]:
    """Circle centre outside `rect` (screenshot coords), clear of other circles."""
    x, y, w, h = rect
    W, H = size
    off = GAP + DIAMETER / 2
    order = [side] if side else []
    order += [s for s in ("right", "left", "below", "above") if s not in order]
    best = None
    for s in order:
        for shift in (0, -DIAMETER - 8, DIAMETER + 8, -2 * DIAMETER, 2 * DIAMETER):
            if s == "right":
                c = (x + w + off, y + h / 2 + shift)
            elif s == "left":
                c = (x - off, y + h / 2 + shift)
            elif s == "below":
                c = (x + w / 2 + shift, y + h + off)
            else:
                c = (x + w / 2 + shift, y - off)
            lo = -MARGIN + DIAMETER / 2 + 2
            in_canvas = lo <= c[0] <= W - lo and lo <= c[1] <= H - lo
            if not in_canvas or _overlaps_circle(c, placed):
                continue
            clash = sum(_inside(c, r) for r in avoid)
            if clash == 0:
                return c
            if best is None or clash < best[0]:
                best = (clash, c)
        if side:                           # an asked-for side wins over tidiness
            if best is not None:
                return best[1]
    if best is not None:
        return best[1]
    return (min(max(x + w + off, 20), W - 20), min(max(y + h / 2, 20), H - 20))


def arrow_end(c, rect) -> tuple[float, float]:
    """Where the line from c towards the rect centre enters the rect, plus a little."""
    x, y, w, h = rect
    cx, cy = x + w / 2, y + h / 2
    dx, dy = cx - c[0], cy - c[1]
    dist = math.hypot(dx, dy) or 1.0
    # parametric entry t into the rect along c -> centre
    ts = []
    for edge, d, o in ((x, dx, c[0]), (x + w, dx, c[0]), (y, dy, c[1]), (y + h, dy, c[1])):
        if d:
            t = (edge - o) / d
            if 0 <= t <= 1:
                px, py = c[0] + t * dx, c[1] + t * dy
                if x - 0.5 <= px <= x + w + 0.5 and y - 0.5 <= py <= y + h + 0.5:
                    ts.append(t)
    t = min(ts) if ts else 1.0
    inset = min(8.0, max(w, h) / 4)
    t = min(1.0, t + inset / dist)
    return (c[0] + t * dx, c[1] + t * dy)


def draw_arrow(d: ImageDraw.ImageDraw, a, b) -> None:
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    start = (a[0] + math.cos(ang) * (DIAMETER / 2 + 2), a[1] + math.sin(ang) * (DIAMETER / 2 + 2))
    head = 13
    base = (b[0] - math.cos(ang) * head * 0.8, b[1] - math.sin(ang) * head * 0.8)
    if math.hypot(base[0] - start[0], base[1] - start[1]) > 2:
        d.line([start, base], fill="white", width=7)
        d.line([start, base], fill=WARM, width=4)
    pts = [b]
    for da in (2.65, -2.65):
        pts.append((b[0] + head * math.cos(ang + da), b[1] + head * math.sin(ang + da)))
    d.polygon(pts, fill=WARM, outline="white")


def draw_circle(d: ImageDraw.ImageDraw, c, n: int) -> None:
    r = DIAMETER / 2
    d.ellipse([c[0] - r - 2, c[1] - r - 2, c[0] + r + 2, c[1] + r + 2], fill="white")
    d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=BRAND)
    d.text(c, str(n), fill="white", font=font(16), anchor="mm")


def annotate(sid: str, spec: dict) -> Path:
    meta = json.loads((RAW / f"{sid}.json").read_text(encoding="utf-8"))
    raw = Image.open(RAW / f"{sid}.png").convert("RGBA")
    bg = Image.new("RGBA", raw.size, spec.get("background", "#ffffff"))
    shot = Image.alpha_composite(bg, raw).convert("RGB")
    shot = blur_regions(shot, meta["blur"])

    W, H = shot.size

    rects = meta["rects"]
    callouts = spec.get("callouts", [])
    if not 3 <= len(callouts) <= 8:
        print(f"  note: {sid} has {len(callouts)} callouts (aim for 3-8)")
    targets = []
    for co in callouts:
        t = co["target"]
        if isinstance(t, list):
            r = t
        elif t in rects:
            r = rects[t]
        else:
            raise KeyError(f"{sid}: no rect named {t!r}; have {sorted(rects)}")
        targets.append(r)

    placed, legend = [], {}
    for n, (co, r) in enumerate(zip(callouts, targets), 1):
        at = co.get("at")
        if at and -MARGIN <= at[0] <= W + MARGIN and -MARGIN <= at[1] <= H + MARGIN:
            c = tuple(at)                  # an exact spot, unless the screen has since changed size
        else:
            c = place(r, co.get("side"), (W, H), placed, targets)
        placed.append(c)
        legend[str(n)] = co["label"]
    # The frame grows wherever a number sits outside the screenshot, so no callout is ever cut off.
    reach = DIAMETER / 2 + 8
    left = max(MARGIN, int(math.ceil(reach - min([c[0] for c in placed] or [0]))))
    top = max(MARGIN, int(math.ceil(reach - min([c[1] for c in placed] or [0]))))
    right = max(MARGIN, int(math.ceil(max([c[0] for c in placed] or [0]) + reach - W)))
    bottom = max(MARGIN, int(math.ceil(max([c[1] for c in placed] or [0]) + reach - H)))
    canvas = Image.new("RGB", (left + W + right, top + H + bottom), FRAME_BG)
    canvas.paste(shot, (left, top))
    d = ImageDraw.Draw(canvas)
    d.rectangle([left - 1, top - 1, left + W, top + H], outline=FRAME_LINE)
    shift = lambda p: (p[0] + left, p[1] + top)        # noqa: E731
    for c, r in zip(placed, targets):
        x, y, w, h = r
        if not (x <= c[0] <= x + w and y <= c[1] <= y + h):    # a number inside its target needs no arrow
            rr = [r[0] + left, r[1] + top, r[2], r[3]]
            draw_arrow(d, shift(c), arrow_end(shift(c), rr))
    for n, c in enumerate(placed, 1):
        draw_circle(d, shift(c), n)

    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{sid}.png"
    canvas.save(out, optimize=True)
    (OUT / f"{sid}.legend.json").write_text(
        json.dumps({"id": sid, "title": spec.get("title", sid), "callouts": legend},
                   indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def main(argv: list[str]) -> int:
    specs = yaml.safe_load(CALLOUTS.read_text(encoding="utf-8")) or {}
    wanted = argv or list(specs)
    for sid in wanted:
        if not (RAW / f"{sid}.png").is_file():
            print(f"  skip {sid}: no raw capture")
            continue
        out = annotate(sid, specs.get(sid, {}))
        print(f"  wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
