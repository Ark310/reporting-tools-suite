"""The user guide quotes the app word for word.

docs/user-guide/guide.html marks every on-screen label it quotes as
<b class="ui">…</b> and every app message as <span class="msg">…</span>. Each one
must appear in the app's own source (apps/ and reporting_suite/, tests excluded):

* as part of a string literal (implicitly concatenated literals count as one), or
* as a whole f-string, where each {…} matches any text (the guide writes those
  parts as ‹placeholders›).

Whitespace is compared collapsed, and a Qt "&&" (a literal & in a label) reads as
"&". The guide must also use every annotated screenshot exactly once, with one
legend line per numbered callout, and never an unblurred raw screenshot.
"""
from __future__ import annotations

import ast
import html
import json
import re
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GUIDE_DIR = ROOT / "docs" / "user-guide"
GUIDE = GUIDE_DIR / "guide.html"
PDF = GUIDE_DIR / "Contoso-Reporting-Suite-User-Guide.pdf"


def _ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("&&", "&"))


def _norm(text: str) -> str:
    return _ws(text).strip()


class _Quotes(HTMLParser):
    """Text of <b class="ui"> and <span class="msg"> elements (never nested)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found: list[tuple[str, str]] = []
        self._kind: str | None = None
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get("class", "")
        if (tag, cls) in (("b", "ui"), ("span", "msg")):
            self._kind, self._buf = cls, []

    def handle_endtag(self, tag):
        if self._kind and tag in ("b", "span"):
            self.found.append((self._kind, _norm("".join(self._buf))))
            self._kind = None

    def handle_data(self, data):
        if self._kind:
            self._buf.append(data)


def _guide_text() -> str:
    return GUIDE.read_text(encoding="utf-8")


def _quotes() -> list[tuple[str, str]]:
    parser = _Quotes()
    parser.feed(_guide_text())
    return parser.found


@lru_cache(maxsize=1)
def _corpus() -> tuple[str, tuple[re.Pattern, ...]]:
    literals: list[str] = []
    templates: list[re.Pattern] = []
    files = [p for base in (ROOT / "apps", ROOT / "reporting_suite") for p in base.rglob("*.py")
             if "tests" not in p.relative_to(ROOT).parts]
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr):
                parts = []
                for value in node.values:
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        parts.append(re.escape(_ws(value.value)))
                        literals.append(_norm(value.value))
                    else:
                        parts.append(".+?")
                fixed = [p for p in parts if p != ".+?"]
                if "".join(fixed).replace("\\ ", "").strip():
                    templates.append(re.compile(r"\s*" + "".join(parts) + r"\s*", re.S))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                literals.append(_norm(node.value))
    return "\x00".join(literals), tuple(templates)


def _in_source(text: str) -> bool:
    literals, templates = _corpus()
    if text in literals:
        return True
    return any(t.fullmatch(text) for t in templates)


QUOTES = _quotes()


def test_guide_quotes_something():
    kinds = {k for k, _ in QUOTES}
    assert kinds == {"ui", "msg"}
    assert len(QUOTES) > 300


@pytest.mark.parametrize("text", sorted({t for k, t in QUOTES if k == "ui"}))
def test_ui_label_is_in_the_app(text):
    assert text, "empty <b class=\"ui\"> in guide.html"
    assert _in_source(text), f"guide quotes a label the app does not have: {text!r}"


@pytest.mark.parametrize("text", sorted({t for k, t in QUOTES if k == "msg"}))
def test_message_is_in_the_app(text):
    assert text, "empty <span class=\"msg\"> in guide.html"
    assert _in_source(text), f"guide quotes a message the app does not have: {text!r}"


def _legend_counts() -> dict[str, int]:
    out = {}
    for path in sorted((GUIDE_DIR / "screens").glob("*.legend.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        out[data["id"]] = len(data["callouts"])
    return out


def test_every_screenshot_is_used_once_with_a_full_legend():
    page = _guide_text()
    figures = re.findall(r'<figure class="shot[^"]*">(.*?)</figure>', page, re.S)
    used: dict[str, int] = {}
    for fig in figures:
        srcs = re.findall(r'src="screens/([^"]+)\.png"', fig)
        assert len(srcs) == 1, fig[:120]
        used[srcs[0]] = len(re.findall(r"<li>", re.search(r'<ol class="legend">(.*?)</ol>', fig, re.S).group(1)))
    expected = _legend_counts()
    assert sorted(used) == sorted(expected)
    assert used == expected                    # one legend line per numbered callout
    assert len(figures) == len(expected)


def test_guide_never_points_at_raw_screens():
    for ref in re.findall(r'src="([^"]+)"', _guide_text()):
        assert "raw-screens" not in ref
        assert ref in ("logo", "../../reporting_suite/assets/Contoso-logo.png") or ref.startswith("screens/")


def test_guide_has_no_secrets_or_real_accounts():
    text = html.unescape(re.sub(r"<[^>]+>", " ", _guide_text())).lower()
    for bad in ("password=", "passwd", "secret=", "token="):
        assert bad not in text
    # usernames in examples are placeholders only
    assert "your.username" in text


def test_pdf_is_built_and_bundled_name_matches_help():
    from reporting_suite.shell import help as help_mod
    assert PDF.relative_to(ROOT).as_posix() == help_mod.GUIDE_REL
    data = PDF.read_bytes()
    assert data.startswith(b"%PDF")
    assert len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data)) >= 30
