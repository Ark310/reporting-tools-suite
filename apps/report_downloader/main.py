"""Entry point for Report Downloader."""
from __future__ import annotations

import os


def _configure_playwright_path() -> None:
    """When running as a built exe (PyInstaller or Nuitka), point Playwright at the bundled Chromium.

    PyInstaller extracts bundle data to a temporary directory at runtime,
    accessible via sys._MEIPASS (Nuitka: the exe folder). build.spec copies the developer's local
    ms-playwright folder into that bundle, but Playwright won't look there
    unless PLAYWRIGHT_BROWSERS_PATH is set explicitly.

    Has no effect when running from source — Playwright uses its default
    discovery (~/AppData/Local/ms-playwright on Windows).
    """
    from reporting_suite.shell.paths import bundle_root, is_frozen
    if is_frozen():
        bundled = bundle_root() / "ms-playwright"
        if bundled.exists():
            os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(bundled))


_configure_playwright_path()


if __name__ == "__main__":
    # The Tk window is gone: Report Downloader is now a tab of the suite.
    from reporting_suite.__main__ import main  # noqa: E402  (after env setup)

    raise SystemExit(main())
