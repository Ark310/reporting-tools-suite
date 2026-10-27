"""Static checks on build/installer.iss (the per-user Inno Setup installer).

No Inno Setup needed: the script is parsed as text. The real install/uninstall
smoke is scripts/installer_smoke.py (dev-only).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ISS = ROOT / "build" / "installer.iss"
ASSETS = ROOT / "build" / "installer_assets"


def _sections(text: str) -> dict[str, list[str]]:
    """{section name lower: [non-comment, non-blank lines]}"""
    out: dict[str, list[str]] = {}
    cur = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        m = re.fullmatch(r"\[(\w+)\]", line)
        if m:
            cur = m.group(1).lower()
            out.setdefault(cur, [])
        elif cur is not None:
            out[cur].append(line)
    return out


@pytest.fixture(scope="module")
def iss() -> dict[str, list[str]]:
    return _sections(ISS.read_text(encoding="utf-8"))


def _setup(iss) -> dict[str, str]:
    return {k.strip().lower(): v.strip() for k, v in
            (line.split("=", 1) for line in iss["setup"] if "=" in line)}


def test_per_user_no_admin(iss):
    s = _setup(iss)
    assert s["privilegesrequired"] == "lowest"
    assert s["defaultdirname"].lower().startswith("{localappdata}\\programs\\")
    assert "privilegesrequiredoverridesallowed" not in s


def test_identity_and_credit(iss):
    s = _setup(iss)
    assert s["appid"] == "{{8C1F6A2E-5B7D-4E3A-9D21-DA7A50F7C0DE}"
    assert s["appcomments"] == "Developed by Abdul Raqeeb Khatri & Claude"
    assert s["apppublisher"] == "Contoso Ltd"
    assert s["appversion"] in ("2.0.0", "{#AppVersion}")
    assert re.search(r'#define AppVersion "2\.0\.0"', ISS.read_text(encoding="utf-8"))
    assert s["outputbasefilename"].startswith("ContosoReportingSuite-Setup-")
    assert s["outputdir"] == "..\\dist"


def test_welcome_page_credit_and_version(iss):
    msgs = " ".join(iss["messages"])
    assert "Developed by Abdul Raqeeb Khatri & Claude" in msgs
    assert "Version {#AppVersion}" in msgs


def _name(line: str) -> str:
    m = re.search(r'Name:\s*"([^"]*)"', line)
    assert m, line
    return m.group(1)


def test_install_delete_clears_old_program_folder_only_when_guarded(iss):
    lines = iss["installdelete"]
    wipe = [l for l in lines if _name(l) == "{app}\\*"]
    assert len(wipe) == 1 and "filesandordirs" in wipe[0]
    # The guard is the only thing stopping {app}\* from emptying a user-chosen folder.
    assert re.search(r"Check:\s*IsSuiteDir\b", wipe[0])
    code = "\n".join(iss["code"])
    assert "function IsSuiteDir" in code and "{#AppExe}" in code and "_bundle.sig" in code


def test_uninstall_delete_is_only_dirifempty_app(iss):
    lines = iss.get("uninstalldelete", [])
    assert len(lines) == 1
    assert re.fullmatch(r'Type:\s*dirifempty;\s*Name:\s*"\{app\}"', lines[0])


@pytest.mark.parametrize("section", ["installdelete", "uninstalldelete"])
def test_delete_sections_only_touch_program_folder(iss, section):
    """Allowlist: user data (%APPDATA%, %LOCALAPPDATA%, profile, docs) is never deleted."""
    for line in iss.get(section, []):
        name = _name(line)
        assert name == "{app}" or name.startswith("{app}\\"), line


def test_uninstaller_lives_outside_program_folder(iss):
    """unins000.exe inside {app} would be 'extra-code' for the integrity check."""
    s = _setup(iss)
    assert s.get("uninstallfilesdir"), "UninstallFilesDir must move unins000.* out of {app}"
    assert not s["uninstallfilesdir"].lower().startswith("{app}")
    code = "\n".join(iss["code"])
    assert "function UninstallDir" in code and "ExtractFileDir" in code


def test_files_copy_whole_nuitka_dist(iss):
    files = iss["files"]
    assert len(files) == 1, "the dist is copied verbatim; no extra files into {app}"
    assert 'Source: "{#DistDir}\\*"' in files[0] and 'DestDir: "{app}"' in files[0]
    assert "recursesubdirs" in files[0]
    assert re.search(r'#define DistDir "\.\.\\dist\\nuitka\\ContosoReportingSuite\.dist"',
                     ISS.read_text(encoding="utf-8"))


def test_shortcuts_are_per_user(iss):
    icons = iss["icons"]
    assert any(l.startswith('Name: "{userdesktop}\\') for l in icons)
    assert any(l.startswith('Name: "{userprograms}\\') for l in icons)
    assert not any("{commondesktop}" in l or "{commonprograms}" in l for l in icons)


def test_shortcuts_and_setup_use_contoso_icon(iss):
    """The exe embeds reporting_suite/assets/suite.ico (test_app_icon); shortcuts, the
    uninstall entry and Setup.exe itself all show it."""
    icons = iss["icons"]
    assert len(icons) == 2
    for line in icons:
        assert 'Filename: "{app}\\{#AppExe}"' in line
        assert 'IconFilename: "{app}\\{#AppExe}"' in line
    s = _setup(iss)
    assert s["uninstalldisplayicon"] == "{app}\\{#AppExe}"
    assert s["setupiconfile"] == "..\\reporting_suite\\assets\\suite.ico"
    assert (ROOT / "reporting_suite" / "assets" / "suite.ico").is_file()
    assert re.search(r'#define AppExe "ContosoReportingSuite\.exe"', ISS.read_text(encoding="utf-8"))


def test_wizard_bitmaps_exist_with_inno_sizes():
    from PIL import Image
    want = {"wizard.bmp": (164, 314), "wizard_200.bmp": (328, 628),
            "wizard_small.bmp": (55, 58), "wizard_small_200.bmp": (110, 116)}
    for name, size in want.items():
        with Image.open(ASSETS / name) as im:
            assert im.format == "BMP" and im.size == size and im.mode == "RGB", name
