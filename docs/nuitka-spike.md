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
- **Dist folder:** 603 files and 767,528,663 bytes (732 MiB), after the `debug.log` exclusion. The PyInstaller build is 752 MiB.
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
| Keyring (Windows backend) | `keyring.backends.Windows`, `win32ctypes.pywin32.win32cred` and keyring's entry-point metadata are compiled in (compilation report). The runtime probe described under "Keyring probe incident" below showed the exe reading Credential Manager (`startup: opened on Home`), but that probe altered the user's real credential and must not be repeated. |
| Version resource | CompanyName, FileDescription, FileVersion/ProductVersion 2.0.0.0, the © LegalCopyright and `Comments = Developed by Abdul Raqeeb Khatri & Claude` all read back with `GetFileVersionInfo`. |
| PyInstaller path unchanged | `build/suite.spec` still builds. Its exe opens on Settings on a clean profile, and the SUITE_DIST tests pass against it. |

## Keyring probe incident (2026-10-21)

To prove the frozen exe could read Credential Manager, I ran a probe twice, at 20:47 and 20:57 UTC. Each run did three things:

1. **Write.** Using the venv's keyring, it called `set_password("ContosoReportingSuite/SupportPortal", "suite-nuitka-probe-<random>", ...)`. This is the **real** service name the suite uses for the user's Support Portal password.
2. **Launch.** It started the exe with a temporary settings.json that named the probe user.
3. **Delete.** It called `delete_password(...)` for that probe user.

**The probe altered the user's real entry.** keyring's WinVault backend keeps one credential per target name. When the first write found the user's existing credential under `ContosoReportingSuite/SupportPortal`, it moved that credential to the compound target `<user>@ContosoReportingSuite/SupportPortal` (LastWritten 2026-10-21 20:47 UTC). It then wrote the probe credential to the plain target, and the probe's delete removed the plain target. Lookups of the user's password still succeed through keyring's compound-target fallback, but the stored entry was changed without the user's consent. The controller has told the user and will restore the entry, with the user's consent.

**Rule:** frozen-build keyring checks must never use the real service names. Do one of these:
- Set `SUITE_KEYRING_SERVICE_PREFIX` (`reporting_suite.settings.secrets.SERVICES_OVERRIDE_ENV`, for tests and probes only) to a throwaway prefix. All service names then become `<prefix>/SupportPortal` and `<prefix>/ReportsPortal`, both in the exe and in the helper that seeds the credential. Remove the probe entries the same way.
- Rely on the compilation report showing `keyring.backends.Windows` compiled in, with no runtime probe.

## Problems and fixes

1. **The dist folder was named `__main__.dist`** because Nuitka names it after the main script. Fixed with `--output-folder-name=ContosoReportingSuite`.
2. **Chromium needs raw dirs.** `--include-data-dir` silently drops `.exe`/`.dll` files, so the browser folders are added with `--include-raw-dir`. Nuitka's own playwright plugin would also bundle browsers under `playwright/driver/package/.local-browsers`. It is turned off with `--playwright-include-browser=none`, so only the `browsers.json`-selected copy ships, at `ms-playwright/`.
3. **`--include-package-data=playwright` warnings.** The flag duplicates part of Nuitka's playwright package config, which logs about 300 harmless "Duplicate data file ... ignored" warnings. It is kept anyway: without it the dist loses the driver's LICENSE, NOTICE and ThirdPartyNotices, `protocol.yml`, `index.mjs` and Chromium's `appIcon.png`.
4. **`win32ctypes.tests` was pulled in** (with `unittest`), which triggered an anti-bloat warning. It is excluded with `--nofollow-import-to=*.tests`.
5. **Remaining warning: "compile a package with a `__main__` module".** It is harmless here. The entry script uses only absolute imports, and `reporting_suite.__main__` is also compiled as a module through `--include-package=reporting_suite`.

6. **Chromium's `debug.log` was shipped.** Chromium's install folder held a `debug.log` from the developer's own runs, which landed at `ms-playwright/chromium_headless_shell-*/chrome-win/debug.log`. Both builds now exclude logs: Nuitka through `--noinclude-data-files=ms-playwright/*.log`, and `suite.spec` by filtering `.log` from `a.datas`. `test_built_bundle_has_no_log_files` checks this.
7. **The version-resource post-step could corrupt a onefile exe.** `nuitka_build.py` now refuses to run unless the build is standalone, not onefile. A onefile exe carries its payload appended after the PE image, and `UpdateResource` would drop or corrupt it.

## Notes for later tasks

- Nuitka sets `__compiled__` but not `sys.frozen`. Its runtime (`MainProgram.c`) never sets `sys.frozen`, so frozen checks must use `paths.is_frozen()`. rmx's `project_root()` and its `gui/__main__` log path now use it too, through a guarded import that falls back to `sys.frozen` when rmx runs without the suite.
- The `.build` folder (`dist/nuitka/ContosoReportingSuite.build`) is kept for fast rebuilds. `dist/` is git-ignored.
