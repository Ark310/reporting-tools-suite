"""Render docs/SECURITY-REPORT.md to docs/SECURITY-REPORT.pdf.

    .venv/Scripts/python scripts/build_security_pdf.py

The Markdown becomes styled HTML (the `markdown` package when installed, else the
small converter below, which covers what the report uses: headings, paragraphs,
lists, tables, fenced code, rules, and inline code/bold/italic/links). Chromium
prints it via Playwright `page.pdf` with the same Contoso styling and footer as
the user guide (scripts/build_guide.py).

The PDF is a stand-alone document for readers; it is NOT bundled in the exe
(the app's About dialog opens the Markdown).
"""
from __future__ import annotations

import html as _html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "SECURITY-REPORT.md"
OUT = ROOT / "docs" / "SECURITY-REPORT.pdf"
LOGO = ROOT / "reporting_suite" / "assets" / "Contoso-logo.png"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_guide import FOOTER, MARGIN, _data_uri, count_pages  # noqa: E402

CSS = """
  :root { --brand: #51639e; --deep: #3f4f82; --warm: #de9b6f; --text: #1e2536;
          --muted: #5f6b85; --line: #d9deea; --tint: #eef1f8; }
  html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  body { font-family: 'Segoe UI', Arial, sans-serif; color: var(--text); font-size: 10.5pt;
         line-height: 1.45; margin: 0; }
  .masthead { display: flex; align-items: center; gap: 12pt; margin-bottom: 6pt; }
  .masthead img { height: 34pt; }
  .masthead .kicker { color: var(--warm); font-size: 9.5pt; font-weight: 700;
                      letter-spacing: .14em; text-transform: uppercase; }
  .rule { height: 4px; background: linear-gradient(90deg, var(--brand) 0 70%, var(--warm) 70% 100%);
          border-radius: 2px; margin: 0 0 12pt; }
  h1 { color: var(--deep); font-size: 20pt; line-height: 1.15; margin: 0 0 6pt; font-weight: 650; }
  h2 { color: var(--deep); font-size: 14pt; margin: 16pt 0 5pt; break-after: avoid; font-weight: 650;
       border-bottom: 1px solid var(--line); padding-bottom: 2pt; }
  h3 { color: var(--brand); font-size: 11.5pt; margin: 11pt 0 4pt; break-after: avoid; font-weight: 650; }
  h4 { color: var(--brand); font-size: 10.5pt; margin: 9pt 0 3pt; break-after: avoid; }
  p { margin: 0 0 7pt; }
  a { color: var(--deep); text-decoration: none; }
  ul, ol { margin: 3pt 0 8pt; padding-left: 18pt; }
  li { margin-bottom: 2.5pt; }
  code { font-family: Consolas, 'Cascadia Mono', monospace; font-size: 9.2pt;
         background: var(--tint); padding: 0 3px; border-radius: 3px; overflow-wrap: anywhere; }
  pre { background: var(--tint); border-left: 4px solid var(--brand); border-radius: 6px;
        padding: 6pt 9pt; white-space: pre-wrap; break-inside: avoid; }
  pre code { background: none; padding: 0; }
  hr { border: 0; border-top: 1px solid var(--line); margin: 10pt 0; }
  table { border-collapse: collapse; width: 100%; margin: 4pt 0 10pt; font-size: 9.2pt; }
  th { background: var(--brand); color: #fff; text-align: left; font-weight: 650; }
  th, td { border: 1px solid var(--line); padding: 3pt 5pt; vertical-align: top; }
  tr:nth-child(even) td { background: #f7f8fc; }
  tr { break-inside: avoid; }
"""


# ------------------------------------------------------------ minimal converter
def _inline(text: str) -> str:
    codes: list[str] = []

    def keep(m: re.Match) -> str:
        codes.append(f"<code>{_html.escape(m.group(1), quote=False)}</code>")
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", keep, text)
    text = _html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", text)
    text = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"<em>\1</em>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', text)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)


_LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")


def _cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def _convert(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
        elif s.startswith("```"):
            body = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>" + _html.escape("\n".join(body), quote=False) + "</code></pre>")
        elif re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", s):
            out.append("<hr>")
            i += 1
        elif m := re.match(r"^(#{1,6})\s+(.*)$", s):
            n = len(m.group(1))
            out.append(f"<h{n}>{_inline(m.group(2).rstrip('#').strip())}</h{n}>")
            i += 1
        elif s.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|?[\s:|-]+\|?", lines[i + 1].strip()):
            head = _cells(s)
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(_cells(lines[i]))
                i += 1
            t = ["<table><thead><tr>", *(f"<th>{_inline(c)}</th>" for c in head), "</tr></thead><tbody>"]
            for r in rows:
                t += ["<tr>", *(f"<td>{_inline(c)}</td>" for c in r), "</tr>"]
            out.append("".join(t) + "</tbody></table>")
        elif _LIST_RE.match(line):
            i = _list(lines, i, out)
        else:
            para = [s]
            i += 1
            while i < len(lines) and lines[i].strip() and not _starts_block(lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(f"<p>{_inline(' '.join(para))}</p>")
    return "\n".join(out)


def _starts_block(line: str) -> bool:
    s = line.strip()
    return bool(s.startswith(("```", "#", "|")) or _LIST_RE.match(line)
                or re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", s))


def _list(lines: list[str], i: int, out: list[str]) -> int:
    """A (possibly nested) list starting at lines[i]; returns the next line index."""
    m = _LIST_RE.match(lines[i])
    indent = len(m.group(1))
    tag = "ol" if m.group(2)[0].isdigit() else "ul"
    out.append(f"<{tag}>")
    while i < len(lines):
        m = _LIST_RE.match(lines[i])
        if not m or len(m.group(1)) != indent:
            break
        text = [m.group(3).strip()]
        i += 1
        nested: list[str] = []
        while i < len(lines):
            ln = lines[i]
            if not ln.strip():
                # a blank line continues the item only if indented content follows
                if i + 1 < len(lines) and lines[i + 1].strip() and \
                        len(lines[i + 1]) - len(lines[i + 1].lstrip()) > indent:
                    i += 1
                    continue
                break
            lm = _LIST_RE.match(ln)
            lead = len(ln) - len(ln.lstrip())
            if lm and lead > indent:
                i = _list(lines, i, nested)
                continue
            if lm or lead <= indent and _starts_block(ln):
                break
            if lead <= indent and not text:
                break
            text.append(ln.strip())
            i += 1
        out.append(f"<li>{_inline(' '.join(text))}{''.join(nested)}</li>")
    out.append(f"</{tag}>")
    return i


def to_html(md: str) -> str:
    try:
        import markdown  # type: ignore[import-not-found]
        body = markdown.markdown(md, extensions=["tables", "fenced_code"])
    except ImportError:
        body = _convert(md)
    return ("<!doctype html><html><head><meta charset='utf-8'>"
            f"<title>Security Report</title><style>{CSS}</style></head><body>"
            f"<div class='masthead'><img src='{_data_uri(LOGO)}' alt=''>"
            "<span class='kicker'>Contoso Reporting Tools Suite</span></div>"
            f"<div class='rule'></div>{body}</body></html>")


def build() -> int:
    from playwright.sync_api import sync_playwright

    html = to_html(SRC.read_text(encoding="utf-8"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_content(html, wait_until="load")
        page.emulate_media(media="print")
        pdf = page.pdf(format="Letter", print_background=True, display_header_footer=True,
                       header_template="<div></div>", footer_template=FOOTER, margin=MARGIN)
        browser.close()
    OUT.write_bytes(pdf)
    pages = count_pages(pdf)
    print(f"wrote {OUT.relative_to(ROOT)}: {pages} pages, {len(pdf) / 1e3:.0f} KB")
    return pages


if __name__ == "__main__":
    build()
