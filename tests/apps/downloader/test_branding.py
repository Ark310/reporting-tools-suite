"""Branding: asset resolution must be deterministic, and must degrade to None."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

from report_downloader.branding import assets, palette

HEX = re.compile(r"^#[0-9a-f]{6}$")


def _load_icon_generator():
    """scripts/ has no __init__.py, so the generator is loaded by file path
    rather than imported as a package."""
    path = Path(__file__).resolve().parent.parent / "scripts" / "make_downloader_icon.py"
    spec = importlib.util.spec_from_file_location("make_downloader_icon", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module



def test_logo_path_is_none_when_the_folder_is_empty(tmp_path, monkeypatch):
    """The app must work before anyone has supplied a logo."""
    monkeypatch.setattr(assets, "assets_dir", lambda: tmp_path)
    assert assets.logo_path() is None


def test_logo_path_finds_the_first_candidate_present(tmp_path, monkeypatch):
    monkeypatch.setattr(assets, "assets_dir", lambda: tmp_path)
    (tmp_path / assets.LOGO_CANDIDATES[0]).write_bytes(b"\x89PNG\r\n\x1a\n")
    assert assets.logo_path() == tmp_path / assets.LOGO_CANDIDATES[0]


def test_logo_path_prefers_the_earliest_candidate_when_several_are_present(tmp_path, monkeypatch):
    """Written in reverse LOGO_CANDIDATES order, so a pass cannot come from
    filesystem iteration order — which differs by machine and would make the
    header depend on where the app happens to run."""
    monkeypatch.setattr(assets, "assets_dir", lambda: tmp_path)
    for name in reversed(assets.LOGO_CANDIDATES):
        (tmp_path / name).write_bytes(b"\x89PNG\r\n\x1a\n")
    assert assets.logo_path() == tmp_path / assets.LOGO_CANDIDATES[0]


def test_the_supplied_logo_is_tried_first():
    assert assets.LOGO_CANDIDATES[0] == "Contoso-logo.png"


def test_the_committed_logo_is_found_from_source():
    found = assets.logo_path()
    assert found is not None and found.name == "Contoso-logo.png"


def test_icon_path_is_none_before_the_icon_is_generated(tmp_path, monkeypatch):
    monkeypatch.setattr(assets, "assets_dir", lambda: tmp_path)
    assert assets.icon_path() is None


def test_assets_dir_honours_meipass_when_frozen(tmp_path, monkeypatch):
    """A PyInstaller bundle unpacks data files into a temp directory rather
    than leaving them beside the source tree."""
    monkeypatch.setattr(assets.sys, "_MEIPASS", str(tmp_path), raising=False)
    assert assets.assets_dir() == tmp_path / "assets"


@pytest.mark.parametrize("name", [
    "BRAND", "BRAND_DEEP", "WARM", "HEADER_BG", "BORDER", "SURFACE", "MUTED", "OK", "ERROR",
    "PAPER", "INK", "LOG_ERROR", "LOG_WARNING", "NOTICE_BG",
])
def test_every_palette_colour_is_lowercase_css_hex(name):
    assert HEX.match(getattr(palette, name)), name


def test_the_header_is_light_so_the_dark_ink_logo_reads():
    """The logo's ink is dark navy. Painting the medium-blue BRAND behind it
    is dark-on-medium and reads muddy, so the header ground stays near-white
    and the brand colour moves to the rule and the title."""
    assert palette.HEADER_BG != palette.BRAND
    r, g, b = (int(palette.HEADER_BG[i:i + 2], 16) for i in (1, 3, 5))
    assert (r + g + b) / 3 > 200


def test_the_spacing_scale_is_built_from_one_unit():
    assert (palette.TIGHT, palette.SNUG, palette.ROOMY, palette.LOOSE) == (
        palette.UNIT, palette.UNIT * 2, palette.UNIT * 3, palette.UNIT * 4)


@pytest.mark.parametrize("size_px", [palette.BODY_PX, palette.TITLE_PX])
def test_font_returns_a_negative_size(size_px):
    """Tk reads a NEGATIVE font size as pixels and a positive one as points.
    If font() ever returned the size unchanged, the whole px type scale
    would silently start meaning points instead of pixels, with no error —
    just a window whose text is rendered at the wrong scale."""
    _family, size, _weight = palette.font(size_px)
    assert size < 0


def test_the_generated_icon_is_committed_and_found():
    """assets.icon_path() must find the real icon from source, not just
    tolerate its absence."""
    found = assets.icon_path()
    assert found is not None and found.name == assets.ICON_NAME


def test_the_icon_carries_every_size_windows_asks_for():
    """Windows picks a size per context — 16px in the title bar, 32px in the
    taskbar, 256px in Explorer. A single-size icon gets OS-scaled, which looks
    roughest at the small end where it is seen most."""
    from PIL import Image

    with Image.open(assets.icon_path()) as icon:
        sizes = {size for size in icon.info.get("sizes", ())}
    assert {(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)} <= sizes


@__import__("pytest").mark.skip(reason="reads project-root scripts/make_downloader_icon.py; kept skipped in Task 17: the dev script is not part of the suite (docs/test-baseline.md)")
def test_the_icon_generator_colours_track_the_palette():
    """Palette values live only in palette.py — the generator must derive its
    drawing colours from BRAND/BRAND_DEEP rather than duplicating hex
    literals, or the exe icon and the app header can silently drift apart
    the next time someone 'simplifies' the derivation away."""
    generator = _load_icon_generator()
    assert generator.EDGE == generator._rgba(palette.BRAND)
    assert generator.ARROW == generator._rgba(palette.BRAND_DEEP)
    assert generator.SHEET == generator._rgba(palette.PAPER)
    assert generator.LINES == generator._blend_over_white(palette.BRAND, 0.5)



def test_the_version_is_defined_once_in_the_package():
    from report_downloader import __version__
    assert __version__ == "2.4.0"




# gui.py's two log colours used to be allowed here as literals; the Qt panel
# reads them from palette.LOG_ERROR / LOG_WARNING, so nothing is exempt now.
_ALLOWED_HEX_LITERALS: set[tuple[str, str]] = set()

_HEX_LITERAL = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![0-9a-fA-F])")


def test_no_hex_colour_literal_lives_outside_palette_py():
    """palette.py's own docstring says it is the one definition of every
    colour in this app, and that no hex literal belongs anywhere else — but
    nothing enforced that, which is exactly how scripts/make_downloader_icon.py's
    SHEET constant retyped palette.PAPER as a bare (255, 255, 255, 255)
    literal and slipped past review, even though commits edbfbad and
    51f482f had already swept client_list.py and splash.py for this same
    issue.

    Walks the AST rather than grepping raw text so that comments explaining
    a *derived* value in hex (e.g. this same generator's "# #51639e  brand")
    don't count as literals — only actual string constants do, which is what
    a colour value has to be to reach a Tk widget.
    """
    import ast

    repo_root = Path(__file__).resolve().parents[3] / "apps"   # suite layout: apps/report_downloader
    paths = sorted(repo_root.glob("report_downloader/**/*.py")) + \
        sorted(repo_root.glob("scripts/**/*.py"))

    violations = []
    for path in paths:
        rel = path.relative_to(repo_root).as_posix()
        if rel == "report_downloader/branding/palette.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            for match in _HEX_LITERAL.finditer(node.value):
                literal = match.group()
                if (rel, literal) not in _ALLOWED_HEX_LITERALS:
                    violations.append(f"{rel}:{node.lineno}: {literal!r}")

    assert violations == [], (
        "hex colour literal(s) found outside palette.py (add the colour to "
        "palette.py and reference it instead): " + ", ".join(violations)
    )
