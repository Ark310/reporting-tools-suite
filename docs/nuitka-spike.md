# Nuitka standalone build: feasibility spike (round 2, Task 1)

**Gate result: PASSED (2026-10-21).** Nuitka builds a working, natively compiled
suite. No `.pyc` or `.py` of ours ships.

## How to build

    .venv\Scripts\python build\nuitka_build.py

The output is `dist\nuitka\ContosoReportingSuite.dist\ContosoReportingSuite.exe`.
`--jobs` defaults to 4; set `SUITE_NUITKA_JOBS` to change it.

- `build/nuitka_data.py` lists every data file and browser folder. It uses the same rules as `build/suite.spec`:
  - Chromium is picked from Playwright's `browsers.json`.
  - The app asset folders are merged into `assets/`, and a name clash stops the build.
- `build/nuitka_build.py` runs Nuitka with `apps/` on `PYTHONPATH`. It then rewrites the version resource with the same strings as `build/version_info.txt`. Nuitka has no flag for `Comments`, so this step adds it.
- `reporting_suite.shell.paths.bundle_root()` returns the folder that holds the shipped data:
  - **PyInstaller:** `sys._MEIPASS`.
  - **Nuitka:** the exe's folder. A compiled module sees `__compiled__`.
  - **From source:** the repo root.
- Every former `sys._MEIPASS` lookup now goes through `bundle_root()`: the browser path, the guide and the four apps' `assets/`.

## Toolchain

| | |
|---|---|
| Nuitka | 4.3.1, with ordered-set 4.1.0 and zstandard 0.25.0 (pinned in requirements-dev.txt) |
| C compiler | MinGW64 gcc 15.2.0 (winlibs). Nuitka downloads it to its user cache on the first build. No MSVC is installed. |
| Python | CPython 3.12.10 (venv) |
| Options | `--standalone`, `--lto=no` and `--jobs=4`, to keep RAM use down. ccache comes with Nuitka. |

The repo path contains spaces (`OneDrive - Contoso ...`). This caused no trouble, so the build runs in place with no junction or subst drive.

## Build time and size

- **First build:** 33.4 min, with 633 C files and every ccache lookup a miss.
- **Rebuild:** 4.0 to 4.1 min, with every ccache lookup a hit.
- **Dist folder:** 604 files and 767,528,958 bytes (732 MiB). The PyInstaller build is 752 MiB.
  - `ms-playwright` (chromium-1148, chromium_headless_shell-1148, winldd-1007): 507 MB
  - `playwright` driver: 88 MB
  - `PySide6`: 18 MB, plus the Qt DLLs next to the exe
  - `ContosoReportingSuite.exe`: 50.8 MB, holding all the compiled code

## Gate checks (final build)

| Check | Result |
|---|---|
| `SUITE_DIST=dist/nuitka/ContosoReportingSuite.dist pytest tests/suite/test_bundle_contents.py tests/suite/test_frozen_paths.py` | 18 passed, 0 skipped. Covers no project data, the required files, and every frozen lookup resolving to a real file. |
| Clean-profile launch (APPDATA, LOCALAPPDATA, USERPROFILE, HOME, TEMP and TMP pointed at an empty temp folder; PATH set to System32 only) | Alive after 12 s with the window "Contoso Reporting Tools Suite v2.0.0". `suite.log` shows `startup: opened on Settings with the welcome banner`. WM_CLOSE gives exit 0. The only file created is `suite.log`. |
| Bundled Chromium from the dist (dist `node.exe` driver plus dist `ms-playwright`, headless) | Chromium 131.0.6778.33 started from `...ContosoReportingSuite.dist\ms-playwright\chromium-1148\chrome-win\chrome.exe` and rendered a page (title "ok"). |
| No `.pyc` of ours | `find dist/nuitka -name "*.pyc" \| grep -E "reporting_suite\|incident_scraper\|rmx\|wtr\|report_downloader"` printed nothing. The dist holds no `.pyc` and no `.py` files at all. The compilation report lists all of our modules as `CompiledPythonModule`/`CompiledPythonPackage`. |
| Keyring (Windows backend) | A temporary dummy credential was stored under a random probe user name, then deleted. With a settings.json naming that user, the exe logged `startup: opened on Home`, which proves it read Credential Manager. `keyring.backends.Windows` and `win32ctypes.pywin32.win32cred` are compiled in, and keyring's entry-point metadata is included. |
| Version resource | CompanyName, FileDescription, FileVersion/ProductVersion 2.0.0.0, the © LegalCopyright and `Comments = Developed by Abdul Raqeeb Khatri & Claude` all read back with `GetFileVersionInfo`. |
| PyInstaller path unchanged | `build/suite.spec` still builds. Its exe opens on Settings on a clean profile, and the SUITE_DIST tests pass against it. |

## Problems and fixes

1. **The dist folder was named `__main__.dist`** because Nuitka names it after the main script. Fixed with `--output-folder-name=ContosoReportingSuite`.
2. **Chromium needs raw dirs.** `--include-data-dir` silently drops `.exe`/`.dll` files, so the browser folders are added with `--include-raw-dir`. Nuitka's own playwright plugin would also bundle browsers under `playwright/driver/package/.local-browsers`. It is turned off with `--playwright-include-browser=none`, so only the `browsers.json`-selected copy ships, at `ms-playwright/`.
3. **`--include-package-data=playwright` warnings.** The flag duplicates part of Nuitka's playwright package config, which logs about 300 harmless "Duplicate data file ... ignored" warnings. It is kept anyway: without it the dist loses the driver's LICENSE, NOTICE and ThirdPartyNotices, `protocol.yml`, `index.mjs` and Chromium's `appIcon.png`.
4. **`win32ctypes.tests` was pulled in** (with `unittest`), which triggered an anti-bloat warning. It is excluded with `--nofollow-import-to=*.tests`.
5. **Remaining warning: "compile a package with a `__main__` module".** It is harmless here. The entry script uses only absolute imports, and `reporting_suite.__main__` is also compiled as a module through `--include-package=reporting_suite`.

## Notes for later tasks

- Nuitka sets `__compiled__` but not `sys.frozen`. Its runtime (`MainProgram.c`) never sets `sys.frozen`, so frozen checks must use `paths.is_frozen()`. Two lookups still use `sys.frozen` directly, and both resolve to the same folder either way:
  - `rmx.store.settings.project_root()`, where `__file__` gives `<dist>`.
  - The `rmx.gui.__main__` log path. It is not reached in the suite.
- The `.build` folder (`dist/nuitka/ContosoReportingSuite.build`) is kept for fast rebuilds. `dist/` is git-ignored.
