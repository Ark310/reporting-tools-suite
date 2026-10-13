# Report Downloader port inventory (Tk `gui.py` to Qt `qt/panel.py`)

Acceptance checklist for Task 13. Every widget, default, validator call, message
text and handler in `apps/report_downloader/gui.py` (plus `client_list.py` and
`roster_dialog.py`) is listed with its Qt equivalent. `[x]` = checked against the
running panel (Step 6); the "Checked by" column names the test or the screenshot.

Sub-tab key: **Run**, **Clients**, **Save folders** (`panel.run_page`,
`panel.clients_page`, `panel.folders_page`).

## Window chrome (gui.py:28-182, 571-596)

| # | Tk item | Qt equivalent | Status | Checked by |
|---|---|---|---|---|
| 1 | `root.title("Report Downloader v{__version__}")` | Suite window title; tab text "Report Downloader". `__version__` stays in `report_downloader/__init__.py` | [x] | test_qt_panel::test_version_unchanged |
| 2 | `fit_to_screen`, `SCREEN_CHROME_PX`, `MIN_WINDOW_*`, `DEFAULT_WINDOW_*` | Retired: the suite window owns sizing. Each sub-tab is a `QScrollArea` so a short screen still reaches Start (the reason `fit_to_screen` existed) | [x] | test_qt_panel::test_each_page_scrolls |
| 3 | `_build_scroll_region` canvas + `_on_mousewheel` | `QScrollArea` per sub-tab; Qt routes the wheel to the widget under the pointer (log, checklist) natively | [x] | test_qt_panel::test_each_page_scrolls |
| 4 | `_build_masthead` (logo, "Report Downloader", "Version x") | Retired: suite header + tab label carry the branding | [x] | screenshot |
| 5 | `launch_gui` splash (`splash.py`) | Retired: suite splash (`reporting_suite/shell/splash.py`) | [x] | docs/test-baseline.md "Adjusted tests" |
| 6 | `palette.apply_theme` (ttk clam) | Global suite QSS (`reporting_suite/shell/theme.py`); `apply_theme` removed from `branding/palette.py` | [x] | git grep tkinter = empty |

## Sign-in fields (gui.py:192-213, moved to Settings)

| # | Tk item | Qt equivalent | Status | Checked by |
|---|---|---|---|---|
| 7 | Label "Site URL" + entry, default `cfg.url or "http://reports.contoso.example/"` | Read-only `url_display` labelled "Site URL", value `store.load()["reports_url"]` (default `http://reports.contoso.example`). `url_policy.check("reports", url)` at Start | [x] | test_qt_panel::test_start_builds_same_jobspec, test_url_rejected_by_policy |
| 8 | Label "Username" + entry | Read-only `username_display` labelled "Username", value `reports_username`, or "Not set" | [x] | test_qt_panel::test_signin_fields_are_read_only |
| 9 | Label "Password" + entry `show="•"` | Read-only `password_display` labelled "Password": "From Settings" / "Not set" (never the password) | [x] | test_qt_panel::test_signin_fields_are_read_only |
| 10 | Checkbutton "Remember credentials" | Moved to Settings (the Reports portal section always keeps the password in Credential Manager) | [x] | test_qt_panel::test_signin_fields_are_read_only |
| 11 | (new) | Link button "Change in Settings" calls `on_open_settings` (adapter: `window.show_settings()`) | [x] | test_downloader_adapter::test_missing_credentials_routes_to_settings |

## Clients (gui.py:215-217, client_list.py)

| # | Tk item | Qt equivalent | Status | Checked by |
|---|---|---|---|---|
| 12 | `ClientChecklist` LabelFrame "Clients" | `qt.client_list.ClientList` QGroupBox "Clients" on **Clients** | [x] | test_qt_client_list (all) |
| 13 | one checkbox per roster entry, ticked = `included` | `QCheckBox` per entry in a scroll area | [x] | test_the_checklist_lists_every_roster_client |
| 14 | `selected_names()`, `entries`, `reload()`, `set_all()` | same names (`checked()` alias for `selected_names()`) | [x] | test_qt_client_list |
| 15 | toggle saves immediately, once | `toggled` -> `_on_var_written` -> `_sync_and_save` | [x] | test_a_single_checkbox_toggle_saves_immediately_and_only_once |
| 16 | `set_all` saves exactly once (`_suspend_save`) | same | [x] | test_set_all_writes_the_roster_exactly_once |
| 17 | Button "Select all" / "Select none" | same text, secondary buttons | [x] | test_select_all_ticks_every_client |
| 18 | Button "Manage clients…" -> `on_manage` | same text; `on_manage` -> `RosterDialog.exec()` then `reload()` | [x] | test_manage_button_invokes_the_callback |
| 19 | count "N of M selected" (muted) | `count_label`, same text | [x] | test_the_count_reports_selected_out_of_total |
| 20 | corrupt roster: empty list + error banner, bulk buttons disabled, no save | same (`_load_error`, `error_label` shown/hidden, buttons disabled) | [x] | test_a_corrupt_roster_*, test_set_all_does_not_touch_*, test_bulk_buttons_* |
| 21 | save failure: "Could not save — your change was not written: {exc}" | same text in banner | [x] | test_a_save_failure_is_reported_in_the_error_banner |

## Manage clients dialog (roster_dialog.py)

| # | Tk item | Qt equivalent | Status | Checked by |
|---|---|---|---|---|
| 22 | Toplevel "Manage clients", transient, modal (`grab_set`) | `QDialog` "Manage clients", modal `exec()` | [x] | test_qt_roster_dialog |
| 23 | Listbox of names | `QListWidget` | [x] | test_qt_roster_dialog |
| 24 | Buttons "Add…", "Rename…", "Remove", "Save", "Close" | same texts | [x] | test_qt_roster_dialog::test_buttons_keep_their_labels |
| 25 | Add prompt ("Add client", "Client name:") -> `✓ Added "X"` | `QInputDialog.getText` same title/label; same status | [x] | test_add_appends_the_client_and_confirms |
| 26 | Rename prompt ("Rename client", "New name:", initial = current) -> `✓ Renamed "A" → "B"` | same | [x] | test_rename_reports_both_names |
| 27 | Remove confirm ("Remove client", `Remove "X" from the roster?`) -> `✓ Removed "X"` | `QMessageBox.question` same texts | [x] | test_remove_* |
| 28 | "Select a client to rename." / "Select a client to remove." | same | [x] | test_an_action_with_nothing_selected_says_so |
| 29 | Save -> `✓ Saved — N clients`; OSError -> "Could not save — your changes were not written: {exc}" | same | [x] | test_save_* |
| 30 | Corrupt roster: opens empty, reason shown, Save -> "Save refused — {reason}" | same | [x] | test_a_corrupt_roster_opens_*, test_save_refuses_* |
| 31 | Close with unsaved edits asks "Discard changes" / "You have unsaved changes. Discard them?" | same; window close (X) routes through `do_close` | [x] | test_closing_* |
| 32 | `_clear_status` restores the load error | same | [x] | test_cancelling_an_edit_does_not_wipe_the_load_error_banner |
| 33 | status label wraps to its width | `setWordWrap(True)` | [x] | test_qt_roster_dialog::test_the_status_label_wraps |
| 34 | Ok / Error label styles | `status_kind` = "ok"/"error"; semantic colour from `branding.palette` | [x] | test_qt_roster_dialog |

## Reports, dates, options (gui.py:219-237, 287-291)

| # | Tk item | Qt equivalent | Status | Checked by |
|---|---|---|---|---|
| 35 | Label "Reports"; Checkbutton "Total Effort  (Client Time Dashboard V5)", default on | `total_effort_check`, same text, default checked | [x] | test_labels_are_verbatim, test_defaults |
| 36 | Checkbutton "Momentum  (Client Momentum Dashboard V4)", default on | `momentum_check`, same | [x] | test_labels_are_verbatim, test_defaults |
| 37 | Label "Start date", `DateEntry` yyyy-mm-dd, default first of previous month | `start_picker` `QDateEdit` calendar popup, `yyyy-MM-dd`, default from `_previous_month_range(date.today())` | [x] | test_defaults |
| 38 | Label "End date", default last of previous month | `end_picker` same | [x] | test_defaults |
| 39 | `_previous_month_range(today)` | moved verbatim to `qt/panel.py` | [x] | test_previous_month_range_unchanged |
| 40 | Checkbutton "Show browser window", default on; `headless = not show` | `show_browser_check` same text/default/semantics | [x] | test_start_builds_same_jobspec |

## Save locations (gui.py:239-285, 362-404)

| # | Tk item | Qt equivalent | Status | Checked by |
|---|---|---|---|---|
| 41 | LabelFrame "Save locations" | QGroupBox "Save locations" on **Save folders** | [x] | screenshot |
| 42 | "Create folders in:" entry + "Choose folder…" | `output_parent_edit` + `choose_parent_button` same texts | [x] | test_labels_are_verbatim |
| 43 | `_on_choose_output_parent`: askdirectory(initialdir parent or home); cancel = no change; `folders.create_output_folders`; overwrite 4 fields; status "✓ Ready — N folders created or reused in {chosen}" (Ok) | same; `QFileDialog.getExistingDirectory` via `_ask_directory` seam | [x] | test_choosing_a_parent_* , test_cancelling_*, test_a_successful_creation_* |
| 44 | `FolderCreationFailed` -> message in status (Error), fields untouched | same | [x] | test_a_creation_failure_is_reported_* |
| 45 | Rows "Total Effort PDF:", "Total Effort Excel:", "Momentum:", "Billing output:" + "Browse…" each | same labels; `output_effort_pdf_edit`, `output_effort_excel_edit`, `output_momentum_edit`, `output_billing_edit` | [x] | test_labels_are_verbatim |
| 46 | `_browse_for(var)`: askdirectory(initialdir field or home); set if chosen | same | [x] | test_browse_fills_the_field |

## Config (gui.py:334-360, config.py)

| # | Tk item | Qt equivalent | Status | Checked by |
|---|---|---|---|---|
| 47 | `_load_config`: `cfg_mod.load()`, any exception -> defaults; fill url/user/pass/remember + 4 folders | fills the 4 folders only (sign-in comes from Settings). `cfg.load_error` shown in the panel banner | [x] | test_folders_load_from_config, test_config_error_shows_in_banner |
| 48 | `_save_config` on Start: url, username, password, remember, 4 folders | On Start: re-reads `config.json` and replaces only the 4 folders, so url/username/encrypted password/remember stay exactly as the old app left them (the legacy import still finds them). Still `%LOCALAPPDATA%\ReportDownloader\config.json` | [x] | test_start_saves_folders_and_keeps_legacy_fields |
| 49 | config.py:68-72 corrupt JSON -> silent defaults | `load_error` set, file moved to `config.json.corrupt`; decrypt failure -> `load_error`, folders kept | [x] | test_qt_panel::test_config_corrupt_is_reported, test_config_undecryptable_password_*, test_config.py |

## Start / Stop / worker (gui.py:414-520)

| # | Tk item | Qt equivalent | Status | Checked by |
|---|---|---|---|---|
| 50 | Button "Start" -> `_on_start` | `start_button` "Start" | [x] | test_start_builds_same_jobspec |
| 51 | clears `error_label` | same (`last_error` mirrors it) | [x] | test_qt_panel::test_invalid_form_returns_before_deferred_imports |
| 52 | roster `_load_error` -> show it, return | same | [x] | test_start_reports_the_roster_load_error_* |
| 53 | `validate_inputs(...)` then `parse_reports(...)`, `ValidationError.message` -> error label | same calls, same messages. Tab-local fields are checked first (same function, same order); then the URL policy and the Settings sign-in | [x] | test_validation_blocks_empty_clients, test_invalid_form_returns_before_deferred_imports |
| 54 | (new) no Reports sign-in in Settings | friendly message "Set up your Reports portal sign-in in Settings first." + `window.show_settings()` | [x] | test_qt_panel::test_missing_credentials_asks_for_settings, test_downloader_adapter::test_missing_credentials_routes_to_settings |
| 55 | status "Starting browser engine…" + `update_idletasks()` before deferred imports | same text + `repaint()` | [x] | test_start_builds_same_jobspec |
| 56 | deferred `PlaywrightAutomation`, `JobSpec`, `run_job` imports after validation | deferred `SuiteAutomation` (subclass), `JobSpec`, `run_job` | [x] | test_lazy_imports (retargeted, 6 tests run) |
| 57 | `_save_config()`, `stop_flag.clear()`, `_clear_log()`, progress max = max(len(clients),1), value 0 | same | [x] | test_start_builds_same_jobspec |
| 58 | `JobSpec(...)` fields; password from the form | same fields; password from `secrets.load_password("reports", username)` at Start, only into `JobSpec` | [x] | test_start_builds_same_jobspec |
| 59 | Start disabled, Stop enabled | same | [x] | test_start_builds_same_jobspec |
| 60 | `threading.Thread(target=run_job(spec, auto, events, stop_flag), daemon=True)` | `start_worker(spec, auto, events, stop_flag)` -> same daemon thread | [x] | test_worker_thread_runs_run_job |
| 61 | Button "Stop" (initially disabled) -> `stop_flag.set()`, Stop disabled | same | [x] | test_stop_sets_the_flag |
| 62 | `_poll_events` every 100 ms: LogEvent -> log; ProgressEvent -> bar max/value, report label ("Report i of n — label" if n>1 else label), client label "Org i of n — label"; SummaryEvent -> `_on_done` | `QTimer` 100 ms, identical text | [x] | test_poll_applies_events |
| 63 | `_on_done`: Start on, Stop off, report label "", client label "Idle" | same | [x] | test_poll_applies_events |
| 64 | Progress bar (determinate, max 1), report label "", client label "Idle" | `progress_bar`, `progress_report_label`, `progress_client_label` | [x] | test_defaults |
| 65 | Error label (red) | `error_label` (semantic red) | [x] | test_validation_blocks_empty_clients |

## Log pane (gui.py:306-317, 522-568)

| # | Tk item | Qt equivalent | Status | Checked by |
|---|---|---|---|---|
| 66 | LabelFrame "Progress log", Text height 12, word wrap, scrollbar | QGroupBox "Progress log", `QPlainTextEdit` word wrap | [x] | screenshot |
| 67 | `_make_log_readonly` (copy/select/navigate only) | `setReadOnly(True)` (Qt keeps select/copy/navigate) | [x] | test_log_is_read_only |
| 68 | `_append_log`: `[HH:MM:SS] msg`, error tag `#a00`, warning tag `#b07000`, scroll to end | same line format, same colours (`palette.LOG_ERROR`, `palette.LOG_WARNING`), scroll to end | [x] | test_poll_applies_events, test_log_colours_errors_and_warnings |
| 69 | `_clear_log` | same (on Start, and the new "Clear log" button) | [x] | test_clear_log |
| 70 | Button "Copy log" -> clipboard = whole log | same text, `QApplication.clipboard()` | [x] | test_copy_log |
| 71 | Button "Save log…": default `report_downloader_YYYYmmdd_HHMMSS.log`, filters Log/Text/All, utf-8 write | same name/filters, `QFileDialog.getSaveFileName` via `_ask_save_path` seam | [x] | test_save_log |
| 72 | (new, per brief) | Button "Clear log" | [x] | test_clear_log |

## Suite integration (new)

| # | Item | Status | Checked by |
|---|---|---|---|
| 73 | `qt.suite_automation.SuiteAutomation`: `launch` applies `hooks.state_for("reports")` via `state.apply_sync` | [x] | test_suite_automation::test_launch_applies_the_stored_reports_state |
| 74 | `login` calls the parent then `hooks.capture("reports", page.context)` | [x] | test_suite_automation_reuses_and_captures |
| 75 | `disconnect` returns True without clicking; worker log line "Session kept for this launch; it disconnects when the suite closes." | [x] | test_suite_automation::test_disconnect_never_clicks, test_the_worker_logs_the_kept_session |
| 76 | Adapter registers `hooks.on_shutdown(_disconnect_reports)` | [x] | test_downloader_adapter::test_mount_registers_the_shutdown_disconnect, test_shutdown_* |
| 77 | Adapter: QTabWidget with "Run", "Clients", "Save folders" | [x] | test_downloader_adapter::test_mount_places_three_sub_tabs, screenshots |
| 78 | Settings app section "Report Downloader" | [x] | test_downloader_adapter::test_mount_adds_a_settings_section, screenshot rd-settings.png |
