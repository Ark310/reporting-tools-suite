"""Nuitka standalone build of the Contoso Reporting Tools Suite.

    .venv/Scripts/python build/nuitka_build.py

Produces dist/nuitka/ContosoReportingSuite.dist/ContosoReportingSuite.exe:
every module of reporting_suite and the four apps compiled to native code (no .pyc of
ours ships), with the data files and the bundled Chromium from nuitka_data.py
placed beside the exe (reporting_suite.shell.paths.bundle_root()).

First build: 30-60 min (Nuitka downloads its MinGW64 gcc into the user cache on
first use; --assume-yes-for-downloads allows that). --jobs is capped because the
C compile of PySide6/Playwright-sized programs uses a lot of RAM.

After Nuitka, the version resource is rewritten with the same strings as
build/version_info.txt (Nuitka has no flag for the Comments string).
"""
from __future__ import annotations

import os
import struct
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
import nuitka_data  # noqa: E402
from reporting_suite.security import integrity  # noqa: E402

MANIFEST_PY = ROOT / "reporting_suite" / "security" / "_manifest.py"
# The committed placeholder: restored verbatim after every build so the repo never
# carries a machine-specific manifest. Held as a constant (not read from disk) so a
# prior interrupted build cannot leave a generated manifest behind as the "placeholder".
MANIFEST_PLACEHOLDER = '''\
"""Bundle manifest for the integrity check.

This committed placeholder has ``MANIFEST = None``, which means "source run --
skip the bundle check". ``build/nuitka_build.py`` overwrites this file with a
generated manifest just before compiling (so the manifest is baked into the exe)
and restores this placeholder afterwards, so the repository never carries a
machine-specific manifest.

See ``reporting_suite/security/integrity.py`` for the shape of a real MANIFEST.
"""
from __future__ import annotations

MANIFEST = None
'''

ICO = ROOT / "reporting_suite" / "assets" / "suite.ico"
OUT_DIR = ROOT / "dist" / "nuitka"
EXE_NAME = "ContosoReportingSuite.exe"
DIST = OUT_DIR / "ContosoReportingSuite.dist"
# Default 2 to keep peak RAM down (the C compile of PySide6/Playwright-sized
# programs is memory-hungry); override with SUITE_NUITKA_JOBS.
JOBS = int(os.environ.get("SUITE_NUITKA_JOBS", "2"))

VERSION = (2, 0, 0, 0)
STRINGS = {
    "CompanyName": "Contoso Ltd",
    "FileDescription": "Contoso Reporting Tools Suite",
    "FileVersion": "2.0.0.0",
    "InternalName": "ContosoReportingSuite",
    "LegalCopyright": "© 2026 Contoso Ltd · "
                      "Developed by Abdul Raqeeb Khatri & Claude",
    "OriginalFilename": EXE_NAME,
    "ProductName": "Contoso Reporting Tools Suite",
    "ProductVersion": "2.0.0.0",
    "Comments": "Developed by Abdul Raqeeb Khatri & Claude",
}

# Modules nothing in the suite imports; never follow them even if a library
# mentions them (mirrors suite.spec's EXCLUDES; Nuitka's pyside6 plugin already
# ships only the Qt modules that are imported).
NOFOLLOW = ["tkinter", "matplotlib", "IPython", "numpy", "pandas", "notebook",
            "pytest", "pip", "PyInstaller", "*.tests"]


def nuitka_args() -> list[str]:
    return [
        sys.executable, "-m", "nuitka", "--standalone", "--assume-yes-for-downloads",
        f"--jobs={JOBS}", "--lto=no",
        "--enable-plugin=pyside6",
        "--include-package=reporting_suite", "--include-package=incident_scraper",
        "--include-package=rmx", "--include-package=wtr",
        "--include-package=report_downloader",
        # Nuitka's playwright package config ships node.exe and package/*.js|json|...;
        # --include-package-data adds the rest (LICENSE/NOTICE/ThirdPartyNotices,
        # protocol.yml, index.mjs, chromium appIcon.png). Its overlap with the
        # package config logs harmless "Duplicate data file ... ignored" warnings.
        "--include-package=playwright", "--include-package-data=playwright",
        # Browsers come from nuitka_data (browsers.json-selected, at ms-playwright/);
        # Nuitka's playwright plugin must not add its own copy.
        "--playwright-include-browser=none",
        "--include-package=keyring.backends", "--include-package=win32ctypes",
        "--include-module=win32timezone", "--include-package=openpyxl",
        *(f"--nofollow-import-to={m}" for m in NOFOLLOW),
        "--windows-console-mode=disable", f"--windows-icon-from-ico={ICO}",
        f"--company-name={STRINGS['CompanyName']}",
        f"--product-name={STRINGS['ProductName']}",
        "--file-version=2.0.0.0", "--product-version=2.0.0.0",
        f"--file-description={STRINGS['FileDescription']}",
        f"--copyright={STRINGS['LegalCopyright']}",
        f"--output-dir={OUT_DIR}", f"--output-filename={EXE_NAME}",
        # Without this the folder is named after the main script (__main__.dist).
        f"--output-folder-name={DIST.stem}",
        f"--report={OUT_DIR / 'compilation-report.xml'}",
        *nuitka_data.args(),
        str(ROOT / "reporting_suite" / "__main__.py"),
    ]


# --- version resource (Comments) ----------------------------------------------

def _node(key: str, value: bytes, children: bytes, value_len: int, text: bool) -> bytes:
    """One VS_VERSIONINFO-style block: header, key, padding, value, padding, children."""
    head_key = struct.pack("<HHH", 0, value_len, 1 if text else 0) + (key + "\0").encode("utf-16-le")
    head_key += b"\0" * (-len(head_key) % 4)
    body = head_key + value
    if children:
        body += b"\0" * (-len(body) % 4) + children
    return struct.pack("<H", len(body)) + body[2:]


def _pad(b: bytes) -> bytes:
    return b + b"\0" * (-len(b) % 4)


def version_resource(strings: dict[str, str] = STRINGS, version=VERSION) -> bytes:
    ms = (version[0] << 16) | version[1]
    ls = (version[2] << 16) | version[3]
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x00010000, ms, ls, ms, ls,
                        0x3F, 0, 0x40004, 1, 0, 0, 0)
    entries = b"".join(
        _pad(_node(k, (v + "\0").encode("utf-16-le"), b"", len(v) + 1, True))
        for k, v in strings.items())
    table = _node("040904B0", b"", entries, 0, True)
    sfi = _node("StringFileInfo", b"", _pad(table), 0, True)
    var = _node("Translation", struct.pack("<HH", 0x0409, 0x04B0), b"", 4, False)
    vfi = _node("VarFileInfo", b"", _pad(var), 0, True)
    return _node("VS_VERSION_INFO", fixed, _pad(sfi) + _pad(vfi), len(fixed), False)


def write_version_resource(exe: Path) -> None:
    import win32api
    RT_VERSION = 16
    data = version_resource()
    module = win32api.LoadLibraryEx(str(exe), 0, 2)    # LOAD_LIBRARY_AS_DATAFILE
    try:
        langs = list(win32api.EnumResourceLanguages(module, RT_VERSION, 1))
    except win32api.error:
        langs = []
    finally:
        win32api.FreeLibrary(module)
    handle = win32api.BeginUpdateResource(str(exe), False)
    for lang in langs:                                 # drop Nuitka's copy
        if lang != 1033:
            win32api.UpdateResource(handle, RT_VERSION, 1, None, lang)
    win32api.UpdateResource(handle, RT_VERSION, 1, data, 1033)
    win32api.EndUpdateResource(handle, False)
    comments = win32api.GetFileVersionInfo(str(exe), "\\StringFileInfo\\040904B0\\Comments")
    if comments != STRINGS["Comments"]:
        raise SystemExit(f"nuitka_build: Comments resource read back as {comments!r}")


# --- bundle manifest (anti-tamper) --------------------------------------------

def _dist_ready(dist: Path) -> bool:
    """True when a prior standalone dist with its third-party DLLs is present, so
    the pre-known files can be hashed before this compile."""
    return (dist / EXE_NAME).is_file() and any(dist.glob("python3*.dll"))


def generate_manifest(dist: Path) -> dict:
    """Write reporting_suite/security/_manifest.py from the pre-known dist files.

    Everything except the exe (covered by the signed sidecar) and the runtime-
    written Chromium files is hashed. The third-party DLLs/.pyd and data files are
    byte-identical across builds from the same venv, so hashing the prior dist's
    copies before recompiling is sound; main() re-verifies after the compile. The
    written module is an opaque blob (obfuscated); the random per-build secret and
    salt never appear as plain text.
    """
    manifest = integrity.build_manifest(dist, exe_name=EXE_NAME)
    MANIFEST_PY.write_text(integrity.render_module(manifest), encoding="utf-8")
    print(f"nuitka_build: manifest covers {len(manifest['files'])} files "
          f"(exe via signed sidecar {manifest['sidecar']})", flush=True)
    return manifest


def _compile(args: list[str], env: dict) -> int:
    started = time.monotonic()
    rc = subprocess.call(args, cwd=ROOT, env=env)
    print(f"nuitka_build: Nuitka exited {rc} after "
          f"{(time.monotonic() - started) / 60:.1f} min", flush=True)
    return rc


def main() -> int:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(ROOT / "apps"), str(ROOT), *filter(None, [env.get("PYTHONPATH")])])
    args = nuitka_args()
    # The version-resource post-step is only safe on a standalone exe. A onefile
    # exe is a bootstrap with the whole payload appended after the PE image;
    # UpdateResource rewrites the PE and drops (or corrupts) that payload.
    if "--standalone" not in args or any(a.startswith("--onefile") for a in args):
        raise SystemExit("nuitka_build: expected a standalone (not onefile) build; "
                         "the version-resource post-step would corrupt a onefile exe.")

    try:
        # Bootstrap: with no prior dist there is nothing to hash yet, so compile once
        # with the placeholder manifest to produce the file set, then regenerate.
        if not _dist_ready(DIST):
            print("nuitka_build: no prior dist - bootstrap compile to seed the manifest",
                  flush=True)
            rc = _compile(args, env)
            if rc or not _dist_ready(DIST):
                print("nuitka_build: bootstrap compile did not produce a standalone dist",
                      file=sys.stderr)
                return rc or 1

        manifest = generate_manifest(DIST)   # writes real _manifest.py (compiled in next)
        rc = _compile(args, env)
        if rc:
            return rc
        exe = DIST / EXE_NAME
        if not exe.is_file() or not any(DIST.glob("python3*.dll")):
            print(f"nuitka_build: no standalone {exe} (with its DLLs) was produced",
                  file=sys.stderr)
            return 1
        write_version_resource(exe)          # rewrites exe bytes -> hash the exe AFTER this
        integrity.write_sidecar(DIST, manifest)
        verdict = integrity.verify_bundle(DIST, manifest)
        if verdict is not None:
            print(f"nuitka_build: post-build integrity check failed ({verdict}). A "
                  f"pre-known file changed between builds - re-run nuitka_build.",
                  file=sys.stderr)
            return 1
        print(f"nuitka_build: built {exe} (integrity verified)", flush=True)
        return 0
    finally:
        MANIFEST_PY.write_text(MANIFEST_PLACEHOLDER, encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
