"""Build the beginner user guide PDF from docs/user-guide/guide.html.

    .venv/Scripts/python scripts/build_guide.py
    .venv/Scripts/python scripts/build_guide.py --preview 1,3,12   # also PNGs of those pages

The guide's pictures come only from docs/user-guide/screens/ (annotated and
blurred). Every picture and the logo are embedded as data URIs, so the PDF is
self-contained. The output name is fixed: reporting_suite/shell/help.py opens it and
build/suite.spec bundles it.

Table-of-contents page numbers: every top-level block (<section class="block">)
starts on a new page. The document is rendered up to each block to count the
pages before it, and those numbers are written into the contents page before
the final render. Page counting reads Chromium's own PDF objects, so no PDF library
is needed.

--preview renders chosen pages to build/out/guide-p<N>.png. It needs pypdfium2,
which is not a suite dependency; point GUIDE_TOOLS at a folder it was installed
into with `pip install --target <folder> pypdfium2`.
"""
from __future__ import annotations

import argparse
import base64
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE_DIR = ROOT / "docs" / "user-guide"
SRC = GUIDE_DIR / "guide.html"
OUT = GUIDE_DIR / "Contoso-Reporting-Suite-User-Guide.pdf"
LOGO = ROOT / "reporting_suite" / "assets" / "Contoso-logo.png"
PREVIEW_DIR = ROOT / "build" / "out"

FOOTER = (
    "<div style=\"width:100%; font-family:'Segoe UI', Arial, sans-serif; font-size:8pt;"
    " color:#5f6b85; text-align:center; padding:0 0.6in;\">"
    "Contoso Reporting Tools Suite v2.0.0 &middot; Developed by Abdul Raqeeb Khatri"
    " &amp; Claude &middot; Page <span class=\"pageNumber\"></span></div>")
MARGIN = {"top": "0.55in", "bottom": "0.7in", "left": "0.6in", "right": "0.6in"}

_SRC_RE = re.compile(r'src="([^"]+)"')
_BLOCK_RE = re.compile(r'<section class="block[^"]*" id="([^"]+)".*?</section>', re.S)
_PAGE_RE = re.compile(rb"/Type\s*/Page(?![a-zA-Z])")


def _data_uri(path: Path) -> str:
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def embed_images(html: str) -> str:
    """Inline every <img src>. Only screens/ and the suite logo are allowed."""
    def swap(m: re.Match) -> str:
        ref = m.group(1)
        if ref.startswith("data:"):
            return m.group(0)
        if "raw-screens" in ref:
            raise SystemExit(f"refusing to embed an unblurred picture: {ref}")
        if ref == "logo" or (GUIDE_DIR / ref).resolve() == LOGO.resolve():   # the real file, so the HTML works too
            path = LOGO
        elif ref.startswith("screens/"):
            path = GUIDE_DIR / ref
        else:
            raise SystemExit(f"unexpected image reference: {ref}")
        if not path.is_file():
            raise SystemExit(f"missing picture: {path}")
        return f'src="{_data_uri(path)}"'
    return _SRC_RE.sub(swap, html)


def count_pages(pdf: bytes) -> int:
    return len(_PAGE_RE.findall(pdf))


def _render(page, html: str) -> bytes:
    page.set_content(html, wait_until="load")
    page.evaluate("document.fonts.ready")
    return page.pdf(format="Letter", print_background=True, display_header_footer=True,
                    header_template="<div></div>", footer_template=FOOTER, margin=MARGIN)


def _prefix(html: str, blocks: list, upto: int) -> str:
    """The document with only the first `upto` blocks (head and styles kept)."""
    keep = {m.start() for m in blocks[:upto]}
    return _BLOCK_RE.sub(lambda m: m.group(0) if m.start() in keep else "", html)


def fill_toc(page, html: str) -> str:
    """Write each block's first page number into the contents.

    Each block's start is measured by rendering the document up to the block
    before it: pagination of a page never depends on what comes after it, so
    the count is exact (rendering a block on its own is not: page breaks can
    land differently once it follows other blocks)."""
    blocks = list(_BLOCK_RE.finditer(html))
    if not blocks:
        raise SystemExit("guide.html has no <section class=\"block\"> blocks")
    start = {blocks[0].group(1): 1}
    for k in range(1, len(blocks)):
        start[blocks[k].group(1)] = count_pages(_render(page, _prefix(html, blocks, k))) + 1
    print(f"  {len(blocks)} blocks; last starts on page {start[blocks[-1].group(1)]}")

    def number(m: re.Match) -> str:
        target = m.group(1)
        if target not in start:
            raise SystemExit(f"contents entry points at an unknown block: {target}")
        return f'<span class="pn" data-for="{target}">{start[target]}</span>'
    return re.sub(r'<span class="pn" data-for="([^"]+)">[^<]*</span>', number, html)


def preview(pages: list[int]) -> None:
    tools = os.environ.get("GUIDE_TOOLS")
    if tools:
        sys.path.insert(0, tools)
    try:
        import pypdfium2 as pdfium
    except ImportError:
        print("  --preview skipped: pypdfium2 not found (set GUIDE_TOOLS)")
        return
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(str(OUT))
    for n in pages:
        if 1 <= n <= len(doc):
            img = doc[n - 1].render(scale=1.6).to_pil()
            target = PREVIEW_DIR / f"guide-p{n:02d}.png"
            img.save(target)
            print(f"  wrote {target.relative_to(ROOT)}")
    doc.close()


def build() -> int:
    from playwright.sync_api import sync_playwright

    html = embed_images(SRC.read_text(encoding="utf-8"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        html = fill_toc(page, html)
        pdf = _render(page, html)
        browser.close()
    OUT.write_bytes(pdf)
    pages = count_pages(pdf)
    print(f"wrote {OUT.relative_to(ROOT)}: {pages} pages, {len(pdf) / 1e6:.1f} MB")
    return pages


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--preview", default="", help="comma-separated page numbers to render as PNG")
    args = ap.parse_args(argv)
    build()
    if args.preview:
        preview([int(p) for p in args.preview.split(",") if p.strip()])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
