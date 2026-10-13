# Contoso Reporting Tools Suite v2.0.0 — Design

Date: 2026-10-13
Owner: Abdul Raqeeb Khatri
Status: Approved in conversation; awaiting written-spec review

## 1. Goal

Combine four existing, working Contoso tools into one Windows executable with a
uniform, modern, Contoso-branded UI, a shared sign-in (2FA entered once per
launch), a secure Settings page for credentials, a startup logo animation,
security hardening, and beginner-level user documentation.

**Hard constraint:** the functionality of each app, the way it works, and the
way every metric is calculated must not change. Every deviation from current
behaviour is listed explicitly in §11.

## 2. Source apps (reference copies stay untouched)

All under `../Projects to Compile/`.

| Tab | Source project | Package | GUI today | Portal | 2FA | Version |
|---|---|---|---|---|---|---|
| Incident Reports | Incident Report Scraper | `incident_scraper` | PySide6 | Support portal `https://portal.contoso.example` | No | 1.1.0 |
| Resource Matrix | resource-matrix | `rmx` | PySide6 | Support portal (+ Custom Reports) | Yes (TOTP) | 1.6.1 |
| Weekly Time Ledger | Weekly Time Reports | `wtr` | PySide6 | Support portal (+ Custom Reports) | Yes (TOTP) | 1.0.2 |
| Report Downloader | Report Downloader | `report_downloader` | Tkinter | Reports portal `reports.contoso.example` (HTTP) | No | 2.4.0 |

The original project folders are never edited. The suite is a new repo at
`Contoso Reporting Tools Suite/suite/`.

## 3. Approach

**Shell around existing apps.** The four packages are copied into the suite
repo as sub-packages with minimal, targeted edits. A new `reporting_suite` package
provides the shell (window, tabs, splash, theme, footer, credit), the shared
session broker, Settings, Home, and Help. Calculation, scraping, parsing and
report-writing modules are not modified except where §11 lists a change.

Rejected: a unified rewrite (re-implements every metric — violates the hard
constraint); a launcher opening four windows (no uniform UI, no shared sign-in).

## 4. Repository layout

```
suite/
  reporting_suite/
    __init__.py          # SUITE_VERSION = "2.0.0", PRODUCT_NAME
    __main__.py          # entry: splash -> integrity check -> main window
    credit.py            # credit text + integrity checks (see §9)
    shell/
      main_window.py     # top-level QTabWidget + footer
      footer.py          # version + credit footer widget
      splash.py          # animated logo splash (see §8)
      theme.py           # single QSS + palette for the whole suite
      home_tab.py        # overview dashboard
      help.py            # opens bundled PDF guide
    auth/
      broker.py          # SessionBroker: one sign-in per portal per launch
      code_prompt.py     # shared 2FA dialog
    settings/
      settings_tab.py    # credentials + portal URLs + per-app settings
      secrets.py         # keyring wrapper (Windows Credential Manager)
      url_policy.py      # allowed portal hosts
      migrate.py         # one-click import from legacy keyring entries
    adapters/            # thin glue embedding each app as a tab
      incident.py  rmx.py  wtr.py  downloader.py
  apps/
    incident_scraper/  rmx/  wtr/  report_downloader/   # copied packages
  assets/                # Contoso logo, suite icon, splash fragments
  tests/
    suite/               # new tests for reporting_suite
    apps/<app>/          # each app's original tests, run unchanged
    golden/              # before/after output equivalence tests (§12)
  docs/
    user-guide/          # source + screenshots + built PDF
    SECURITY-REPORT.md
  build/                 # PyInstaller spec, version-info resource
```

## 5. Window structure

Top-level tabs: **Home · Incident Reports · Resource Matrix · Weekly Time
Ledger · Report Downloader · Settings**, with a **Help** button in the header.

Each app tab contains that app's existing screens re-arranged as sub-tabs
(e.g. Resource Matrix → Matrix | Roster | Details; Weekly Ledger → Run |
Preview | Rules | Email; Incident → Run | Last Report | Weights; Report
Downloader → Run | Clients | Folders). Exact sub-tab split is decided per app
during implementation by grouping existing widgets — no widget is removed
except the WTR scheduler (§11).

**Home tab:** sign-in status for both portals (signed in / not signed in /
expired), last run time and output link per app, and a static diagram of which
app uses which portal.

**Footer (every screen):**
`Contoso Reporting Tools Suite v2.0.0 · Developed by Abdul Raqeeb Khatri & Claude`

Each app's own version remains visible in an About panel.

## 6. Shared sign-in (SessionBroker)

- One `SessionBroker` per launch, owning credentials-in-use and portal
  sessions **in memory only**. Nothing session-related is written to disk.
- **Support portal:** the first app action needing it calls
  `broker.session("support")`. The broker runs the existing login routine
  (the `wtr`/`rmx` login with the TOTP callback) once, then captures
  Playwright `storage_state` (cookies + localStorage) into memory. Each app
  then creates its own browser context seeded with that state instead of
  logging in. The 2FA prompt is the single shared `code_prompt` dialog.
- **Expiry:** if a seeded context lands on `/login` or `/2fa/verify`, the
  broker invalidates the state and signs in again (one new code). Concurrent
  requests wait on the same sign-in rather than prompting twice.
- **Reports portal:** same pattern; signed in once per launch. The
  "Disconnect" click moves from end-of-run to suite shutdown.
- **Thread model:** each app keeps its current Playwright mode (async for
  Incident, sync for the others) on its own worker thread; only the
  serialisable `storage_state` dict crosses threads.
- **Feasibility gate (first implementation task):** a spike verifies the
  support portal accepts a reused `storage_state` in a new context. If it does
  not, work stops and the user is consulted.
- Session ends when the suite closes.

## 7. Settings and credentials

- Settings tab sections: **Support portal** (URL, username, password),
  **Reports portal** (URL, username, password), plus each app's existing
  non-secret settings pages (weights, output folders, rules, etc.).
- Passwords are stored only in Windows Credential Manager via `keyring`
  under suite-specific service names (`ContosoReportingSuite/SupportPortal`,
  `ContosoReportingSuite/ReportsPortal`), tied to the Windows user. Never in
  files, logs, the exe, or exceptions. Password fields are masked; there is no
  "show password" readback from storage.
- Non-secret settings: `%APPDATA%\Contoso Reporting Suite\settings.json`;
  secret-looking keys are stripped on load/save (pattern from `incident_scraper`).
- **Fresh PC:** no credentials present → Home shows "Set up sign-in" and the
  Settings tab opens; any portal action without credentials routes there.
- **Migration:** if legacy entries exist (`ContosoKBScraper-TicketPortal`,
  `ContosoResourceMatrix`, Report Downloader DPAPI config), Settings offers a
  one-click import. Nothing is imported silently.
- **URL policy:** support-portal URL must be `https://` on `*portal.contoso.example`;
  reports-portal URL must be on `*.contoso.example`. Other hosts are rejected so a
  tampered setting cannot send credentials elsewhere.
- **Reports portal HTTPS:** implementation probes whether
  `https://reports.contoso.example` works. If it does, the user is asked before
  switching the default. If not, it stays HTTP and is flagged in the security
  report as a server-side fix.

## 8. Startup animation

Plays in full on **every launch**. Frameless, centered, ~3 s total:
1. Fragments of the Contoso logo fly in from offset positions with easing and
   assemble into the full logo (`QPropertyAnimation` / `QParallelAnimationGroup`).
2. A small banner slides in beneath: "Contoso Reporting Tools Suite",
   "v2.0.0", "Developed by Abdul Raqeeb Khatri & Claude".
3. Splash fades out as the main window fades in.

App modules load in the background while it plays. Logo fragments are generated
at build time from `Contoso-logo.png` (scripted, reproducible).

## 9. Credit and integrity

Credit string: `Developed by Abdul Raqeeb Khatri & Claude`.

Placements: footer, splash, About dialog, Home tab, exe file properties
(VERSIONINFO: CompanyName, LegalCopyright, FileDescription), PDF user guide,
and every generated output:
- Incident: HTML dashboard footer + Excel cover sheet
- Resource Matrix: PDF footer
- Weekly Ledger: Excel General Report footer row + PDF footer + email body
- Report Downloader: billing CSV is a data file consumed by billing — **not
  modified** (would change its format); credit appears in the run summary log.

These are additive text only; no metric, cell value, column or layout used by
downstream consumers changes.

Integrity: the credit text is assembled from parts stored in several modules;
at startup and before each report write, a check compares the assembled string
and a hash of the credit-bearing modules against constants. On mismatch the
app shows a tamper notice and exits. Honest limit: a PyInstaller exe can be
decompiled; this makes removal laborious, not impossible.

## 10. Uniform UI

- One QSS theme in `reporting_suite/shell/theme.py`: brand `#51639e`, brand-deep
  `#3f4f82`, warm accent `#de9b6f`, background `#eef1f7`, text `#1e2536`,
  muted `#6b7480`; Segoe UI; 4 px spacing unit; consistent buttons, inputs,
  tables, progress bars, tabs.
- Each app's own stylesheet is removed in favour of the suite theme.
  Semantic status colours that carry meaning (Resource Matrix red `#b3261e` /
  amber `#a15c00`; WTR highlight fills in Excel) are preserved.
- Report Downloader's Tkinter GUI (`gui.py`, `splash.py`, `client_list.py`,
  `roster_dialog.py`) is rebuilt in PySide6 with the same fields, validation,
  defaults and behaviour. `worker.py`, `automation/`, `billing.py`,
  `naming.py`, `folders.py`, `roster.py`, `reports.py` are unchanged except
  for the event bridge to Qt and the session-broker hook.

## 11. Explicit behaviour changes (complete list)

1. Sign-in is shared and reused within a launch instead of fresh per run.
2. Report Downloader disconnects at suite close rather than after each run.
3. WTR scheduler UI and `--headless-email` mode removed; "Email now" kept.
4. Incident: `ignore_https_errors=True` removed (TLS verified).
5. Incident: hardcoded absolute path to KB settings file removed; settings
   come from the suite Settings tab.
6. Logs/outputs default to per-user folders
   (`%LOCALAPPDATA%\Contoso Reporting Suite\logs`,
   `Documents\Contoso Reports\<App>`); user-chosen output folders still win.
7. Report Downloader config errors are surfaced instead of silently resetting.
8. Browser: bundled Chromium for all apps (falls back to installed Chrome);
   apps that used `channel="chrome"` now use bundled Chromium first.
9. Credit/version text added to generated reports (§9).
10. Password redaction strengthened (also redacts URL-encoded forms).

Nothing else about inputs, calculations, outputs, or file naming changes.

## 12. Verification

- **Original tests:** every app's existing test suite (~1,800 tests) runs in
  the merged tree; all must pass. Tests that assert removed behaviour (WTR
  scheduler) or old Tk widgets are replaced 1:1 with equivalent Qt tests,
  with each replacement noted.
- **Golden equivalence:** before porting, run each app's report pipeline from
  the original project on recorded inputs (fixtures / saved CSVs / sample store)
  and save outputs. After porting, run the suite's copy on the same inputs and
  compare: Excel cell values, CSV bytes, HTML metric JSON, computed metric
  objects. Additive credit text is excluded from the diff by a precise rule.
- **Suite tests:** broker (single sign-in, concurrent wait, expiry re-auth,
  nothing written to disk), secrets (keyring only, no leaks in logs), URL
  policy, credit integrity, Settings first-run flow.
- **Live smoke (with user present):** sign in once with 2FA, run each app,
  confirm no second prompt.
- **Packaging:** build exe, run on a clean profile with no credentials and no
  Chrome — first-run flow must work.

## 13. Security review

Before/after audit of all four apps plus the suite. Deliverable
`docs/SECURITY-REPORT.md` (and PDF) listing each finding, severity, and action
taken or recommended. Known items going in: HTTP reports portal, TLS ignore,
silent config reset, weak redaction, PII in project folders (not shipped),
`live/cmd.json` arbitrary-JS script (not shipped), dev scripts (not shipped),
hardcoded seed rosters (kept — functional data, flagged). The exe ships no
recon data, sample outputs, raw CSVs, or scripts.

## 14. Documentation

- PDF user guide written for complete beginners: what each app is for, first
  run, setting up sign-in, every tab and sub-tab, every button and field, what
  each output and metric means, troubleshooting, FAQ.
- Annotated screenshots (numbered callouts, arrows) of the real app; real
  names, client names and figures blurred. Captured in a live session with the
  user present.
- Same PDF opens from the in-app Help button (bundled, works offline).

## 15. One-time task: restore deleted portal report

Recreate the saved Custom Report "Resource Matrix monthly v2 (fast)" on the
support portal from `Resource Matrix monthly v2 (fast).txt`, using the existing
`scripts/create_report.py` flow in a live session with the user present.
Stop for explicit user approval before clicking Save. Verify by exporting the
report and confirming the 35-column CSV loads in the Resource Matrix.

## 16. Out of scope

- Unattended scheduled runs under 2FA.
- Changing any metric, formula, threshold, or report layout.
- Server-side changes to either portal.
- Code signing certificate (exe is unsigned unless the user supplies a cert).
