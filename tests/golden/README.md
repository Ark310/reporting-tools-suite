# Golden-output harness

Proves the suite's copies of the four apps (`apps/`) calculate exactly what the
originals in `../Projects to Compile/` calculate. Every change to an app must keep
`pytest tests/golden` green.

## Files

- `capture.py` runs each app's calculation pipeline in its own child process and
  writes one canonical JSON per app (`incident.json`, `rmx.json`, `wtr.json`,
  `downloader.json`).
- `test_golden.py` checks that the baseline is substantive, then captures the suite
  copy and compares it with the baseline. It skips when `.data/baseline/` is absent.
- `test_canonical.py` holds unit tests for canonicalisation, credit filtering, xlsx
  reading and dashboard payload extraction. It uses synthetic data only.
- `.data/` is **gitignored and must never be committed**. It holds real staff and
  client data: `inputs/` and `baseline/`.

## Commands

```bash
# one-off: build the five synthetic billing workbooks
.venv/Scripts/python tests/golden/capture.py --stage-downloader
# capture the baseline from the ORIGINAL projects
.venv/Scripts/python tests/golden/capture.py --source original --out tests/golden/.data/baseline
# compare the suite against it
.venv/Scripts/python -m pytest tests/golden -v
```

`--app rmx` (repeatable) limits a capture to some apps.

## Inputs (`.data/inputs/`)

| Folder | Source |
|---|---|
| `incident_store/` | `Incident Report Scraper/tests/fixtures/mini_store` (synthetic, 2 incidents) |
| `incident_store_real/` | `Incident Report Scraper/output/{data,state}` (real scrape store) |
| `rmx/` | `resource-matrix/Raw Data/known-good-2026-09-22/*` |
| `rmx_calendar/` | `%APPDATA%/ContosoResourceMatrix/portal_{holidays,leave}.json` |
| `wtr_samples/` | `Weekly Time Reports/Sample Output/.` |
| `wtr_scripts/` | `Weekly Time Reports/scripts/replay_samples.py` |
| `downloader/` | built by `--stage-downloader` from `tests/apps/downloader/test_billing.py::_make_workbook` |

## What is captured

- **incident:** for each store, it runs `build_report(...)` with a pinned
  `generated_at`, `version` and `today`. It captures every cell of `incidents.xlsx`,
  the `<script type="application/json" id="slice-data">` payload from `report.html`
  (without its `palette` key, which is presentation), the build result, and
  `last_report.json`. No other HTML is read.
- **rmx:** it does what `MainWindow._refresh` does for every month in the export.
  That covers both bases, with the whole-month window and the month-so-far window
  (where "today" is pinned to the snapshot date), and all three `Attribution` modes.
  Each combination is built three ways: with no calendar (`holidays=None`), with an
  empty calendar (`()`), and with the saved portal calendar loaded through
  `rmx.store.calendar_store`. The result includes each `Matrix` with all its
  properties and the `check_period` verdict.
- **wtr:** for each week in `replay_samples.SAMPLES`, it captures the `WeeklyReport`
  from `build_report` (built the same way `replay()` builds it), the normalisation
  deviations, and every cell of the workbook the engine writes.
- **downloader:** it captures the `BillingRow` for each workbook, its
  classification, and the billing CSV's name and text.

## Rules the harness enforces

- **Originals stay untouched.** Children run with `-B` and
  `PYTHONDONTWRITEBYTECODE=1`. All output goes to temp folders. `APPDATA`,
  `LOCALAPPDATA`, `USERPROFILE` and `HOME` point at a throwaway folder.
- **Provenance.** A child fails if the app package came from the wrong tree, or if
  any module from the other tree was loaded. This stops the suite from being
  compared against itself.
- **No vacuous passes.** A capture fails if it is 1 KB or smaller, if it holds too
  few non-zero numbers, or if an app-specific check fails (no incidents, no rmx
  headcount or utilisation, fewer than 5 wtr weeks, or a short billing CSV).
- **Credit text.** `CREDIT_MARKER = "Developed by Abdul Raqeeb Khatri & Claude"`.
  - In xlsx, any row with a cell that contains the marker is dropped. After that,
    trailing empty cells and rows are dropped too.
  - In other strings, only the *lines* that contain the marker are removed, and
    only when a line is short enough to be a credit line (at most 200 characters
    longer than the marker). A string made only of credit lines disappears. A data
    blob that contains a credit line keeps all its other lines.
- **Canonical form.** Dataclasses contribute their fields and public properties.
  Floats are rounded to 9 places. Decimals, dates and enums become tagged strings.
  Sets are sorted. An unknown type raises instead of falling back to `repr()`.

A failing comparison reports the path to the first difference. It never prints the
values, but the path can include a username or a department.
