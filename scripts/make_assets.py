"""Generate splash fragments, manifest.json and suite.ico from Contoso-logo.png."""
from pathlib import Path
import json

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "reporting_suite" / "assets"
SRC = ASSETS / "Contoso-logo.png"
OUT = ASSETS / "splash"
OUT.mkdir(parents=True, exist_ok=True)
for old in OUT.glob("frag_*.png"):
    old.unlink()

logo = Image.open(SRC).convert("RGBA")
SCALE = 2                      # fragments are 2x; manifest stays in logical px
W = 420 * SCALE
logo = logo.resize((W, 2 * round(logo.height * W / logo.width / 2)), Image.LANCZOS)
R, C = 3, 4
fw, fh = logo.width // C, logo.height // R
man = []
for r in range(R):
    for c in range(C):
        box = (c * fw, r * fh,
               logo.width if c == C - 1 else (c + 1) * fw,
               logo.height if r == R - 1 else (r + 1) * fh)
        piece = logo.crop(box)
        if piece.getchannel("A").getbbox() is None:   # fully transparent: skip
            continue
        name = f"frag_{r}_{c}.png"
        piece.save(OUT / name)
        man.append({"file": name, "x": box[0] // SCALE, "y": box[1] // SCALE})
(OUT / "manifest.json").write_text(
    json.dumps({"w": logo.width // SCALE, "h": logo.height // SCALE, "scale": SCALE, "frags": man}, indent=1))

# Icon: the logo mark (left part of the wordmark) on a rounded brand square.
src = Image.open(SRC).convert("RGBA")
mark = src.crop((0, 0, round(src.width * 0.26), src.height))
mark = mark.crop(mark.getchannel("A").getbbox())
ico = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
d = ImageDraw.Draw(ico)
d.rounded_rectangle((0, 0, 255, 255), 48, fill="#51639e")
d.rounded_rectangle((22, 22, 233, 233), 34, fill="#ffffff")
mark.thumbnail((170, 170), Image.LANCZOS)
ico.alpha_composite(mark, ((256 - mark.width) // 2, (256 - mark.height) // 2))
ico.save(ASSETS / "suite.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
print(len(man), "fragments")

# Theme glyphs (QSS image: urls). Rendered once here at fixed colours, 2x for high-DPI.
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen  # noqa: E402

THEME = ASSETS / "theme"
THEME.mkdir(parents=True, exist_ok=True)
MUTED = "#6b7480"
GLYPHS = {"arrow_down": ("#6b7480", [(8, 12), (16, 21), (24, 12)]),
          "arrow_up": ("#6b7480", [(8, 21), (16, 12), (24, 21)]),
          "check": ("#ffffff", [(7, 17), (13, 23), (25, 9)])}
for gname, (colour, pts) in GLYPHS.items():
    img = QImage(32, 32, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    g = QPainter(img)
    g.setRenderHint(QPainter.RenderHint.Antialiasing)
    g.setPen(QPen(QColor(colour), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    gp = QPainterPath(QPointF(*pts[0]))
    for x, y in pts[1:]:
        gp.lineTo(x, y)
    g.drawPath(gp)
    g.end()
    img.save(str(THEME / f"{gname}.png"))
print("theme glyphs:", ", ".join(GLYPHS))
