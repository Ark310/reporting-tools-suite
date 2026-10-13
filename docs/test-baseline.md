# Test baseline

## Original projects

Run inside each original project with `PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -p no:cacheprovider`
(each project's own pytest.ini applies; interpreter is the suite `.venv`).

- Incident Report Scraper: `204 passed, 4 skipped in 18.47s`
- resource-matrix: `532 passed in 4.76s`
- Weekly Time Reports: `811 passed, 2 deselected in 33.39s` (pytest.ini: `-m "not live"`)
- Report Downloader: `266 passed in 20.06s` (needs `tkcalendar==1.6.1`, added to requirements-dev.txt)

## Suite (`pytest tests/apps -q`)

- incident: 203 passed, 1 skipped, 4 deselected (live tests are deselected by `-m "not live"` instead of skipped)
- rmx: 412 passed, 27 skipped
- wtr: 751 passed, 11 skipped, 2 deselected
- downloader: 247 passed, 10 skipped
- total: 1613 passed, 49 skipped, 6 deselected

## Adjusted tests

All adjustments only add a skip; no test body was changed. Reason is always the old project layout
(or the suite-wide offscreen platform); all are marked "re-enabled in Task 17".

Whole module skipped (import of an old-layout package fails at collection):

- tests/apps/downloader/test_run_summary.py: imports `tests.test_worker` (old project test package path)
- tests/apps/rmx/test_control_lookup.py: needs rmx `scripts/update_report.py`
- tests/apps/rmx/test_export_checks.py: needs rmx `scripts/verify_pushed_report.py`
- tests/apps/rmx/test_session_survival.py: needs rmx `scripts/update_report.py`
- tests/apps/wtr/test_audit_roster.py: needs wtr `scripts/audit_roster.py`
- tests/apps/wtr/test_backfill_holidays.py: needs wtr `scripts/backfill_holidays.py`
- tests/apps/wtr/test_fetch_departments.py: needs wtr `scripts/fetch_departments.py`
- tests/apps/wtr/test_replay_harness.py: needs wtr `scripts/replay_samples.py`

Individual tests skipped:

- downloader/test_branding.py::test_the_icon_generator_colours_track_the_palette: reads project-root `scripts/make_downloader_icon.py`
- downloader/test_build_spec.py (5 tests: resolves_revisions_from_playwrights_own_manifest, never_bundles_firefox_webkit_or_ffmpeg, bundles_the_assets_folder_and_sets_the_icon, resolves_browser_datas_with_correct_directory_names, still_raises_when_a_wanted_browser_directory_is_missing): read project-root `build.spec`
- downloader/test_lazy_imports.py (3 tests): subprocess cwd is pinned to the old project root, so `report_downloader` is not importable (re-enabled in Task 13: retargeted to `report_downloader.qt.panel`, subprocess gets the suite root and `apps/` on PYTHONPATH)
- incident/test_icon.py::test_icon_generated_and_valid: runs project-root `_make_incident_icon.py`
- rmx/test_pdf_export.py::TestTheRealFile::test_it_writes_a_letter_landscape_pdf_with_every_name: passes alone (14 passed) on the default platform, but incident/wtr conftests (as in their originals) set offscreen process-wide and the QGuiApplication is a singleton, so in one session the PDF text is empty. The root conftest no longer sets offscreen
- rmx/test_preflight.py::TestTheRealPortalCode::test_the_update_script_asks_for_nothing_that_is_missing: imports rmx `scripts/update_report.py`
- wtr/test_core_purity.py (2 tests): CORE path computed relative to the old project root
- wtr/test_gui_widgets.py (2 tests): import `tests.test_cli` / `tests.test_portal_login` (old test package path)
- wtr/test_model.py::test_the_version_is_read_from_one_place: reads `wtr/gui/main_window.py` relative to the old project root
- wtr/test_pdf_writer.py (2 tests): subprocess builds sys.path from the old project root

### Task 13: Report Downloader Tk -> PySide6 port

Ported 1:1 to Qt assertions (new file, Tk file deleted):

- `test_client_list.py` (14 tests) -> `test_qt_client_list.py` (14 ported + 1 label check)
- `test_roster_dialog.py` (17 tests) -> `test_qt_roster_dialog.py` (17 ported + Esc/X gate + label check)
- `test_gui_layout.py` save-location tests (5) -> `test_qt_panel.py` (`test_choosing_a_parent_*`, `test_cancelling_*`, `test_a_creation_failure_*`, `test_a_successful_creation_*`)
- `test_lazy_imports.py` `_on_start` tests (3): same file, driven against `DownloaderPanel` instead of `ReportDownloaderApp`

Retired (the thing they test no longer exists in the suite):

- `test_splash.py` (5 tests): the RD splash is replaced by the suite splash (`tests/suite/test_splash.py`)
- `test_gui_layout.py` window sizing (4: `fit_to_screen` cases) and scrolling (3: canvas, scrollregion, masthead outside canvas): the suite window owns sizing and the masthead; each sub-tab is a `QScrollArea` instead (`test_qt_panel.py::test_each_page_scrolls`)
- `test_branding.py` (5): `test_apply_theme_selects_clam_*` (ttk theme removed; the suite QSS styles the panel), and the four masthead/window-title tests (`test_the_window_title_*`, `test_the_masthead_ground_*`, `test_the_logo_label_holds_*`, `test_the_masthead_title_*`): the suite header carries the branding
- `tests/apps/downloader/conftest.py`: the Tk `root` fixture; nothing uses it now

Adjusted:

- `test_branding.py::test_no_hex_colour_literal_lives_outside_palette_py`: scan root moved to `apps/` (it was scanning nothing in the suite layout); the two gui.py literal exemptions are gone because the panel reads `palette.LOG_ERROR` / `LOG_WARNING`
- `test_branding.py::test_every_palette_colour_is_lowercase_css_hex`: also covers the new `LOG_ERROR`, `LOG_WARNING`, `NOTICE_BG`
- `test_worker.py`: unchanged (no test asserted the old "Disconnected cleanly." line)

## Other layout fixes (not test edits)

- `tests/__init__.py` and `tests/apps/__init__.py` added: without them importlib mode named each test package
  `wtr`/`rmx`, shadowing the real app packages.
