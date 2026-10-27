"""Build the per-user installer: dist/ContosoReportingSuite-Setup-2.0.0.exe.

    .venv/Scripts/python build/make_installer.py

Runs Inno Setup's command-line compiler (ISCC.exe) on build/installer.iss. The
source is the existing Nuitka folder dist/nuitka/ContosoReportingSuite.dist
(build it first with build/nuitka_build.py); this script never rebuilds it.

ISCC is looked up in this order: $ISCC, PATH, then the per-user and machine-wide
Inno Setup 6 install folders. On the build PC Inno Setup 6.7.3 is installed
per-user at %LOCALAPPDATA%\\Programs\\Inno Setup 6\\ISCC.exe.

Long paths: the repo sits under a long OneDrive path, so two Chromium files in
ms-playwright exceed MAX_PATH (260) and ISCC cannot read them ("The system cannot
find the path specified"). ISCC therefore reads the dist through a directory
junction in %TEMP% (no admin needed), passed as /DDistDir=. The junction is
removed afterwards.
"""
from __future__ import annotations

import _winapi
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ISS = HERE / "installer.iss"
DIST = ROOT / "dist" / "nuitka" / "ContosoReportingSuite.dist"
OUTPUT = ROOT / "dist" / "ContosoReportingSuite-Setup-2.0.0.exe"


def iscc_candidates() -> list[Path]:
    out: list[Path] = []
    if os.environ.get("ISCC"):
        out.append(Path(os.environ["ISCC"]))
    found = shutil.which("ISCC")
    if found:
        out.append(Path(found))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        out.append(Path(local) / "Programs" / "Inno Setup 6" / "ISCC.exe")
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(var)
        if base:
            out.append(Path(base) / "Inno Setup 6" / "ISCC.exe")
    return out


def find_iscc() -> Path:
    for p in iscc_candidates():
        if p.is_file():
            return p
    sys.exit("ISCC.exe not found: install Inno Setup 6 per-user "
             "(winget install --id JRSoftware.InnoSetup --scope user) or set ISCC=<path>")


def main() -> int:
    if not (DIST / "ContosoReportingSuite.exe").is_file() or not (DIST / "_bundle.sig").is_file():
        sys.exit(f"Nuitka build missing or incomplete: {DIST} (run build/nuitka_build.py)")
    iscc = find_iscc()
    print(f"ISCC: {iscc}")
    short = Path(tempfile.mkdtemp(prefix="suiteiss_")) / "src"
    rc = 1
    try:
        _winapi.CreateJunction(str(DIST), str(short))
        rc = subprocess.call([str(iscc), "/Q", f"/DDistDir={short}", str(ISS)], cwd=HERE)
    finally:
        # rmdir on a junction removes only the reparse point, never the target. A
        # clean-up failure is a warning: it must not mask ISCC's return code.
        for d in (short, short.parent):
            try:
                if d == short and not os.path.lexists(d):
                    continue
                os.rmdir(d)
            except OSError as e:
                print(f"warning: could not remove {d}: {e}", file=sys.stderr)
    if rc != 0:
        return rc
    print(f"{OUTPUT} ({OUTPUT.stat().st_size / 2**20:.1f} MiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
