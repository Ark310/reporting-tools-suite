# Contoso Reporting Tools Suite — Round 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the user's round-2 feedback: sign-in progress, real two-way-synced app settings in Settings, view-last-report buttons, a richer Home, extended Help/About, layered anti-tamper, and distribution as a natively-compiled (Nuitka) app inside a single per-user Inno Setup installer.

**Architecture:** Feature work lands in `reporting_suite` (shell, settings, auth, adapters) with the four app packages touched only where a button or a settings model must bind to existing app code. The build moves from PyInstaller to Nuitka `--standalone` (gated by a feasibility spike), then Inno Setup wraps the folder into one `Setup.exe`. Anti-tamper adds distributed credit checks, a build-time file-hash manifest compiled into the binary, coded failure exits, and hidden report stamps.

**Tech Stack:** Python 3.12, PySide6 6.11.1, Playwright 1.49.0, Nuitka (latest 2.x, pinned at install), Inno Setup 6 (installed per-user via winget), pytest.

**Spec:** `docs/superpowers/specs/2026-10-21-suite-round2-design.md` (and its parent `2026-10-13-contoso-reporting-suite-design.md`, whose constraints still bind).

## Global Constraints

- No change to any app's functionality or metric calculation; `tests/golden` must stay byte-identical and `scripts/run_tests.py` must pass after every task.
- Credit text verbatim: `Developed by Abdul Raqeeb Khatri & Claude`. Suite version `2.0.0`; Windows file version `2.0.0.0`.
- Palette: brand `#51639e`, brand-deep `#3f4f82`, warm `#de9b6f`, bg `#eef1f7`, text `#1e2536`, muted `#6b7480`; Segoe UI; light Fusion theme (`reporting_suite.shell.theme`).
- Passwords only in Windows Credential Manager; sessions in memory only; nothing that can block on sign-in runs on the GUI thread.
- Anti-tamper is never harmful: no deletion, corruption, network calls, or effects outside the process.
- Installer: per-user, no admin, `{localappdata}\Programs\Contoso Reporting Tools Suite`; uninstall never removes settings, keyring entries or reports.
- The original projects under `../Projects to Compile/` are read-only.
- No secrets or customer PII committed or bundled; screenshots blurred per Task 20 rules of the first plan.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>`.

## Review Focus

1. Settings edited in both places in one session (Settings tab and the app tab) → the last save wins only after re-reading from disk; neither view shows stale values. Pinned in Task 3 (`test_two_views_no_stale_overwrite`).
2. View-report button clicked after the report file was deleted or moved → button disables itself and shows "Report not found", never opens anything else. Pinned in Task 4 (`test_missing_target_disables`).
3. A genuine clean install where `home_summary.json` is absent/corrupt → Home shows "—" and the checklist starts unticked; no crash. Pinned in Task 5 (`test_home_summary_corrupt_is_blank`).
4. Integrity manifest vs a legitimate in-place upgrade (installer over an older install) → no false tamper exit; the installer replaces the whole program folder. Pinned in Task 8 (`installer_upgrade_smoke`).
5. Sign-in cancelled or code timed out → status shows "Sign-in cancelled" and returns to idle; the spinner never spins forever. Pinned in Task 2 (`test_status_returns_to_idle_on_cancel`).

---

### Task 1: Nuitka feasibility spike and build pipeline (GATE)

**Files:**
- Create: `build/nuitka_build.py`, `build/nuitka_data.py` (data-file list builder), `docs/nuitka-spike.md`
- Modify: `reporting_suite/__main__.py` (`configure_playwright_path`), `reporting_suite/shell/help.py` (`bundle_root`), any `sys._MEIPASS` use (grep), `apps/report_downloader/main.py` only if it is reached
- Modify: `requirements-dev.txt` (add `nuitka==<installed version>`, `ordered-set`, `zstandard`)
- Test: `tests/suite/test_frozen_paths.py` (extend), `tests/suite/test_bundle_contents.py` (layout-agnostic)

**Interfaces:**
- Produces: `reporting_suite.shell.paths.bundle_root() -> Path` — the folder holding shipped data: `sys._MEIPASS` under PyInstaller, the exe's folder under Nuitka (`"__compiled__" in globals()` or `getattr(sys, "frozen", False)`), the repo root from source. All asset/doc lookups that previously used `_MEIPASS` go through it.
- Produces: `dist/nuitka/ContosoReportingSuite.dist/ContosoReportingSuite.exe` (Nuitka standalone folder) via `python build/nuitka_build.py`.

- [ ] **Step 1: Install Nuitka in the venv.** `.venv/Scripts/python -m pip install nuitka ordered-set zstandard` and record the version in `requirements-dev.txt`. Nuitka will offer to download its MinGW/zig toolchain on first build; pass `--assume-yes-for-downloads`.
- [ ] **Step 2: Write `reporting_suite/shell/paths.py`** with `bundle_root()` and a test that it returns the repo root from source and, with `sys.frozen=True` monkeypatched and `sys.executable` pointing into a temp folder, returns that folder. Replace every `sys._MEIPASS` usage (`git grep -n _MEIPASS -- reporting_suite apps`) with `bundle_root()`; keep PyInstaller behaviour identical.
- [ ] **Step 3: Write `build/nuitka_data.py`.** It returns the list of `--include-data-dir=SRC=DEST` / `--include-data-files=SRC=DEST` arguments: `reporting_suite/assets`, each `apps/<pkg>/_assets` (merged exactly as `build/suite.spec` does today), `apps/incident_scraper/assets`, `docs/user-guide/Contoso-Reporting-Suite-User-Guide.pdf`, `docs/SECURITY-REPORT.pdf`, `docs/SECURITY-REPORT.md`, vaderSentiment lexicons, and the Playwright browsers selected from `browsers.json` (copy the selection logic from `build/suite.spec`) placed at `ms-playwright/`.
- [ ] **Step 4: Write `build/nuitka_build.py`.**
  ```python
  args = [sys.executable, "-m", "nuitka", "--standalone", "--assume-yes-for-downloads",
          "--enable-plugin=pyside6", "--include-package=reporting_suite", "--include-package=incident_scraper",
          "--include-package=rmx", "--include-package=wtr", "--include-package=report_downloader",
          "--include-package=playwright", "--include-package-data=playwright",
          "--include-package=keyring.backends", "--include-module=win32timezone",
          "--windows-console-mode=disable", f"--windows-icon-from-ico={ICO}",
          "--company-name=Contoso Ltd", "--product-name=Contoso Reporting Tools Suite",
          "--file-version=2.0.0.0", "--product-version=2.0.0.0",
          "--file-description=Contoso Reporting Tools Suite",
          "--copyright=© 2026 Contoso Ltd · Developed by Abdul Raqeeb Khatri & Claude",
          "--output-dir=dist/nuitka", "--output-filename=ContosoReportingSuite.exe",
          *nuitka_data.args(), "reporting_suite/__main__.py"]
  ```
  with `PYTHONPATH` including `apps/`. Nuitka's own `--windows-*` flags write the version resource; add a post-step that writes the `Comments` string (`Developed by Abdul Raqeeb Khatri & Claude`) with `pywin32`'s `UpdateResource` if Nuitka has no flag for it.
- [ ] **Step 5: Build and smoke.** Run the build (expect 30–60 min first time). Then:
  - `pytest tests/suite/test_bundle_contents.py tests/suite/test_frozen_paths.py -q` with `SUITE_DIST=dist/nuitka/ContosoReportingSuite.dist` (make the tests read the dist root from that env var, defaulting to the PyInstaller path).
  - Clean-profile launch as in the first plan's Task 17: alive after 12 s, `suite.log` shows "opened on Settings".
  - From the dist folder, launch bundled Chromium via Playwright (headless) — proves the browser path.
  - Confirm no `.pyc` for `reporting_suite`, `incident_scraper`, `rmx`, `wtr`, `report_downloader` modules exists in the dist (`find dist/nuitka -name "*.pyc" | grep -E "reporting_suite|incident_scraper|rmx|wtr|report_downloader"` → empty).
- [ ] **Step 6: Gate decision.** Record results in `docs/nuitka-spike.md`. If any check fails after reasonable effort (≤3 focused fix attempts per failure), STOP and report BLOCKED with specifics — the controller consults the user. Do not fall back silently.
- [ ] **Step 7: Commit** `build: Nuitka standalone build pipeline (spike passed)`.

### Task 2: Sign-in status indicator

**Files:**
- Modify: `reporting_suite/auth/broker.py` (progress events), `reporting_suite/auth/code_prompt.py` (report waiting/submitted)
- Create: `reporting_suite/shell/signin_status.py`
- Modify: `reporting_suite/settings/settings_tab.py` (`PortalSection` shows status), `reporting_suite/shell/home_tab.py` (portal cards), `reporting_suite/__main__.py` (bridge wiring)
- Test: `tests/suite/test_signin_status.py`

**Interfaces:**
- Produces: `SessionBroker.on_progress: list[Callable[[str, str, str], None]]` called with `(portal, state, detail)`; states: `"signing_in"`, `"waiting_code"`, `"code_submitted"`, `"signed_in"`, `"failed"`, `"cancelled"`. `get_state` emits `signing_in` when it begins a sign-in, `signed_in` on success, `cancelled` on `SignInCancelled`, `failed` (detail = friendly text from `settings_tab.friendly_error`) on other errors. Never emitted while holding the lock.
- Produces: `GuiCodeProvider(progress: Callable[[str], None] | None = None)`; calls `progress("waiting_code")` when the dialog opens and `progress("code_submitted")` when a code is returned.
- Produces: `signin_status.SignInStatus(QWidget)` with `.set_state(state: str, detail: str = "")`, a `QLabel` text and an animated spinner (`QTimer`-driven rotating arc painted in `paintEvent`, brand colour). Texts: `signing_in` → "Signing in to {Portal} portal…"; `waiting_code` → "Waiting for your 2-factor code…"; `code_submitted` → "Checking your code…"; `signed_in` → "Signed in ✓" (hides after 3 s); `failed` → "Sign-in failed: {detail}"; `cancelled` → "Sign-in cancelled" (hides after 3 s). Spinner visible only for the first three states.

- [ ] **Step 1: Failing tests:** broker emits `signing_in` then `signed_in` around one sign-in; `cancelled` on `SignInCancelled`; `failed` with friendly text on `CredentialsMissing`; callbacks run without the lock (a callback that calls `broker.peek` must not deadlock); `SignInStatus` texts per state; spinner stops on `signed_in`/`failed`/`cancelled` (`test_status_returns_to_idle_on_cancel`); a worker-thread progress event reaches the widget via the queued bridge.
- [ ] **Step 2: Implement** the broker events, provider hooks and widget.
- [ ] **Step 3: Wire:** `PortalSection` embeds a `SignInStatus` next to its buttons; Home portal cards embed one; `__main__.build_window` adds a `_SessionBridge`-style queued relay for `on_progress` and routes `(portal, state, detail)` to both widgets of that portal. The provider passed to `portals.support_sign_in` gets `progress=lambda s: bridge.progress("support", s, "")`.
- [ ] **Step 4: Visual QA** — grab Settings and Home in each state to `build/out/signin-*.png` and look.
- [ ] **Step 5: Run** `pytest tests/suite -q`; **commit** `feat(auth): visible sign-in progress on Settings and Home`.

### Task 3: Real app settings in Settings, two-way sync

**Files:**
- Create: `reporting_suite/settings/app_models.py`
- Modify: `reporting_suite/adapters/incident.py`, `rmx.py`, `wtr.py`, `downloader.py` (replace `_settings_widget()` pointer panels)
- Modify (binding only, no behaviour change): `apps/incident_scraper/gui/settings_dialog.py` (`SettingsPage` gains `reload()` and emits `saved`), `apps/wtr/gui/rules_panel.py` and `email_panel.py` (`reload()`/`saved`), `apps/report_downloader/qt/panel.py` (folders page `reload()`/`saved`), rmx settings widget (see Step 1)
- Test: `tests/suite/test_settings_sync.py`

**Interfaces:**
- Produces: `app_models.AppSettingsModel(QObject)` with `changed = Signal()`, `load() -> dict`, `save(values: dict) -> None` (re-reads the file immediately before writing and merges only the keys this view owns), constructed per app with that app's existing load/save functions: incident `appconfig.load/save`; wtr `store.config.load/save`; downloader `config.load/save` (honours `read_failed`); rmx `store.settings.load/save`.
- Produces: `app_models.model_for(app: str) -> AppSettingsModel` (one shared instance per app per process).
- Each app view (tab page and Settings section) calls `model.save(...)` on its Save and connects `model.changed` → its `reload()`.

- [ ] **Step 1: Inventory** each app's user-editable settings UI and its load/save functions; write it to `docs/settings-sync-inventory.md` (fields, file path, which widget). For rmx, identify the user-facing options (data folder, defaults the GUI exposes) and the widget that edits them; if rmx has no settings widget, build `reporting_suite/adapters/rmx_settings.py` exposing exactly the fields `rmx.store.settings.Settings` already persists that its GUI lets users change — no new settings.
- [ ] **Step 2: Failing tests:** saving in the Settings-tab view updates the app-tab view's widgets (and vice versa) within one event-loop turn; `test_two_views_no_stale_overwrite` (view A loads, view B saves field X, view A saves field Y → file has both X and Y); file format and location unchanged (compare JSON keys before/after); downloader with `read_failed=True` never writes.
- [ ] **Step 3: Implement** `app_models.py` and bind both views per app. In Settings, each app section shows a second instance of the app's real settings widget (not a pointer), titled with the app name.
- [ ] **Step 4: Run** `scripts/run_tests.py`; golden unchanged. **Commit** `feat(settings): real app settings in Settings, two-way synced`.

### Task 4: View-last-report buttons

**Files:**
- Create: `reporting_suite/shell/report_links.py`
- Modify: `reporting_suite/adapters/*.py` (add buttons to each app tab; record last paths), `reporting_suite/__main__.py` (`open_output` reuse)
- Modify (signal hooks only): `apps/rmx/gui/main_window.py` (emit the saved PDF path after Save as PDF succeeds), `apps/wtr/gui/main_window.py` (emit saved Excel/PDF paths), if those paths are not already reachable from the adapter
- Test: `tests/suite/test_report_links.py`

**Interfaces:**
- Produces: `report_links.ReportLinks(QWidget)` with `.set_targets({"Open dashboard": path|None, ...})`; each button enabled only when its path exists; click → the existing safe opener (`__main__.open_output`, dirs or .xlsx/.html/.pdf/.csv only); a target that vanished → button disables and its tooltip says "Report not found".
- Produces: `report_links.last_reports(app: str) -> dict[str, str | None]` reading: incident `last_report.json` (html, xlsx); rmx/wtr from `home_summary.json` keys `last_pdf`, `last_xlsx` written by the adapter on save; downloader → the configured parent output folder.
- Buttons: Incident **Open dashboard**, **Open Excel**; Resource Matrix **Open last PDF**; Weekly Time Ledger **Open last Excel**, **Open last PDF**; Report Downloader **Open reports folder**.

- [ ] **Step 1: Failing tests:** each app's buttons present with exact labels; disabled with no targets; `test_missing_target_disables`; an `.exe` target is refused by the opener; rmx Save as PDF records `last_pdf`.
- [ ] **Step 2: Implement**; place the `ReportLinks` row at the top-right of each app tab.
- [ ] **Step 3: Run** `pytest tests/suite tests/apps -q`; **commit** `feat: view-last-report buttons for every app`.

### Task 5: Richer Home

**Files:**
- Create: `reporting_suite/shell/home_summary.py`, `reporting_suite/shell/checklist.py`
- Modify: `reporting_suite/shell/home_tab.py`, `reporting_suite/adapters/*.py` (write summaries on run completion), `reporting_suite/__main__.py`
- Test: `tests/suite/test_home_rich.py`

**Interfaces:**
- Produces: `home_summary.path() -> Path` (`%APPDATA%\Contoso Reporting Suite\home_summary.json`), `read() -> dict` (missing/corrupt → `{}`, never raises), `update(app: str, **values) -> None` (read-merge-atomic-write). Keys per app: incident `{"total": int, "open": int, "when": iso}`; wtr `{"total_hours": float, "billable_hours": float, "week": "MM-DD to MM-DD", "when": iso, "last_xlsx": str, "last_pdf": str}`; rmx `{"utilisation_pct": float, "period": str, "when": iso, "last_pdf": str}`; downloader `{"done": int, "failed": int, "when": iso}`; checklist flags under `"_checklist"`.
- Values come only from results the apps already produced (incident summary dict / KPIs in the built context; WTR `WeeklyReport` grand total and billable split shown in its preview; rmx company-wide row of the shown matrix; RD `SummaryEvent`). No new calculations.
- Produces: `HomeTab` app cards gain **Open** (switches tab), a key-numbers line, and a `ReportLinks` row; a `checklist.Checklist` card with items: "Support portal sign-in saved", "Reports portal sign-in saved", "Ran Incident Reports", "Ran Resource Matrix", "Ran Weekly Time Ledger", "Ran Report Downloader", "Opened the user guide"; a **Hide checklist** link persisted in `home_summary["_checklist"]["hidden"]`.

- [ ] **Step 1: Failing tests:** `test_home_summary_corrupt_is_blank`; Open button switches to the right tab index; key numbers render from a summary fixture; checklist ticks from flags and credentials; Hide persists; summary written by each adapter on a simulated run completion (monkeypatched signals/events); reads happen off the GUI thread (reuse `_HomeRefresher`).
- [ ] **Step 2: Implement.** Keep the "How it connects" diagram.
- [ ] **Step 3: Visual QA** grab Home with a populated summary → `build/out/home2.png`.
- [ ] **Step 4: Run** tests; **commit** `feat(home): shortcuts, key numbers, report buttons, getting-started checklist`.

### Task 6: Help menu, Quick tips, About → Security report

**Files:**
- Modify: `reporting_suite/shell/header.py` (Help → menu), `reporting_suite/shell/help.py`, `reporting_suite/shell/about.py`
- Create: `reporting_suite/shell/quick_tips.py`
- Test: `tests/suite/test_help_menu.py`

**Interfaces:**
- Produces: Help button opens a `QMenu` with **User guide (PDF)**, **Quick tips**, **About**. `quick_tips.QuickTipsDialog` — branded dialog with ten numbered how-tos (set up sign-in; enter the 2FA code; refresh Resource Matrix; run the weekly ledger; run incidents; download client reports; open last reports; change app settings; where files are saved; what to do if sign-in fails), each 1–3 sentences, plus a button **Open the full user guide**. About's **Security report** link opens `bundle_root()/docs/SECURITY-REPORT.pdf` via the same copy-then-open path as the guide; missing → friendly message.
- Every quoted label in Quick tips must exist in the code (extend `tests/suite/test_guide_labels.py` pattern to this dialog).

- [ ] **Step 1: Failing tests** for menu actions, tips count/labels, security PDF open path and missing-file message.
- [ ] **Step 2: Implement; Step 3: run; Step 4: commit** `feat(help): help menu, quick tips, security report in About`.

### Task 7: Layered anti-tamper

**Files:**
- Modify: `reporting_suite/credit.py`, `reporting_suite/shell/tamper.py`
- Create: `reporting_suite/settings/_sig3.py`, `reporting_suite/auth/_sig4.py` (credit parts stay inside `reporting_suite`)
- Create: `reporting_suite/security/integrity.py`, `reporting_suite/security/_manifest.py` (generated at build; committed placeholder with `MANIFEST = None` meaning "source run — skip")
- Modify: `build/nuitka_build.py` (generate `_manifest.py` before compiling; restore placeholder after)
- Modify (additive): report writers' hidden stamps — `apps/incident_scraper/report/excel_writer.py` (workbook properties), `apps/incident_scraper/report/html_dashboard.py` (`<meta name="generator">`), `apps/wtr/report/excel_writer.py` (workbook properties), `apps/wtr/report/pdf_writer.py` and `apps/rmx/gui/pdf_export.py` (`QPdfWriter.setCreator/setTitle` metadata)
- Modify: `reporting_suite/__main__.py`, `reporting_suite/shell/{about,help,splash}.py`, `reporting_suite/settings/settings_tab.py` (call checks)
- Test: `tests/suite/test_tamper_layers.py`

**Interfaces:**
- Produces: credit assembled from parts in `_sig.py`, `shell/_sig2.py`, `settings/_sig3.py`, `auth/_sig4.py`; `credit.verify()` unchanged signature.
- Produces: `tamper.check_or_quit(parent=None, *, site: str) -> bool` — `site` selects the exit code from `tamper.CODES: dict[str, str]` (≥ 12 non-sequential codes like `"DRS-4127"`); notice text: `This copy of the Contoso Reporting Tools Suite is damaged and cannot run. (code {code})`; latched once; exit code 3; writes nothing.
- Produces: `integrity.verify_bundle(root: Path) -> str | None` — returns `None` if `_manifest.MANIFEST is None` (source) or all files match; else the first failure kind (`"missing"`, `"changed"`, `"extra-code"`). Hashes SHA-256 of every file listed; "extra-code" = any `.dll`/`.pyd`/`.exe` in the program folder not in the manifest (Chromium dir checked by a fixed subset recorded at build). Runs at startup (blocking, before the window) and again on a background thread 20–40 s later (result marshalled to the GUI thread → `check_or_quit(site="bundle-late")`).
- Produces: periodic check: `QTimer` with random 120–300 s interval calling `check_or_quit(site="timer")`.
- Report writers call `credit.verify()` (already, via `credit_line_for_reports`) and add the hidden stamp text `Contoso Reporting Tools Suite v2.0.0 · Developed by Abdul Raqeeb Khatri & Claude`.

- [ ] **Step 1: Failing tests:** each part file tamper → `TamperError`; each site maps to a distinct code; notice text exact; latched; the failure path writes/deletes nothing (watch a temp dir); `verify_bundle` detects changed, missing and extra-code files on a fixture folder + manifest; manifest generation script round-trip; hidden stamps present in Excel properties / PDF metadata / HTML meta; golden unchanged (stamps are properties/metadata not compared by golden — confirm).
- [ ] **Step 2: Implement**; wire checks at startup, timer, About/Help/Settings/splash opens, and before report writes (already via `credit_line_for_reports`).
- [ ] **Step 3: Run** `scripts/run_tests.py`; **commit** `security: layered anti-tamper (distributed credit, bundle manifest, coded exits, hidden stamps)`.

### Task 8: Inno Setup installer

**Files:**
- Create: `build/installer.iss`, `build/make_installer.py`, `build/installer_assets/` (wizard images generated from the logo by `scripts/make_assets.py`)
- Test: `tests/suite/test_installer_script.py` (static checks), `scripts/installer_smoke.py` (dev-only, real install/uninstall)

**Interfaces:**
- Produces: `dist/ContosoReportingSuite-Setup-2.0.0.exe`.
- `installer.iss` essentials:
  ```
  [Setup]
  AppId={{8C1F6A2E-5B7D-4E3A-9D21-DA7A50F7C0DE}
  AppName=Contoso Reporting Tools Suite
  AppVersion=2.0.0
  AppPublisher=Contoso Ltd
  AppComments=Developed by Abdul Raqeeb Khatri & Claude
  DefaultDirName={localappdata}\Programs\Contoso Reporting Tools Suite
  PrivilegesRequired=lowest
  DisableProgramGroupPage=yes
  OutputDir=..\dist
  OutputBaseFilename=ContosoReportingSuite-Setup-2.0.0
  SetupIconFile=..\reporting_suite\assets\suite.ico
  UninstallDisplayIcon={app}\ContosoReportingSuite.exe
  WizardImageFile=installer_assets\wizard.bmp
  WizardSmallImageFile=installer_assets\wizard_small.bmp
  Compression=lzma2/ultra64
  SolidCompression=yes
  [Files]
  Source: "..\dist\nuitka\ContosoReportingSuite.dist\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
  [InstallDelete]
  Type: filesandordirs; Name: "{app}\*"
  [Icons]
  Name: "{userdesktop}\Contoso Reporting Tools Suite"; Filename: "{app}\ContosoReportingSuite.exe"
  Name: "{userprograms}\Contoso Reporting Tools Suite"; Filename: "{app}\ContosoReportingSuite.exe"
  [Run]
  Filename: "{app}\ContosoReportingSuite.exe"; Description: "Start Contoso Reporting Tools Suite"; Flags: nowait postinstall skipifsilent
  ```
  (`[InstallDelete]` clears the old program folder so an upgrade never leaves extra files that would trip the integrity manifest.) Welcome page text includes the credit line.

- [ ] **Step 1: Install Inno Setup** per-user: `winget install --id JRSoftware.InnoSetup --scope user --accept-package-agreements --accept-source-agreements`; locate `ISCC.exe` and record its path in `build/make_installer.py` lookup list.
- [ ] **Step 2: Generate wizard bitmaps** (164×314 and 55×58, brand colours + logo) in `scripts/make_assets.py`.
- [ ] **Step 3: Static tests** on `installer.iss` (PrivilegesRequired=lowest, per-user dir, AppComments credit, InstallDelete present, no `{userappdata}`/`{localappdata}\Contoso Reporting Suite` in any delete section).
- [ ] **Step 4: Build** `python build/make_installer.py` (runs ISCC).
- [ ] **Step 5: `scripts/installer_smoke.py`:** silent install to a temp dir (`/VERYSILENT /CURRENTUSER /SUPPRESSMSGBOXES /DIR=<tmp>`), assert exe exists and shortcuts were created (desktop + Start menu `.lnk`), launch with a clean temp profile → alive 12 s → `suite.log` "opened on Settings", terminate; `installer_upgrade_smoke`: run the same installer again over it → launches with no tamper exit; silent uninstall (`unins000.exe /VERYSILENT`) → program dir gone, a pre-seeded `%APPDATA%\Contoso Reporting Suite\settings.json` in the temp profile still present. Remove the test shortcuts afterwards. NEVER take desktop screenshots.
- [ ] **Step 6: Commit** `build: per-user Inno Setup installer`.

### Task 9: Guide, screenshots and docs refresh

**Files:**
- Modify: `docs/user-guide/guide.html`, `docs/user-guide/callouts.yaml`, `scripts/capture_screens.py`; regenerate `docs/user-guide/screens/*` and the guide PDF
- Modify: `docs/SECURITY-REPORT.md` (+ regenerate PDF): add Nuitka, manifest, coded exits, hidden stamps, installer; update S-26/S-27 residual risk
- Test: `tests/suite/test_guide_labels.py` (extend)

- [ ] **Step 1:** Re-capture changed screens (Home, Settings with real app settings, each app tab's report buttons, sign-in states, Help menu, Quick tips, About) with the same blur/annotation rules; visually check every new image for PII.
- [ ] **Step 2:** Guide additions: Installing / upgrading / uninstalling (installer wizard steps, SmartScreen), Home's cards and checklist, report buttons, sign-in messages, Settings sync, "What changed in the portal" (ISO leave dates, incident navigation, empty fault table), Help menu & Quick tips. Remove "unzip the folder" instructions.
- [ ] **Step 3:** Rebuild guide + security PDFs; label test passes.
- [ ] **Step 4: Commit** `docs: guide and security report for round 2`.

### Task 10: Final build, installer and live check

- [ ] **Step 1:** `scripts/run_tests.py` all green.
- [ ] **Step 2:** `python build/nuitka_build.py` → `python build/make_installer.py`.
- [ ] **Step 3:** Bundle tests against the Nuitka dist; tamper smoke on a copy of the dist (flip one byte in a shipped asset → launch exits with a DRS code; restore); `scripts/installer_smoke.py` incl. upgrade.
- [ ] **Step 4:** Remove the PyInstaller spec and `build/build.bat` (Nuitka is now the build), update `docs/test-baseline.md` and `build_spec` tests accordingly.
- [ ] **Step 5 (user present):** user runs `ContosoReportingSuite-Setup-2.0.0.exe`, opens the installed app from the desktop shortcut, signs in once (2FA), runs Resource Matrix, Weekly Time Ledger, Report Downloader; checks Help, About → Security report, view-report buttons, Settings sync. Record in `docs/live-smoke-<date>.md`.
- [ ] **Step 6: Commit** `build: round 2 release (Nuitka + installer)`.

## Final verification
- Whole-branch review (most capable model) from `c65b363` to HEAD; one fix wave; then superpowers:finishing-a-development-branch.
