# Reporting Tools Suite

> Four separate reporting tools merged into one Windows desktop app: one window, one sign-in with two-factor entered once per launch, credentials kept in Windows Credential Manager, and a natively compiled build with a one-file installer. Every app still calculates exactly what it did before.

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)
![Qt](https://img.shields.io/badge/PySide6-desktop%20GUI-41cd52?logo=qt)
![Playwright](https://img.shields.io/badge/Playwright-portal%20automation-45ba4b?logo=playwright)
![Nuitka](https://img.shields.io/badge/Nuitka-native%20build-1f6feb)
![Inno Setup](https://img.shields.io/badge/Inno%20Setup-installer-264de4)
![License](https://img.shields.io/badge/license-MIT-green)
![Built with Claude Code](https://img.shields.io/badge/Built%20with-Claude%20Code-d97757?logo=anthropic)

<!-- showcase:banner:start -->
> 🧭 Part of **Abdul Raqeeb Khatri's portfolio**: [📂 Hub](https://github.com/Ark310/portfolio) · [🌐 Site](https://portfolio.khatris.ca) · [💼 Experience](https://github.com/Ark310/experience)
<!-- showcase:banner:end -->

## Overview

By October 2026 a support team was running four separate desktop tools against two internal
portals, all built earlier in the year:

| Tab | Standalone repo | What it does |
|-----|-----------------|--------------|
| Incident Reports | [incident-report-scraper](https://github.com/Ark310/incident-report-scraper) | Scrapes every incident from the support portal into an Excel workbook and an offline HTML dashboard |
| Resource Matrix | [resource-matrix](https://github.com/Ark310/resource-matrix) | Monthly capacity, utilisation and sprint load per department and person |
| Weekly Time Ledger | [weekly-time-reports](https://github.com/Ark310/weekly-time-reports) | Weekly per-person hours report as Excel, PDF and email |
| Report Downloader | [report-downloader](https://github.com/Ark310/report-downloader) | Month-end PDF/Excel dashboard exports per client, plus a billing CSV |

Each tool had its own window, its own sign-in, its own credential store and its own packaging.
When the support portal started asking for a 30-second authenticator code, a morning of reporting
meant typing a code several times. The suite puts all four in one app. A **shared session broker**
signs in to each portal once per launch, with one shared two-factor prompt, and every tab reuses
that session.

The hard rule from the design spec: **no app's behaviour or metric calculation may change.** All
ten intended differences are listed in the spec. A golden-output harness compares the suite's
copy of each app against the original on recorded inputs.

<!-- showcase:why-impact:start -->
## 💡 Why I Built It

A support team ran four separate reporting tools against two internal portals, each with its own window, sign-in and credential store. Once the support portal required a 30-second authenticator code, a morning of reporting meant typing codes again and again. I wanted one app with one sign-in per launch, without changing how any report is calculated.

## 📈 Impact

- Four desktop tools merged into one window with a single shared sign-in. The live smoke test showed exactly one 2FA prompt per session across all four apps.
- Every metric preserved: each app's original tests run in the merged tree (1,613 passing on day one), and a golden-output harness compares the suite's copies against the originals.
- Shipped as a natively compiled Nuitka build with a per-user installer that needs no admin rights. Passwords live only in Windows Credential Manager.

`4 apps → 1` · `1 sign-in per launch` · `62 commits in 15 days`
<!-- showcase:why-impact:end -->

## Features

- **One window, five tabs**: Home, the four apps, and Settings, under one Qt theme (brand palette, Segoe UI, 4 px grid). Status colours that carry meaning (red and amber flags) keep their original values.
- **Shared sign-in with 2FA**: `SessionBroker` runs the existing login routine once per portal, keeps the Playwright `storage_state` in memory only, and gives each app a fresh browser context seeded with it. Concurrent requests wait on the same sign-in rather than prompting twice. If the portal bounces a seeded context to `/login` or `/2fa/verify`, the broker signs in again with one new code. The sign-in progress shows on Home and Settings.
- **Credentials in Windows Credential Manager**: passwords live only in `keyring` under suite-specific service names, never in files, logs or exceptions. Other settings live in a JSON store that strips any secret-looking keys. Legacy entries from the standalone apps can be imported with one click, and nothing is imported silently.
- **Portal URL policy**: each portal URL must match an allowed scheme and host pattern, so a tampered setting cannot send credentials to another host. Redirects are checked too.
- **Settings that sync both ways**: each app's real settings (weights, rules, output folders) can be edited on the Settings page or in the app's own tab, and both stay in sync.
- **Home dashboard**: portal session status, the last run and output of each app, open-report buttons, key numbers, and a getting-started checklist.
- **Report Downloader ported from Tkinter to PySide6**: every widget, default, validator and message is checked off in [`docs/rd-port-inventory.md`](docs/rd-port-inventory.md), and the Tk tests were ported 1:1 to Qt.
- **Credit line on every output**: the footer, splash, About box, exe version resource and every generated report carry the version and credit. Report Downloader's billing CSV is the exception, because changing it would change a file another team consumes.
- **Layered anti-tamper**: the credit line is assembled from parts in four packages and checked against a SHA-256 before anything is drawn or written. The frozen build also bakes in an obfuscated manifest of shipped files and an HMAC-signed exe self-check, and uses coded exit paths. The spec calls it what it is: "deliberately hard to bypass, not impossible", and annoying but never harmful.
- **Natively compiled, one-file installer**: a Nuitka `--standalone` build compiles the suite and all four apps to native code with bundled Chromium. A per-user Inno Setup installer needs no admin rights and upgrades in place.
- **Security review**: a before/after audit of all four apps plus the suite, with each finding's severity and remediation, in [`docs/SECURITY-REPORT.md`](docs/SECURITY-REPORT.md) (also reachable from About inside the app).
- **Beginner user guide**: an HTML-to-PDF guide with numbered, annotated screenshots built by `scripts/capture_screens.py`, `scripts/annotate.py` and `scripts/build_guide.py`. A test checks that every UI label quoted in the guide exists in the code.

## Tech Stack

| Area | Choice |
|------|--------|
| GUI | PySide6 6.11 (Qt 6), one QSS theme |
| Portal automation | Playwright 1.49 (bundled Chromium); async for Incident Reports, sync for the others |
| Secrets | `keyring` (Windows Credential Manager) |
| Reports | openpyxl, Qt PDF, HTML dashboard, VADER sentiment |
| Build | Nuitka 4.3 `--standalone` (MinGW64), PyInstaller spec kept as a fallback |
| Installer | Inno Setup 6, per-user, `PrivilegesRequired=lowest` |
| Tests | pytest, pytest-asyncio, pytest-mock; golden-output harness |

## Architecture

```mermaid
flowchart LR
    subgraph shell["reporting_suite (shell)"]
        SPL[splash] --> MW[main window + theme]
        MW --> HOME[Home tab]
        MW --> SET[Settings tab]
        CR[credit + integrity] -.checks.-> MW
    end
    subgraph auth["reporting_suite.auth"]
        BR[SessionBroker<br/>storage_state in memory]
        CP[shared 2FA prompt]
        BR --> CP
    end
    subgraph adapters["reporting_suite.adapters"]
        A1[incident] & A2[rmx] & A3[wtr] & A4[downloader]
    end
    subgraph apps["apps/ (original packages, minimal edits)"]
        IS[incident_scraper] & RX[rmx] & WT[wtr] & RD[report_downloader]
    end
    MW --> adapters
    A1 --> IS
    A2 --> RX
    A3 --> WT
    A4 --> RD
    IS & RX & WT -->|seeded context| BR
    RD -->|seeded context| BR
    BR -->|one sign-in per launch| SP[(Support portal)]
    BR --> RP[(Reports portal)]
    SET --> KR[(Windows Credential Manager)]
    SET --> JS[(settings.json)]
```

```
reporting_suite/      shell, auth (broker, 2FA prompt), settings (store, secrets, url_policy, migrate),
                      adapters (one per app), security (integrity, redaction, logs), assets
apps/                 incident_scraper, rmx, wtr, report_downloader: the four apps as sub-packages
tests/suite/          tests for the shell, broker, settings, credit, tamper layers, installer
tests/apps/<app>/     each app's original tests, run unchanged apart from documented skips
tests/golden/         golden-output harness (originals vs suite copies)
build/                Nuitka build, PyInstaller spec, version resource, Inno Setup script
scripts/              asset generation, guide build, screenshot capture/annotation, smoke tests
docs/                 design specs and plans, security report, port inventory, spikes, user guide source
```

## Getting Started

Windows 10/11 and Python 3.12.

```powershell
git clone https://github.com/Ark310/reporting-tools-suite.git
cd reporting-tools-suite
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m playwright install chromium

# run from source (puts apps/ on sys.path itself)
.venv\Scripts\python -m reporting_suite

# tests: one pytest process per group (the apps' conftests set process-wide Qt state)
.venv\Scripts\python scripts\run_tests.py

# native build, then the installer (needs Inno Setup 6)
.venv\Scripts\python build\nuitka_build.py
.venv\Scripts\python build\make_installer.py
```

`scripts/make_assets.py` regenerates the splash fragments, `suite.ico` and the installer
bitmaps from `reporting_suite/assets/Contoso-logo.png`.

## Configuration

Everything is set from the **Settings** tab on first launch. Nothing needs editing by hand.

| Setting | Where it is stored |
|---------|--------------------|
| Support portal URL and username | `%APPDATA%\Contoso Reporting Suite\settings.json` |
| Reports portal URL and username | same |
| Portal passwords | Windows Credential Manager (`ContosoReportingSuite/SupportPortal`, `.../ReportsPortal`) |
| Per-app settings (weights, rules, folders) | each app's own settings file, edited through Settings |
| Logs | `%LOCALAPPDATA%\Contoso Reporting Suite\logs` (passwords redacted, URL-encoded forms included) |
| Outputs | `Documents\Contoso Reports\<App>` unless you choose a folder |

The portal hosts in this repo are placeholders (`portal.contoso.example`, `reports.contoso.example`).

## Project Journey

62 commits between **13 Oct 2026** and **27 Oct 2026**, in two rounds, each one spec → plan → TDD tasks.

| Date | Milestone |
|------|-----------|
| 13 Oct | Design spec and plan. Scaffold with the four app packages and their tests copied in and a **test baseline** recorded (1,613 passing in the merged tree on day one). Golden-output harness. Credit and integrity, keyring secrets, URL policy, settings store. |
| 13 Oct | **Feasibility gate:** a live spike proved the support portal accepts a reused `storage_state` in a new browser context ("REUSE WORKS"). Only then were the session broker, shared 2FA prompt and shell built. |
| 13 Oct | Each app embedded as a tab with the shared sign-in. Report Downloader ported from Tkinter to PySide6. The WTR scheduler was removed (an unattended task cannot answer a 2FA prompt). |
| 14–15 Oct | Live end-to-end smoke test with the user present: all four apps passed with exactly one 2FA prompt per session. The live run found three portal changes (ISO leave dates, deep links now blocked, an empty-table message read as a real row), and all three were fixed in the suite. A deleted portal report was recreated from its saved SQL. Annotated, blurred screenshots and the beginner guide followed. |
| 19 Oct | Final whole-branch review fixes and the security report PDF. |
| 21–22 Oct | **Round 2** from user feedback. The Nuitka spike passed, so PyInstaller was replaced with a native build. Added visible sign-in progress, real app settings in Settings with two-way sync, view-last-report buttons, and a richer Home. |
| 26–27 Oct | Help menu and quick tips, layered anti-tamper, off-thread hashing so startup stays fast, and the per-user Inno Setup installer. |

**What didn't work first time:** running every app's tests in one pytest process. The incident and
WTR conftests set Qt's offscreen platform process-wide and `QGuiApplication` is a singleton, so
Resource Matrix's real-PDF test produced a PDF with no text. `scripts/run_tests.py` now runs one
process per group. Hashing the exe on the GUI thread slowed startup visibly, so the hash moved to a
background thread.

## 🤖 Built with AI

Built with [Claude Code](https://claude.com/claude-code) (Claude Opus) using the superpowers
workflow: brainstorm → written spec → implementation plan → subagent-driven TDD tasks → whole-branch
review. Both specs and both plans are in [`docs/superpowers/`](docs/superpowers/).

- **62** commits in 15 days, every one co-authored with Claude (61 Opus, 1 Sonnet)
- **14** Claude Code sessions plus **83** subagent transcripts (task implementers and reviewers)
- About **5,700** lines in `reporting_suite/`, **24,800** in the four apps, **29,300** lines of tests across 156 test files
- Two feasibility gates (session reuse, Nuitka) were run before the work that depended on them. Each gate had a "stop and ask" outcome written into the plan.

The human side set the hard constraint (no change to any metric), approved each of the ten listed
behaviour changes, entered the 2FA codes for every live run, and checked the outputs against the
originals.

## Note on what is not in this repo

The employer's logo, and everything generated from it (splash fragments, icon, installer art),
was replaced by a neutral placeholder. The original user-guide screenshots were removed: real data in
them was blurred, but every shot still showed the company name, logo and portal domain. The 28
screenshots in [`docs/user-guide/screens/`](docs/user-guide/screens) were **recaptured** with
`scripts/capture_screens.py` in a sealed sandbox (a throwaway Windows profile, an in-memory keyring,
and made-up clients, staff, hours and incidents), with the Contoso placeholder brand, then blurred
and annotated by `scripts/annotate.py`. The golden harness's recorded inputs and baselines
(`tests/golden/.data/`), the built user-guide and security-report PDFs, and all build output were
never part of the history.

## License

MIT. See [LICENSE](LICENSE).

<!-- showcase:footer:start -->
---

<p align="center"><a href="https://github.com/Ark310/portfolio">← Back to the portfolio hub</a> · <a href="https://portfolio.khatris.ca">Interactive site</a> · <a href="https://github.com/Ark310/experience">Experience</a></p>

**Related projects:** [Report Downloader](https://github.com/Ark310/report-downloader) · [Weekly Time Reports](https://github.com/Ark310/weekly-time-reports) · [Resource Matrix](https://github.com/Ark310/resource-matrix) · [Incident Report Scraper](https://github.com/Ark310/incident-report-scraper)
<!-- showcase:footer:end -->

## Author

**Abdul Raqeeb Khatri** · [GitHub @Ark310](https://github.com/Ark310)

Designed and built by Abdul Raqeeb Khatri, with Claude Code and Codex as AI pair-programmers.

<sub>Company, portal, client and staff names in this repository are fictional placeholders ("Contoso", `*.contoso.example`).</sub>
