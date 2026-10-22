"""Data-file arguments for the Nuitka standalone build (build/nuitka_build.py).

Mirrors build/suite.spec's proven rules; the layout below is relative to the
dist folder, which reporting_suite.shell.paths.bundle_root() returns under Nuitka:

* reporting_suite/assets            <- reporting_suite/assets (modules resolve it from __file__,
                                 which Nuitka maps to <dist>/reporting_suite/...)
* assets/                     <- the four apps' asset folders, merged; a file name
                                 shipped by two apps with different bytes stops the
                                 build (same rule as suite.spec)
* docs/SECURITY-REPORT.{md,pdf}, docs/user-guide/<guide>.pdf
* vaderSentiment/*.txt        <- the lexicons (vaderSentiment reads them beside
                                 its own module file)
* ms-playwright/<dir>         <- only the Chromium the installed Playwright drives
                                 (chromium, chromium_headless_shell, winldd), chosen
                                 from Playwright's own browsers.json. Shipped as raw
                                 dirs: they hold .exe/.dll files, which Nuitka's
                                 data-dir option would silently drop.

The Playwright driver (node.exe + package/) is shipped by Nuitka's own playwright
package configuration; nuitka_build.py turns its own browser bundling off.

    python build/nuitka_data.py      # prints the arguments, one per line
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

APP_ASSET_DIRS = [
    ROOT / "apps" / "incident_scraper" / "assets",
    ROOT / "apps" / "report_downloader" / "_assets",
    ROOT / "apps" / "rmx" / "_assets",
    ROOT / "apps" / "wtr" / "_assets",
]

NO_LOGS = "ms-playwright/*.log"

DOC_FILES = [
    ("docs/user-guide/Contoso-Reporting-Suite-User-Guide.pdf",
     "docs/user-guide/Contoso-Reporting-Suite-User-Guide.pdf"),
    ("docs/SECURITY-REPORT.pdf", "docs/SECURITY-REPORT.pdf"),
    ("docs/SECURITY-REPORT.md", "docs/SECURITY-REPORT.md"),
]


def playwright_browsers_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA")
                or Path(os.environ["USERPROFILE"]) / "AppData" / "Local") / "ms-playwright"


def _package_dir(name: str) -> Path:
    spec = importlib.util.find_spec(name)
    if spec is None or spec.origin is None:
        raise SystemExit(f"nuitka_data: the '{name}' package is not installed in this venv.")
    return Path(spec.origin).parent


def browser_dirs(browsers: Path | None = None) -> list[Path]:
    """The Chromium folders to ship, resolved exactly as suite.spec does."""
    browsers = browsers or playwright_browsers_dir()
    manifest = json.loads((_package_dir("playwright") / "driver" / "package" / "browsers.json")
                          .read_text(encoding="utf-8"))
    revisions = {b["name"]: b["revision"] for b in manifest["browsers"]}

    def revision(key: str) -> str:
        value = revisions.get(key)
        if value is None:
            raise SystemExit(
                f"nuitka_data: Playwright's browsers.json has no '{key}' entry.\n"
                f"The installed playwright package likely changed its manifest format. "
                f"Check the version pinned in requirements.txt and update the lookup keys.")
        return value

    # browsers.json spells it with hyphens; the on-disk directory uses underscores.
    wanted = [f"chromium-{revision('chromium')}",
              f"chromium_headless_shell-{revision('chromium-headless-shell')}"]
    winldd = sorted(p.name for p in browsers.glob("winldd-*"))
    if not winldd:
        raise SystemExit(
            f"nuitka_data: no winldd-* directory found under {browsers}.\n"
            f"Run `python -m playwright install chromium` and rebuild.")
    wanted += winldd
    out = []
    for name in wanted:
        source = browsers / name
        if not source.is_dir():
            raise SystemExit(
                f"nuitka_data: {source} is missing.\n"
                f"Run `python -m playwright install chromium` and rebuild - bundling "
                f"without it produces an exe that cannot launch a browser.")
        out.append(source)
    return out


def merged_app_assets(folders: list[Path] | None = None) -> list[Path]:
    """Every app asset file, bound for 'assets/'. Same name + same bytes is fine
    (the shared Contoso logo); same name + different bytes stops the build."""
    seen: dict[str, Path] = {}
    out = []
    for folder in folders or APP_ASSET_DIRS:
        if not folder.is_dir():
            raise SystemExit(f"nuitka_data: asset folder {folder} is missing.")
        for f in sorted(folder.iterdir()):
            if not f.is_file():
                continue
            key = f.name.lower()
            if key in seen:
                if seen[key].read_bytes() != f.read_bytes():
                    raise SystemExit(
                        f"nuitka_data: {f} and {seen[key]} both ship as assets/{f.name} "
                        f"with different contents. Rename one.")
                continue
            seen[key] = f
            out.append(f)
    return out


def args() -> list[str]:
    """The --include-* arguments for every shipped data file and browser folder."""
    out = [f"--include-data-dir={ROOT / 'reporting_suite' / 'assets'}=reporting_suite/assets"]
    out += [f"--include-data-files={f}=assets/{f.name}" for f in merged_app_assets()]
    for src, dest in DOC_FILES:
        path = ROOT / src
        if not path.is_file():
            raise SystemExit(f"nuitka_data: {path} is missing.")
        out.append(f"--include-data-files={path}={dest}")
    vader = _package_dir("vaderSentiment")
    for name in ("vader_lexicon.txt", "emoji_utf8_lexicon.txt"):
        out.append(f"--include-data-files={vader / name}=vaderSentiment/{name}")
    out += [f"--include-raw-dir={d}=ms-playwright/{d.name}" for d in browser_dirs()]
    # No log files: Chromium's install folder can hold a debug.log from the
    # developer's own runs (paths, crash notes). Nuitka matches this against the
    # destination path with fnmatch, whose '*' also spans folders.
    out.append(f"--noinclude-data-files={NO_LOGS}")
    return out


if __name__ == "__main__":
    print("\n".join(args()))
