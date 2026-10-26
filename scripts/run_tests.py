"""Run the whole test suite, one pytest process per group (ruling R7).

    .venv/Scripts/python scripts/run_tests.py [extra pytest args]

Groups: tests/apps/<app> for each app, then tests/suite and tests/golden. Each
runs in its own process because the apps' conftests set process-wide Qt state
(incident and wtr force QT_QPA_PLATFORM=offscreen, and the QGuiApplication is a
singleton). In one process, rmx's real-PDF test would then get a PDF with no
fonts. The rmx run sets SUITE_RMX_REAL_PDF=1, which un-skips
TestTheRealFile in tests/apps/rmx/test_pdf_export.py.

Prints a summary and exits non-zero if any group fails.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# The bundle-contents tests are layout-agnostic: SUITE_DIST names the built folder to
# check. Point them at the current Nuitka standalone build when it exists, so a
# stale PyInstaller folder left under dist/ cannot fail them.
_NUITKA_DIST = ROOT / "dist" / "nuitka" / "ContosoReportingSuite.dist"
_SUITE_ENV = {"SUITE_DIST": str(_NUITKA_DIST)} if _NUITKA_DIST.is_dir() else {}

GROUPS: list[tuple[str, str, dict[str, str]]] = [
    ("incident", "tests/apps/incident", {}),
    ("rmx", "tests/apps/rmx", {"SUITE_RMX_REAL_PDF": "1"}),
    ("wtr", "tests/apps/wtr", {}),
    ("downloader", "tests/apps/downloader", {}),
    ("suite", "tests/suite", _SUITE_ENV),
    ("golden", "tests/golden", {}),
]

_SUMMARY = re.compile(r"^=*\s*(\d+ (?:passed|failed|skipped|errors?|deselected).*?|no tests ran)"
                      r" in [\d.]+s", re.MULTILINE)


def _env(extra: dict[str, str]) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items()
           if k not in ("QT_QPA_PLATFORM", "SUITE_RMX_REAL_PDF")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra)
    return env


def main(argv: list[str]) -> int:
    results = []
    for name, path, extra in GROUPS:
        print(f"\n===== {name}: {path} =====", flush=True)
        started = time.monotonic()
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", path, "-q", "-p", "no:cacheprovider", *argv],
            cwd=ROOT, env=_env(extra), capture_output=True, text=True,
            encoding="utf-8", errors="replace")
        out = proc.stdout + proc.stderr
        found = _SUMMARY.findall(out)
        summary = found[-1] if found else f"(no summary, exit {proc.returncode})"
        # A failing group shows its last 30 lines; a passing one just its counts.
        print("\n".join(out.strip().splitlines()[-30:]) if proc.returncode else summary,
              flush=True)
        # pytest exit 5 = nothing collected; treat as a failure so a broken path shows.
        results.append((name, proc.returncode, summary, time.monotonic() - started))

    print("\n===== summary =====")
    width = max(len(n) for n, *_ in results)
    for name, code, summary, secs in results:
        status = "ok  " if code == 0 else "FAIL"
        print(f"{status} {name:<{width}}  {summary}  ({secs:.0f}s)")
    failed = [n for n, code, *_ in results if code != 0]
    print("all groups passed" if not failed else f"FAILED: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
