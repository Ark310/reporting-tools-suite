# Settings sync inventory (round 2, task 3)

What each app lets a user change, where it is kept, which widget edits it, and how
the suite's Settings tab shows it. The app tab and the Settings tab show two
instances of the same widget, bound to one shared `AppSettingsModel`
(`reporting_suite/settings/app_models.py`). The model re-reads the file just before
every write and merges in only the keys the saving view owns. File formats,
locations, keys, defaults and ranges are unchanged.

## Incident Reports

- **File:** `~/.contoso/incident_settings.json`, through `incident_scraper.appconfig.load/save`.
- **Widget:** `incident_scraper.gui.settings_dialog.SettingsPage`, shown as the tab's "Weights & settings" sub-tab.
- **Fields:**
  - output folder (`output_dir`)
  - workers (`workers`, 1 to 10)
  - pseudonymize (`pseudonymize`)
  - open last report on startup (`open_last_on_startup`)
  - effort weights (`effort_weights.quality`, `.volume` and `.recurrence`, 0 to 1)
  - sentiment weights (`sentiment_weights.description`, `.initial_review`, `.resolution` and `.comments`, 0 to 1)
  - fault reason weights (`reason_weights`)
- **Not edited:** `portal_url`, `username` and `window_geometry` are never edited by the page. The model write keeps them as they are on disk.
- **When it saves:** on the Save button, in either view.

## Weekly Time Ledger

- **File:** `~/.contoso/wtr_settings.json`, through `wtr.store.config.load/save`.
- **Rules widget:** `wtr.gui.rules_panel.RulesPanel`, on the tab's "Rules" page.
  - **Fields:** `regular_days_baseline` (0.01 to 7), `standard_hours` (0.5 to 24), `half_day_weight` (0 to 1) and `red_threshold` (0 to 24).
  - **How it works in the app:** the rules live in the window's `AppState`. They are written to the file by "Save roster & selection", and again on close when the roster has unsaved changes.
  - **In Settings:** the same `RulesPanel` class, bound to the same `AppState`, so an edit in either view shows in the other at once. The Settings view also has a "Save rules" button. It writes, through the model, the same five keys `AppState.save` writes: the four tunables plus `holiday_locations`, which is passed through unchanged. After a rule edit in either view, the Settings view shows "Unsaved — press Save rules".
- **Email widget:** `wtr.gui.email_panel.EmailPanel`, on the tab's "Email" page.
  - **Fields:** `email_sender`, `email_subject` and `email_recipients` (the test recipients).
  - **When it saves:** on every edit, as before.
  - **In Settings:** the same `EmailPanel` class. Its "Send a test email now" button is hidden there, because a test send needs a report from the tab.
- **Not edited anywhere:** `holiday_locations`, `output_root`, `headless`, `username` and the scheduler's `email_schedule_*` keys. They stay in the file untouched. The scheduler stays removed.

## Report Downloader

- **File:** `%LOCALAPPDATA%/ReportDownloader/config.json`, through `report_downloader.config.load/save`.
- **Widget:** the "Save folders" page, now the `report_downloader.qt.panel.FoldersPage` class, which `DownloaderPanel` builds.
- **Fields:**
  - `output_folder_effort_pdf`
  - `output_folder_effort_excel`
  - `output_folder_momentum`
  - `output_folder_billing`
  - "Create folders in:" is a helper that fills those four fields. It is not stored.
- **Not edited:** `url`, `username`, `password_encrypted` and `remember` are re-read and written back unchanged.
- **When it saves:**
  - In the app tab, when Start is pressed, as before. If the file could not be read, the tab now says "Not saved" instead of skipping the write silently.
  - In the Settings view, with a Save button.
  - While the fields differ from the file, the Settings copy shows "Unsaved changes — press Save" and the tab copy shows "Saved when a run starts".
  - When `Config.read_failed` is true, the file is never written: a locked file must not be blanked.

## Resource Matrix

- **File:** `%APPDATA%/ContosoResourceMatrix/settings.json`, through `rmx.store.settings.load/save`.
- **Persisted fields:** `data_folder`, `attribution`, `basis`, `hours_per_day`, `auto_refresh`, `last_start`, `last_end` and `last_basis`.
- **Stored but never read:** rmx never reads `basis` or `hours_per_day`. Capacity uses the constant `rmx.core.capacity.HOURS_PER_DAY` (7.0), and the basis comes from the Full-month toggle.
- **No settings form:** rmx's GUI has no settings form or dialog, and none of these values can be changed from the app as settings. `last_*` is the period last viewed, which rmx stores on its own when the period changes.
- **In Settings:** a read-only form, `reporting_suite/adapters/rmx_settings.py`, with the note "Resource Matrix has no editable settings. These are the values saved on this PC." It shows only values rmx actually reads: the data folder (resolved), attribution, "Refresh when the tab opens" and "Last period viewed (stored)". It re-reads them when shown and whenever rmx stores a new period. No new settings were added.
