# suite.spec - PyInstaller spec for the Contoso Reporting Tools Suite.
#
#   build\build.bat
#   (= .venv\Scripts\python -m PyInstaller build\suite.spec --noconfirm --distpath dist --workpath build\out)
#
# Produces a ONE-DIR build, dist/ContosoReportingSuite-v2.0.0/ContosoReportingSuite.exe.
# One-file is not used: with ~300 MB of Chromium inside, a one-file exe unpacks
# everything to %TEMP% on every launch, which outlasts the splash.
#
# What this file guards against, each of which otherwise fails only in the built
# exe, on the user's PC:
#
# 1. Browser bundling. Only the Chromium that the installed Playwright drives is
#    shipped (chromium, chromium_headless_shell and winldd), resolved from
#    Playwright's own browsers.json - never the developer's whole ms-playwright
#    folder (3+ GB of other browsers), and never a hardcoded revision that a
#    Playwright upgrade would silently invalidate. reporting_suite/__main__.py points
#    PLAYWRIGHT_BROWSERS_PATH at _internal/ms-playwright when frozen, so the exe
#    never needs Chrome or a Playwright install on the target PC.
# 2. Data files. reporting_suite/assets ships at reporting_suite/assets (its modules resolve
#    it from __file__, which PyInstaller maps under _MEIPASS). The four apps'
#    assets folders all resolve to _MEIPASS/assets when frozen, so they are
#    merged there; a file name shipped by two apps with different bytes stops
#    the build rather than letting one app show another app's icon.
# 3. keyring loads its Windows backend dynamically; the hiddenimports below keep
#    credential storage working in the frozen exe.
# 4. Size. PySide6's collect_all would pull WebEngine, QML, 3D, Multimedia and the
#    Qt designer tools (several hundred MB) that nothing here imports. The same
#    module list the excludes name is filtered out of the collected files.
# 5. Leaks. Nothing from the original projects' data (CSVs, rosters, holiday
#    lists, recon/live folders) can reach the bundle: datas are listed
#    explicitly, and tests/suite/test_bundle_contents.py checks the real dist/.
import importlib.util
import json
import os
import pathlib
import re
import sys

try:
    ROOT = pathlib.Path(SPECPATH).resolve().parent      # noqa: F821 - set by PyInstaller
except NameError:                                       # exec'd by the tests
    ROOT = pathlib.Path.cwd()

for _p in (str(ROOT / "apps"), str(ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# --- 1. Chromium, resolved from Playwright's own manifest --------------------

PLAYWRIGHT_DIR = pathlib.Path(os.environ["USERPROFILE"]) / "AppData/Local/ms-playwright"

_package = pathlib.Path(importlib.util.find_spec("playwright").origin).parent
_manifest = json.loads(
    (_package / "driver" / "package" / "browsers.json").read_text(encoding="utf-8"))
_revisions = {b["name"]: b["revision"] for b in _manifest["browsers"]}


def _revision(key):
    # .get(), not [], so a Playwright upgrade that renames or drops a key fails
    # with a named, actionable SystemExit instead of a bare KeyError mid-build.
    value = _revisions.get(key)
    if value is None:
        raise SystemExit(
            f"suite.spec: Playwright's browsers.json has no '{key}' entry.\n"
            f"The installed playwright package likely changed its manifest "
            f"format. Check the version pinned in requirements.txt and update "
            f"suite.spec's lookup keys to match."
        )
    return value


# browsers.json spells it with hyphens; the on-disk directory uses underscores.
_wanted = [
    f"chromium-{_revision('chromium')}",
    f"chromium_headless_shell-{_revision('chromium-headless-shell')}",
]
# winldd is how Playwright reports a missing DLL dependency on Windows. It has no
# browsers.json entry, so it is matched by name; a zero-result glob is a failure.
_winldd_dirs = sorted(p.name for p in PLAYWRIGHT_DIR.glob("winldd-*"))
if not _winldd_dirs:
    raise SystemExit(
        f"suite.spec: no winldd-* directory found under {PLAYWRIGHT_DIR}.\n"
        f"Run `python -m playwright install chromium` and rebuild - bundling "
        f"without it produces an exe that cannot launch a browser."
    )
_wanted += _winldd_dirs

browser_datas = []
for _name in _wanted:
    _source = PLAYWRIGHT_DIR / _name
    if not _source.is_dir():
        raise SystemExit(
            f"suite.spec: {_source} is missing.\n"
            f"Run `python -m playwright install chromium` and rebuild - bundling "
            f"without it produces an exe that cannot launch a browser."
        )
    browser_datas.append((str(_source), f"ms-playwright/{_name}"))

# --- 2. The suite's own data files -------------------------------------------

APP_ASSET_DIRS = [
    ROOT / "apps" / "incident_scraper" / "assets",
    ROOT / "apps" / "report_downloader" / "_assets",
    ROOT / "apps" / "rmx" / "_assets",
    ROOT / "apps" / "wtr" / "_assets",
]


def _merged_app_assets():
    """Every app asset file -> bundle 'assets/'. Same name + same bytes is fine
    (the shared Contoso logo); same name + different bytes stops the build."""
    seen = {}
    out = []
    for folder in APP_ASSET_DIRS:
        if not folder.is_dir():
            raise SystemExit(f"suite.spec: asset folder {folder} is missing.")
        for f in sorted(folder.iterdir()):
            if not f.is_file():
                continue
            key = f.name.lower()
            if key in seen:
                if seen[key].read_bytes() != f.read_bytes():
                    raise SystemExit(
                        f"suite.spec: {f} and {seen[key]} both ship as assets/{f.name} "
                        f"with different contents. Rename one.")
                continue
            seen[key] = f
            out.append((str(f), "assets"))
    return out


suite_datas = [
    (str(ROOT / "reporting_suite" / "assets"), "reporting_suite/assets"),
    (str(ROOT / "docs" / "SECURITY-REPORT.md"), "docs"),
    (str(ROOT / "docs" / "SECURITY-REPORT.pdf"), "docs"),
    *_merged_app_assets(),
]
# The user guide PDFs arrive in Task 21; an empty glob must not fail the build.
suite_datas += [(str(p), "docs/user-guide")
                for p in sorted((ROOT / "docs" / "user-guide").glob("*.pdf"))]

# --- 3. Third-party collection -----------------------------------------------

# Qt modules nothing in the suite imports (the union of the three Qt apps'
# excludes, plus their siblings). Excluded from analysis, and their DLLs, .pyd
# files and plugins are filtered out of the collected files after Analysis
# (collect_all and the binary dependency scan would otherwise ship ~600 MB of
# WebEngine, QML/Quick, 3D, Multimedia and designer tooling).
QT_UNUSED = [
    "QtQml", "QtQuick", "QtQuickWidgets", "QtQuick3D", "QtQuickControls2", "QtQuickTest",
    "Qt3DCore", "Qt3DRender", "Qt3DInput", "Qt3DLogic", "Qt3DExtras", "Qt3DAnimation",
    "QtWebEngineCore", "QtWebEngineWidgets", "QtWebEngineQuick",
    "QtMultimedia", "QtMultimediaWidgets", "QtCharts", "QtDataVisualization",
    "QtGraphs", "QtGraphsWidgets", "QtSensors", "QtBluetooth", "QtNfc", "QtPositioning",
    "QtLocation", "QtWebSockets", "QtWebChannel", "QtDesigner", "QtHelp", "QtTest",
    "QtSql", "QtSpatialAudio", "QtTextToSpeech", "QtRemoteObjects", "QtScxml",
    "QtSerialBus", "QtSerialPort", "QtHttpServer", "QtWebView", "QtStateMachine",
    "QtUiTools", "QtAxContainer", "QtCanvasPainter", "QtNetworkAuth", "QtPdfWidgets",
]
# Non-module Qt libraries those pull in (no Python binding of their own).
_QT_UNUSED_LIBS = ["3D", "Labs", "Lottie", "ShaderTools", "QmlCompiler", "VirtualKeyboard",
                   "PdfQuick", "SvgWidgets"]
_qt_names = "|".join(sorted({m[2:] for m in QT_UNUSED} | set(_QT_UNUSED_LIBS),
                            key=len, reverse=True))
_QT_PLUGINS_UNUSED = ("assetimporters", "canbus", "designer", "geometryloaders",
                      "geoservices", "multimedia", "position", "qmllint", "qmltooling",
                      "renderers", "renderplugins", "sceneparsers", "scxmldatamodel",
                      "sqldrivers", "texttospeech", "vectorimageformats", "sensors",
                      "webview", "qmlls")
_QT_DROP = re.compile(
    rf"(^|[\/])(Qt6?|PySide6\.Qt|pyside6)({_qt_names})[^\/]*$"
    rf"|(^|[\/])(av(codec|format|util|filter|device)|sw(resample|scale))-\d+\.dll$"
    rf"|(^|[\/])plugins[\/]({'|'.join(_QT_PLUGINS_UNUSED)})([\/]|$)"
    rf"|(^|[\/])qml([\/]|$)"
    rf"|QtWebEngineProcess|qtwebengine|(^|[\/])PySide6[\/]resources[\/]"
    rf"|[\/](designer|linguist|assistant|lupdate|lrelease|uic|rcc|qmlls|qmllint"
    rf"|qmlformat|qmlcachegen|qmltyperegistrar|qmlimportscanner|balsam|balsamui"
    rf"|svgtoqml|qsb|androiddeployqt6?)\.exe$"
    rf"|(^|[\/])PySide6[\/](include|typesystems|glue|scripts|examples|doc)([\/]|$)",
    re.IGNORECASE,
)


def qt_unused(path):
    """True for a bundle path (or source path) belonging to an unused Qt module."""
    return bool(_QT_DROP.search(str(path).replace("\\", "/")))


def _keep(entry):
    src, dest = entry[0], entry[1]
    return not (qt_unused(src) or qt_unused(f"{dest}/{pathlib.Path(src).name}"))


datas, binaries, hiddenimports = [], [], []
# tests/apps/downloader/test_build_spec.py execs this file to check the browser
# and asset resolution; it sets SUITE_SPEC_SKIP_COLLECT to skip the slow scan.
if globals().get("SUITE_SPEC_SKIP_COLLECT"):
    collect_all = collect_submodules = None
else:
    from PyInstaller.utils.hooks import collect_all, collect_submodules

if collect_all is not None:
    for _pkg in ("playwright", "PySide6", "vaderSentiment"):
        _d, _b, _h = collect_all(_pkg)
        if _pkg == "PySide6":
            _d = [e for e in _d if _keep(e)]
            _b = [e for e in _b if _keep(e)]
            _h = [h for h in _h if not any(h.endswith("." + m) or f".{m}." in h
                                           for m in QT_UNUSED)]
        datas += _d
        binaries += _b
        hiddenimports += _h
    # The suite's own packages: the adapters are imported by name at runtime.
    for _pkg in ("reporting_suite", "incident_scraper", "report_downloader", "rmx", "wtr"):
        hiddenimports += collect_submodules(_pkg)
    hiddenimports += collect_submodules("openpyxl")

hiddenimports += [
    "keyring", "keyring.backends", "keyring.backends.Windows",
    "keyring.backends.chainer", "keyring.backends.fail", "keyring.credentials",
    "win32ctypes.core", "win32ctypes.core.cffi", "win32ctypes.core.ctypes",
    "win32timezone",
]

EXCLUDES = [
    *(f"PySide6.{m}" for m in QT_UNUSED),
    "tkinter", "matplotlib", "IPython", "numpy", "pandas",
    "notebook", "pytest", "pip",
]

# --- 4. Build ----------------------------------------------------------------

_version = re.search(r'SUITE_VERSION\s*=\s*"([^"]+)"',
                     (ROOT / "reporting_suite" / "__init__.py").read_text(encoding="utf-8")).group(1)

a = Analysis(
    [str(ROOT / "reporting_suite" / "__main__.py")],
    pathex=[str(ROOT), str(ROOT / "apps")],
    binaries=binaries,
    datas=[*suite_datas, *browser_datas, *datas],
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)
# The binary dependency scan re-adds what collect_all's filter dropped (a Qt
# plugin links Qt6Quick, and so on); filter the final lists by bundle path.
a.binaries = [e for e in a.binaries if not qt_unused(e[0])]
a.datas = [e for e in a.datas if not qt_unused(e[0])]
# No log files: Chromium's install folder can hold a debug.log from the
# developer's own runs (paths, crash notes); it must not ship.
a.datas = [e for e in a.datas if not str(e[0]).lower().endswith(".log")]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ContosoReportingSuite",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    # Windowed: a console flashing behind a desktop app looks broken.
    console=False,
    icon=str(ROOT / "reporting_suite" / "assets" / "suite.ico"),
    version=str(ROOT / "build" / "version_info.txt"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=f"ContosoReportingSuite-v{_version}",
)
