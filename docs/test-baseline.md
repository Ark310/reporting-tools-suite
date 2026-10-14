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

### Task 10: Weekly Time Ledger tab

wtr after Task 10: 722 passed, 10 skipped, 2 deselected (was 751 passed, 11 skipped: 29 passed and
1 skipped test removed, listed below).

Removed, reason "WTR scheduler removed (spec §11.3)":

- `test_notify.py` (9, the whole `# --- schedule` section; the module import of `wtr.notify.schedule`
  went with them): `test_the_weekly_task_is_registered_with_the_schedule_asked_for`,
  `test_the_task_runs_only_when_logged_on`, `test_the_executable_path_is_quoted`,
  `test_an_invalid_day_or_time_is_refused_before_shelling_out`,
  `test_a_failed_registration_raises_rather_than_reporting_success`,
  `test_unregister_is_idempotent_when_the_task_is_already_gone`,
  `test_unregister_raises_on_a_real_failure`, `test_task_status_reports_none_when_there_is_no_task`,
  `test_task_status_parses_the_reported_status`
- `test_gui_widgets.py` schedule widgets (5): `test_scheduling_is_refused_without_a_recipient`,
  `test_enabling_the_schedule_reports_the_real_status`,
  `test_a_failed_registration_is_reported_not_claimed_as_success`,
  `test_the_panel_does_not_query_the_real_scheduler_on_construction`,
  `test_the_panel_states_the_logged_on_constraint` (`LOGGED_ON_NOTE` was the weekly task's note)
- `test_gui_widgets.py` Check button (4, plus helper `_stamped`):
  `test_check_says_when_it_checked_so_a_second_press_is_visible`,
  `test_a_failure_to_ask_windows_is_never_reported_as_not_scheduled`,
  `test_a_real_schedule_is_reported_with_its_status_and_the_check_time`,
  `test_refresh_returns_the_text_it_displayed`
- `test_gui_widgets.py` weekly list and weekly-only validation (4, plus helper `_runner_with_task`):
  `test_the_test_list_and_the_weekly_list_are_separate`,
  `test_the_schedule_is_refused_when_only_the_test_list_is_filled`,
  `test_validate_fails_loudly_when_there_are_no_weekly_recipients`,
  `test_validate_says_when_no_task_is_registered_yet`
- `test_gui_widgets.py::test_the_scheduled_run_emails_the_weekly_list_not_the_test_list` (was skipped,
  "re-enabled in Task 17"; it tested the scheduled `--headless-email` run, so it is retired instead)

Removed, reason "WTR scheduler removed (spec §11.3)" (`wants_cli` / `--headless-email` routing in `wtr/gui/__main__.py`):

- `test_gui_widgets.py` (6): `test_the_gui_entry_point_reaches_the_real_cli`,
  `test_the_entry_point_calls_the_cli_with_an_arity_it_accepts`,
  `test_a_crash_in_the_cli_path_is_logged_instead_of_raising`, `test_systemexit_still_propagates`,
  `test_a_plain_launch_does_not_route_to_the_cli`,
  `test_a_windowed_build_gets_a_stream_before_the_cli_prints`
- `test_cli.py::test_an_unattended_run_passes_no_provider_and_so_fails_loudly`: asserted that the
  weekly `--headless-email` task hands `login()` no code provider; that unattended sign-in path is gone
  (sign-in is the suite's shared session)

Adjusted, reason "WTR scheduler removed (spec §11.3)" (scheduler and email mixed; the email assertions are kept):

- `test_gui_widgets.py::test_the_panel_loads_and_writes_back_the_email_settings`: the two
  `panel.day` / `panel.time` assertions dropped; sender, recipients and write-back kept
- `test_gui_widgets.py::test_editing_the_test_list_does_not_touch_the_weekly_list`: the
  `panel.schedule_recipient_list()` assertion dropped; the `_config["email_schedule_recipients"]`
  assertion is kept (the stored key is untouched)
- `test_gui_widgets.py::test_validate_reports_every_link_in_the_chain`: `len(results) >= 5` dropped
  (the three weekly-task checks went); "all OK" and "checked" kept; input is the test list
- `test_gui_widgets.py::test_validate_catches_something_that_is_not_an_address`: the bad address is
  in the test list instead of the weekly list; assertion unchanged
- `test_gui_widgets.py::test_validate_reports_an_unreachable_outlook`,
  `test_validate_never_sends_anything`: the `runner=` (schtasks) argument removed; assertions unchanged

Retargeted, reason "sign-in via the suite's shared session (spec §11.1)":

- `test_cli.py::_stub_portal`: patches `reporting_suite.auth.hooks.attach_support` instead of
  `wtr.portal.login.login` + `wtr.store.creds.load_password`; `_FakeBrowserCtx` gained a `context` and
  its base is the policy-allowed `https://portal.contoso.example`
- `test_cli.py::test_the_ledger_fetcher_hands_the_portal_a_way_to_ask_for_a_code`,
  `test_the_tickets_fetcher_hands_the_portal_a_way_to_ask_for_a_code`: the assertion could not stay
  as `seen == [provider]`, since the code provider is no longer forwarded (the broker's shared 2FA dialog
  asks); each now asserts the fetcher attached the shared session exactly once for its portal base

Fixture: `tests/apps/wtr/conftest.py::_never_touch_the_real_home` also points `APPDATA` at the temp
directory, because `wtr.store.config.load()` now reads the suite settings file for the portal URL.

## Other layout fixes (not test edits)

- `tests/__init__.py` and `tests/apps/__init__.py` added: without them importlib mode named each test package
  `wtr`/`rmx`, shadowing the real app packages.

### Task 12: Incident Reports tab

Retargeted 1:1, reason "credentials from the suite settings store; KB settings fallback and hardcoded path removed (spec §11.5)":

- `tests/apps/incident/test_creds.py::test_load_credentials_prefers_local_and_reads_keyring`: the username
  comes from the suite store (`support_username`) and the password from the suite's Support-portal vault
  entry (`memory_vault`, `tmp_appdata`), not a local JSON file plus the KB keyring service; same three asserts
- `tests/apps/incident/test_creds.py::test_load_credentials_raises_without_password`: the same, with a suite
  username and no saved password; still expects `RuntimeError`

Retargeted, reason "settings dialog split; credential fields moved to the suite Settings tab (spec §11.1)":

- `test_settings_dialog.py::test_settings_dialog_roundtrip`: drives `SettingsPage`; `vals["username"] == "abc"`
  becomes `"username" not in vals`
- `test_settings_dialog.py::test_password_only_to_keyring_never_config`: there is no password field to type
  into; now asserts the page has no `pw_edit`, the saved config has no password, and nothing is written to
  the keyring
- `test_settings_dialog.py::test_weight_widgets_roundtrip`, `test_weight_info_buttons_and_help`,
  `test_open_last_on_startup_round_trips`, `test_open_last_on_startup_defaults_off_when_absent_from_config`:
  construct `SettingsPage` instead of `SettingsDialog`; assertions unchanged

Retargeted, reason "default output folder under Documents (spec §11.6)":

- `test_appconfig.py::test_defaults_when_missing`: `output_dir == "output"` becomes "ends with
  Contoso Reports/Incident Reports"; an absolute configured value still wins, and a relative one (the old
  `"output"`) falls back to the Documents default with a one-line live-log notice (ruling R19, new tests)

Adjusted, reason "mount_apps also mounts the Incident tab":

- `tests/suite/test_adapter_rmx.py::test_mount_apps_mounts_rmx_before_wtr`,
  `tests/suite/test_adapter_wtr.py::test_mount_apps_mounts_wtr`: also stub `incident.mount`; assertions unchanged

Unchanged: `portal/tradedesk_login.py` and the `live` tests that use it (skipped offline) are kept; the module
is no longer used by the app's run path.

### Task 17: packaging, and the per-app test runner (ruling R7)

Run the whole suite with:

    .venv/Scripts/python scripts/run_tests.py [extra pytest args]

It runs `tests/apps/incident`, `tests/apps/rmx`, `tests/apps/wtr`, `tests/apps/downloader`, `tests/suite`
and `tests/golden` each in its own pytest process, prints one summary line per group and exits non-zero
if any group fails. Separate processes are needed because the incident and wtr conftests force
`QT_QPA_PLATFORM=offscreen` process-wide and the QGuiApplication is a singleton. The rmx run sets
`SUITE_RMX_REAL_PDF=1`, which un-skips `rmx/test_pdf_export.py::TestTheRealFile` (it needs the default
Qt platform for PDF fonts). A plain `pytest tests` still works and skips that one test.

Result at Task 17 (`scripts/run_tests.py`):

- incident: 204 passed, 4 deselected
- rmx: 413 passed, 26 skipped (22 data-dependent originals plus 4 kept Task 1 script skips; see below). `TestTheRealFile` runs here
- wtr: 728 passed, 4 skipped, 2 deselected
- downloader: 296 passed, 1 skipped
- suite: 259 passed (includes `test_bundle_contents.py::test_built_bundle_has_no_project_data`
  against the real `dist/` when it exists)
- golden: 22 passed

Re-enabled (Task 1 skips marked "re-enabled in Task 17"):

- `downloader/test_build_spec.py` (5 tests): retargeted from the old project-root `build.spec` to
  `build/suite.spec`. The spec is exec'd with a fake `Analysis`/`PYZ`/`EXE`/`COLLECT`, `SPECPATH` and
  `SUITE_SPEC_SKIP_COLLECT=True` (skips the slow `collect_all` scan). `bundles_the_assets_folder_and_sets_the_icon`
  now asserts `suite.ico`, `version_info.txt`, `console=False`, `upx=False` and the four app asset folders;
  `resolves_browser_datas_with_correct_directory_names` also asserts the suite data entries. New:
  `test_the_spec_filters_unused_qt_modules_but_keeps_the_ones_used`.
- `downloader/test_run_summary.py` (module): imports `tests.apps.downloader.test_worker` instead of `tests.test_worker`.
- `incident/test_icon.py::test_icon_generated_and_valid`: the generator `_make_incident_icon.py` stayed in
  the original project, so it now validates the committed `apps/incident_scraper/assets/incident_icon.ico`
  (the file the suite bundles) without regenerating it.
- `rmx/test_pdf_export.py::TestTheRealFile::test_it_writes_a_letter_landscape_pdf_with_every_name`:
  `skipif(SUITE_RMX_REAL_PDF != "1")`; runs in the per-app rmx run of `scripts/run_tests.py`.
- `wtr/test_core_purity.py` (2 tests): `CORE` is `apps/wtr/core`.
- `wtr/test_model.py::test_the_version_is_read_from_one_place`: reads `apps/wtr/gui/...`.
- `wtr/test_pdf_writer.py` (2 tests): the subprocess puts `apps/` on `sys.path`.
- `wtr/test_gui_widgets.py::test_a_code_travels_from_the_box_through_the_worker_into_the_portal`:
  imports `tests.apps.wtr.test_portal_login`.

Kept skipped, with reason (each needs a developer script that stayed in its original project and is not
part of the suite; porting those scripts is out of scope):

- `downloader/test_branding.py::test_the_icon_generator_colours_track_the_palette`: needs
  `scripts/make_downloader_icon.py`. The committed icon is still checked by
  `test_the_icon_carries_every_size_windows_asks_for`.
- `rmx/test_control_lookup.py`, `rmx/test_session_survival.py`, `rmx/test_preflight.py::TestTheRealPortalCode::test_the_update_script_asks_for_nothing_that_is_missing`:
  need rmx `scripts/update_report.py`.
- `rmx/test_export_checks.py`: needs rmx `scripts/verify_pushed_report.py`.
- `wtr/test_audit_roster.py`, `wtr/test_backfill_holidays.py`, `wtr/test_fetch_departments.py`,
  `wtr/test_replay_harness.py`: need the matching wtr `scripts/*.py`.

The other rmx skips (`test_ledger.py`, `test_portal_parity.py`, `test_source_matching.py`) are the original
project's own data-dependent skips: they need real portal exports under `Raw Data/`, which is never copied
into the suite (PII).

New tests in Task 17: `tests/suite/test_theme.py::test_qss_urls_are_quoted_for_an_install_path_with_spaces_and_parens`
(ruling R14) and `tests/suite/test_frozen_paths.py` (bundled Chromium path, frozen asset lookups).
