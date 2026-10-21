# Contoso Reporting Tools Suite — Round 2 Design

Date: 2026-10-21
Owner: Abdul Raqeeb Khatri
Status: Approved in conversation; awaiting written-spec review
Builds on: `2026-10-13-contoso-reporting-suite-design.md` (all its constraints still bind — in
particular: no change to any app's functionality or metric calculation; credit text verbatim
`Developed by Abdul Raqeeb Khatri & Claude`; suite version 2.0.0; no secrets/PII in repo or bundle).

## 1. Goals (from user feedback after the first build)

1. Visible sign-in progress from the moment a sign-in starts.
2. Each app's real settings editable on the Settings page, two-way synced with the app's own tab.
3. One-click "view last report" buttons per app (folder button for Report Downloader).
4. A richer Home: open-app shortcuts, key numbers, view-report buttons, getting-started checklist.
5. Help audited for completeness and extended; in-app Quick tips.
6. Security Report reachable in About → **Security report**, inside the exe.
7. Much stronger anti-tamper / anti-reverse-engineering, annoying but never harmful.
8. Distribute as a single file: a Windows installer.

## 2. Build & distribution

### 2.1 Native compilation (Nuitka)
- Replace the PyInstaller build with **Nuitka** `--standalone` (folder mode; fast startup), compiling
  `reporting_suite` and all four app packages to native code. No Python bytecode for suite/app modules is
  shipped. Third-party packages may remain as Nuitka handles them.
- Plugins: `pyside6`; include data for Playwright's driver and the bundled Chromium (same revision
  selection logic as the current spec: chromium, chromium_headless_shell, winldd from Playwright's
  `browsers.json`), vaderSentiment lexicon, all assets, the user guide PDF, the Security Report PDF.
- Windows metadata: same version resource strings as today (2.0.0.0; CompanyName, ProductName,
  LegalCopyright and Comments carrying the credit); icon `reporting_suite/assets/suite.ico`;
  `--windows-console-mode=disable`.
- **Feasibility gate (first task):** a spike build must launch, show the splash and window, run the
  offline test of each tab, launch bundled Chromium, and pass the existing frozen-path and bundle
  tests (adapted). If Nuitka cannot support PySide6 + Playwright here, stop and consult the user
  before any fallback.
- PyInstaller spec is kept until the Nuitka build passes, then removed.

### 2.2 Installer (Inno Setup)
- Output: `dist/ContosoReportingSuite-Setup-2.0.0.exe` — the single file to share.
- Per-user install, no admin: `{localappdata}\Programs\Contoso Reporting Tools Suite`
  (`PrivilegesRequired=lowest`).
- Desktop shortcut + Start-menu entry, both using the Contoso icon; standard uninstaller in
  Windows "Installed apps"; AppId stable so re-running a newer setup upgrades in place.
- Installer branding: Contoso logo/colours on the wizard pages; publisher "Contoso
  Ltd"; the credit line on the welcome page and in the uninstaller entry comments.
- Uninstall removes program files only — never the user's settings, keyring entries, or reports.
- Unsigned (code signing remains out of scope unless a certificate is supplied); the guide explains
  the SmartScreen prompt.

## 3. Anti-tamper (layered)

Hard limit (stated to the user): no Windows program can be made impossible to reverse-engineer;
the goal is very hard and very annoying. **Never harmful**: no deletion, corruption, network
reporting, or effect outside the app process.

1. **Distributed credit checks.** The credit string is assembled from parts held in at least four
   compiled modules. Checks run: at startup; on a randomised 2–5 minute timer while running; before
   every report write (all four apps); when About, Help, Settings and the splash open.
2. **Bundle integrity manifest.** At build time, SHA-256 of every shipped file (exe, DLLs/PYDs,
   assets, guide, security report; excluding Chromium's own files which are checked by size+hash of
   a fixed subset) is written into a compiled module. On launch (and once more on a background
   thread shortly after) the app re-hashes and compares; any mismatch, missing or extra code file
   fails the check.
3. **Annoying failure.** On any failed check: show a generic "This copy of the Contoso Reporting
   Tools Suite is damaged and cannot run. (code DRS-<n>)" with a check-specific code drawn from a
   table of many non-sequential codes, then exit. No hint of which check fired. The response is the
   existing latched `tamper.check_or_quit` path extended with the code.
4. **Hidden report stamps.** In addition to the visible credit lines, each output carries a hidden
   stamp: Excel document properties (creator/description), PDF metadata (Author/Creator/Keywords),
   HTML `<meta name="generator">`. Additive only; golden comparison must remain unchanged.
5. **Check coverage tests.** Tests prove each layer fires (monkeypatched part, altered manifest
   entry, missing file) and that the failure path never writes or deletes anything.

## 4. Sign-in feedback

- A reusable `SignInStatus` indicator (spinner + text) shown wherever a sign-in can start:
  Settings → **Test sign-in** (per portal), Home → **Sign in now**, and an app run that triggers the
  shared sign-in (shown in the app tab's header area and on Home's portal card).
- States: `Signing in to <portal>…` → `Waiting for your 2-factor code…` (support portal, while the
  code dialog is open) → `Signed in ✓` (auto-fades after 3 s) or `Sign-in failed: <friendly reason>`.
- Driven by broker events (new `on_progress(portal, state)` alongside `on_change`), marshalled to
  the GUI thread; the 2FA provider reports "waiting for code" / "code submitted".

## 5. App settings in Settings (two-way sync)

- The Settings page's per-app sections host the app's **real** settings widgets (not pointers to
  files):
  - Incident: the existing `SettingsPage` (output folder, workers, pseudonymize, open-last, effort /
    reason / sentiment weights).
  - Resource Matrix: data folder and the existing user-facing options (basis/attribution defaults,
    as exposed in its UI).
  - Weekly Time Ledger: Rules pane and Email pane settings and output folder.
  - Report Downloader: the four save folders and parent-folder chooser.
- One settings model per app, wrapping that app's existing load/save (unchanged file formats and
  locations). Both the app tab and the Settings section bind to the same model; a save from either
  emits `changed`, and the other view reloads. Last writer wins only after reloading from disk
  (no stale overwrite); the store reads the file immediately before writing.
- Credentials remain only in the Support/Reports portal cards.

## 6. View-last-report buttons

| App | Buttons | Source of "last" |
|---|---|---|
| Incident Reports | **Open dashboard**, **Open Excel** | existing `last_report.json` manifest |
| Resource Matrix | **Open last PDF** | path recorded by the suite when Save as PDF completes |
| Weekly Time Ledger | **Open last Excel**, **Open last PDF** | paths from the run result / last-run record |
| Report Downloader | **Open reports folder** | the chosen parent/output folder |

- Shown in each app tab and on the Home card. Disabled until a target exists. Open through the
  existing safe opener (directories or .xlsx/.html/.pdf/.csv only).

## 7. Home

Each app card:
- **Open** button → switches to that app's tab.
- **Key numbers** from the last completed run: Incident — total / open; Weekly Time Ledger — last
  week's total and billable hours; Resource Matrix — company-wide utilisation for the last viewed
  period; Report Downloader — clients done / failed in the last run.
- View-report buttons (§6) and the existing last-run line.

**Getting-started checklist** card: Support sign-in saved; Reports sign-in saved; each app run once;
user guide opened. Ticks itself; can be collapsed ("Hide checklist").

Data source: a suite-owned `%APPDATA%\Contoso Reporting Suite\home_summary.json`, written by the
adapters when each run completes (values the apps already computed and showed — no new
calculations, no change to app files). Read off the GUI thread; corrupt/missing → card shows "—".

## 8. Help & About

- Audit the user guide against the app; add chapters/sections for: installing/upgrading/uninstalling
  via the installer; Home's new cards and checklist; view-report buttons; sign-in status messages;
  Settings sync; "What changed in the portal" (leave date format, incident navigation, empty fault
  table). Regenerate affected screenshots (same blur rules) and rebuild the PDF; label test extended.
- Help button becomes a small menu: **User guide (PDF)**, **Quick tips** (in-app panel with the
  ten most useful how-tos and a link to the guide), **About**.
- About → **Security report** opens the bundled `SECURITY-REPORT.pdf`.

## 9. Verification

- All existing test groups + golden must pass unchanged (`scripts/run_tests.py`).
- New tests for each section above.
- Nuitka build: bundle-contents and required-files tests adapted to the Nuitka layout; tamper smoke
  (altered file → DRS code exit; altered credit part → DRS code exit); clean-profile launch.
- Installer: silent install to a temp per-user location (`/VERYSILENT /CURRENTUSER /DIR=...`),
  launch the installed exe, verify shortcuts created, uninstall silently, verify user data untouched.
- Live check with the user (one 2FA code) from the **installed** app.

## 10. Out of scope
- Code signing; HTTPS for the Reports portal (server-side); any metric or report-layout change.
