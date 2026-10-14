# Security Report: Contoso Reporting Tools Suite v2.0.0

Date: 2026-10-13. Branch: `feat/suite-v2`.

Scope: the four original apps (Incident Report Scraper, Resource Matrix (rmx),
Weekly Time Reports (WTR), Report Downloader (RD)) as found under
`Projects to Compile/`, and the suite that combines them (`reporting_suite/` and `apps/`).

This report contains no passwords, secrets or customer data. Where a finding is
about personal or customer data, it describes the kind of data, never the data itself.

---

## 1. Summary

The suite is safer than the four separate apps it replaces. Passwords are kept
only in Windows Credential Manager and never in a file. Sign-in sessions are held
in memory and are never written to disk. Portal addresses are checked before any
password is sent. The Incident app now checks the portal's security certificate.
The suite's own log file masks passwords, including encoded forms. These changes
did not alter what any app does or produces.

Four things still need a decision or an action outside the code:

1. **The Reports portal is still reached over plain HTTP.** A password typed for it,
   and the reports it returns, cross the network unencrypted. The portal answers on
   HTTPS, but its certificate did not validate in our test (see section 4). Someone
   should confirm that certificate before the suite is switched to HTTPS.
2. **Customer and staff data from development sits in the original project folders,
   and OneDrive syncs those folders.** None of it ships in the suite. A test now
   fails the build if any of it would. The folders themselves should be moved out
   of OneDrive or cleaned up.
3. **Incident reports are stored unencrypted.** They are saved under the user's
   Documents folder, together with the key that reverses the pseudonymised
   (anonymised) report. If Documents is synced to OneDrive, all of this goes
   to the cloud.
4. **The exe is not code-signed.** Windows SmartScreen will warn users, and no one
   can confirm that a copy they receive is the original. A code-signing
   certificate is recommended.

The finding table rates each issue High, Medium, Low or Info. Only one High
issue remains open: plain-HTTP access to the Reports portal (S-01).

---

## 2. Findings

Evidence paths are relative to `Projects to Compile/<project>/`, giving the file and
line in the ORIGINAL project. Suite paths are marked "suite:".

| ID | App | Severity | Finding | Evidence (original) | Action in the suite | Residual risk |
|----|-----|----------|---------|---------------------|---------------------|---------------|
| S-01 | RD (and Settings) | **High** | The Reports portal is reached over plain HTTP. The username, password, session cookie and downloaded customer reports all cross the network in cleartext. Anyone on the same network path can read them. | Report Downloader `report_downloader/gui.py:339` (default `http://reports.contoso.example/`) | **Open.** The default is unchanged (suite: `reporting_suite/settings/store.py:7`). The URL policy accepts `http` and `https` for this host only. The HTTPS probe failed certificate validation (section 4). | High until HTTPS is used. The portal owner must confirm the certificate chain. After that, switching the default is a one-line change. |
| S-02 | Incident | **High** | The browser context ignored TLS certificate errors (`ignore_https_errors=True`). A man-in-the-middle could have captured the support-portal password and session. | Incident Report Scraper `incident_scraper/portal/async_browser.py:21` | **Fixed.** TLS is verified, and a test asserts the flag is absent (eb86214). | None known. |
| S-03 | RD | **Medium** | Password redaction replaced only the raw string. URL-encoded, form-encoded, HTML-escaped or JSON-escaped copies of the password in an error message passed through. | Report Downloader `report_downloader/worker.py:63-66`, `report_downloader/automation/browser.py:146` | **Fixed (this task).** Both now call `reporting_suite.security.redact.redact`, which masks the raw form plus every encoded form: URL encoding with either hex case (`%2F` and `%2f`), form encoding, HTML escaping (including the `&#x27;`, `&#39;` and `&apos;` apostrophe spellings) and JSON escaping. The original raw replace still runs afterwards, so the result masks strictly more than before. | Low. A password transformed in some other way (for example, split across lines) would not be recognised. |
| S-04 | All | Medium | Credentials were stored differently in each app. RD stored a DPAPI-encrypted password in its own JSON file. The others used the keyring under different service names. | Report Downloader `report_downloader/config.py:30-34, 51-54` | **Fixed.** Passwords are stored in Windows Credential Manager only, under one entry per portal, and never in a file or a log (f0b5f70, ee7e1fc, 0c43049, 36373e6, 6b79d88, eb86214). | Low. The suite rewrites RD's legacy `config.json` exactly as it found it. If the old app had "remember" ticked, that file still holds a DPAPI-encrypted copy of the old password, which only this Windows user can decrypt (see S-21). |
| S-05 | Settings | Medium | URL policy weaknesses: a backslash could send credentials to another host, and error text echoed the rejected URL. | (new suite code) | **Fixed** (77f075c). Each portal is restricted to its own domain. Backslashes, control characters, userinfo and malformed hosts are rejected. The error message is generic. | Low. |
| S-06 | Auth | Medium | Repeated sign-in attempts with a wrong password could lock the account. Sign-in on the caller's thread could also clash with a running Playwright. | (new suite code) | **Fixed.** Sign-in runs on a dedicated thread. A failed attempt is shared with every waiter, so one wrong password causes one attempt, not one per app (31cf5f0, 2a0e724). | Low. |
| S-07 | Auth | Medium | Persisting browser sessions to disk would let anyone who can read the file reuse the session. | (design) | **Fixed.** Sessions are held only in memory by the session broker and dropped on exit (2a0e724, 8e6e73e). | None known. |
| S-08 | Settings | Low | A redirect during the Reports test sign-in could carry the password to another host. | (new suite code) | **Fixed.** The page URL is re-checked against the policy before the password is typed (056305d). | Low. The Report Downloader run path itself does not repeat this check after navigating (see S-20). |
| S-09 | Incident | Low | A hard-coded developer path (containing a Windows username) was used for credentials. It disclosed the account name and broke on any other PC. | Incident Report Scraper `incident_scraper/creds.py:16` | **Fixed.** Removed. Credentials come from suite Settings (eb86214). | None. |
| S-10 | All | Low | Corrupt config files were silently reset to defaults. The next save then overwrote the user's settings without warning. | Report Downloader `report_downloader/config.py:67-68`, WTR `wtr/store/config.py:56-57`, rmx `rmx/store/settings.py:94-95`, Incident `incident_scraper/appconfig.py:33-34` | **Fixed for suite Settings and RD.** A corrupt file is moved aside as `*.corrupt` and the user is told (f0b5f70, 77f075c, 0c43049). | Low. The WTR, rmx and Incident per-app option files still fall back to defaults silently, as in the originals. They hold no secrets. This was not changed, to keep their behaviour identical. |
| S-11 | Shell | Low | A failed credit integrity check must stop the app rather than only warn. | (new suite code) | **Fixed.** A tamper notice exits the app with code 3 (9658b1d, 056305d). | See S-17. |
| S-12 | Shell | Low | Theme glyphs were written to a temp folder at runtime. Another local process could replace files written there. | (new suite code) | **Fixed.** The glyphs ship as package assets, and nothing is written to temp at runtime (f4e4c2e). | None. |
| S-13 | Shell | Low | The Home "open output" action could hand any path to the shell. Its refresh ran on the GUI thread through loaders with side effects (a corrupt config could be set aside just by viewing Home). | (new suite code) | **Fixed.** Refresh is read-only and runs off the GUI thread. `open_output` opens only an existing folder or an `.xlsx`/`.html`/`.pdf`/`.csv` file (58ab68a). | Low. |
| S-14 | Incident | Low | Closing the suite during a scrape could leave a half-written store. | (new suite code) | **Fixed.** The suite vetoes close during an Incident scrape (a3e09f4). | None. |
| S-15 | All (dev) | **Medium** | The original project folders hold real customer and staff data from development: a portal user list, a staff user list, holiday exports, raw ledger data, recon output, sample outputs, error dumps and the Incident `output/` store. These folders are under OneDrive and sync to the cloud. | rmx `portal_users.json`, `Raw Data/`, `recon/`, `live/`, `sql/`; WTR `contoso_users.json`, `holidays_all.json`, `user_holidays_all*.json`, `Sample Output/`, `Errors/`; Incident `output/` | **Not shipped.** None of these files are in the suite repo. `tests/suite/test_bundle_contents.py` fails the build if any of these name patterns appears under `dist/` (it skips until `dist/` exists). The patterns are the files above plus `*.csv`, `*.sql`, `.env*` and `cmd.json`, matched at any depth. The `live` and `recon` folders are matched only directly under the bundle root, the app folder or `_internal`, so a third-party package's own nested folder with that name is not flagged. `.gitignore` excludes `output/`, `state/`, `*.log` and `client_key.json`. | Medium until the originals are moved out of OneDrive or deleted. **Recommendation:** move the original project folders to a non-synced local path, or purge the data files from them. |
| S-16 | Incident | **Medium** | The Incident output store (raw incident records, `incidents.xlsx`, `report.html` and the run logs) holds customer data in plaintext. The run lines (incident numbers and titles) are also copied into the suite log, `%LOCALAPPDATA%\Contoso Reporting Suite\logs\suite.log`, which makes it a second per-user plaintext location. That folder is not synced by OneDrive. | Incident `incident_scraper/appconfig.py:9` (relative `output`), `incident_scraper/runlog.py` (log beside the store) | **Flagged.** The store now defaults to `Documents/Contoso Reports/Incident Reports` rather than a folder beside the exe (eb86214, a3e09f4). Behaviour is otherwise unchanged. | Medium. If Documents is redirected to OneDrive, this data syncs too. **Recommendation:** point the output at a non-synced folder, or accept the risk under the OneDrive tenant's data policy. |
| S-17 | Incident | **Medium** | `client_key.json` maps pseudonyms back to real client names. Anyone who holds it together with a "pseudonymised" report can reverse the pseudonymisation. | Incident `incident_scraper/report/pseudonymize.py:72-77` (written to `<output>/state/client_key.json`) | **Flagged, kept** (functional). The file is git-ignored and covered by the bundle guard. | Medium. It sits beside the output that is shared. **Recommendation:** never send the `state/` folder with a report, and keep it out of synced or shared folders. |
| S-18 | RD, WTR | Low | Seed rosters are hard-coded in the code: an RD client-name list and a WTR staff-to-department list. Anyone who decompiles the exe can read them. | Report Downloader `report_downloader/roster.py:43`; WTR `wtr/store/roster.py:24, 66` | **Kept** (functional: they seed a first-run roster). | Low. The data is internal names only, no credentials, but it ships inside the exe. Load it from a user file instead if this matters. |
| S-19 | WTR (tests) | Info | A WTR test and a fixture CSV contain real staff usernames. | WTR `tests/test_store_roster.py:13-23`, `tests/fixtures/portal/ledger_export.csv` | **Kept** (internal test data). Tests are not bundled, and `*.csv` is covered by the bundle guard. | Info. |
| S-20 | RD | Low | The Report Downloader run navigates to the configured URL and types the password without re-checking where the page ended up. The Settings test sign-in does check (S-08). | Report Downloader `report_downloader/worker.py` (navigate then `login`); suite: `apps/report_downloader/worker.py:100-106` | **Not changed** (adding the check could abort a run, which counts as a behaviour change). The URL itself is policy-checked before the run starts (suite: `apps/report_downloader/qt/panel.py:476`). | Low. The risk only applies if the portal or an attacker on the plain-HTTP path redirects off-domain. S-01 is the larger issue. **Recommendation:** add `check("reports", page.url)` before `login` when HTTPS is adopted. |
| S-21 | RD | Low | The legacy RD `config.json` may still hold a DPAPI-encrypted password from the old app. The suite never reads that password for sign-in, but rewrites the file as it was. | Report Downloader `report_downloader/config.py:51-54` | **Kept**, so the old app still works side by side. | Low. DPAPI binds the password to this Windows user. **Recommendation:** after users have imported their sign-in into Settings, clear `password_encrypted` in a later release. |
| S-22 | rmx (dev) | Medium (dev) | A development live-session script runs arbitrary JavaScript from `live/cmd.json` inside an authenticated portal page. Anyone able to write that file (including through OneDrive sync) could act as the signed-in user. | rmx `scripts/live_session.py:89-90`, `scripts/live.py:29`, `live/cmd.json` | **Not shipped.** `scripts/` and `live/` are not in the suite, and the bundle guard rejects `live` and `cmd.json`. | Medium on the developer PC while the script exists. **Recommendation:** delete it or keep it out of synced folders. |
| S-23 | All (dev) | Low | Claude Code local settings allow broad `python -c` commands without a prompt. | rmx `.claude/settings.local.json:5-6`; Incident `.claude/settings.local.json:32` | **Dev only.** These settings are not in the suite and not shipped. | Low. **Recommendation:** narrow or remove these allow rules. |
| S-24 | rmx (portal SQL) | Info | Portal-side report SQL hard-codes `@UserId = 76`. The report runs as one fixed user, whatever the caller. | rmx `sql/original.sql:23` (also `sql/corrected*.sql`, `live/saved_from_portal.sql:23`, `Resource Matrix monthly v2 (fast).txt:30`) | **Flagged.** This is portal-side, not suite code. The `.sql` files are not shipped (bundle guard: `*.sql`). | Info. The portal owners should confirm this is intended. |
| S-25 | RD | Info | Chromium is launched with `--disable-blink-features=AutomationControlled`, which hides the automation flag from the portal. | Report Downloader `report_downloader/automation/browser.py:61` | **Kept** (functional: the portal behaves differently for detected automation). | Info. It does not weaken browser security. |
| S-26 | Suite | **Medium** | The exe is not code-signed. Windows SmartScreen warns, and recipients cannot verify the publisher or detect a modified copy. | (build) | **Open. Recommendation:** buy an organisation code-signing certificate and sign the exe and installer in Task 17's build. | Medium. |
| S-27 | Suite | Info | The credit-line integrity check (SHA-256 over parts kept in separate modules) runs inside a PyInstaller bundle. The bundle's bytecode can be extracted and decompiled, and the check can be patched out. | suite: `reporting_suite/credit.py`, `reporting_suite/_sig.py`, `reporting_suite/shell/_sig2.py` | **Accepted.** It deters casual edits but is not tamper-proof. | Info. Code signing (S-26) is the real integrity control. |
| S-28 | Suite | Info | Logging. The originals had no common log, and nothing stopped a password from reaching a log. | (new) | **Added (this task).** `reporting_suite/security/logs.py` writes `%LOCALAPPDATA%\Contoso Reporting Suite\logs\suite.log` (rotating, 5 x 2 MB, never synced). A filter masks the saved Support and Reports passwords in every record, including arguments and tracebacks. It loads the passwords once, caches them, and Settings invalidates the cache on save or forget. The filter never logs a password. The root logger level is unchanged; only the suite's own logger is opened to INFO. | Low. Known limits: (a) `suite.log` is plaintext and also holds the Incident run lines (incident numbers and titles, which are customer data; see S-16), so it is a per-user plaintext location to include in any data-handling policy; (b) a saved password shorter than 4 characters is masked only when it forms the whole message, to avoid garbling every log line; (c) because the root logger now has a handler, Python's `logging.lastResort` no longer prints warnings to stderr in dev (source) runs; they go to `suite.log` instead. The windowed exe has no console, so nothing changes there. App-owned logs: see section 3. |
| S-29 | Suite | Low | Python's cyclic garbage collector runs on whichever thread happens to allocate. If it frees a Qt object on a worker thread (a sign-in, scrape or Home refresh thread), the process crashes with an access violation. The crash depends on timing, and the test run hit it. | (new suite code; inherent to PySide6 with worker threads) | **Fixed (this task).** `reporting_suite/shell/gc_guard.py` turns automatic GC off at startup. A GUI-thread timer runs every 500 ms and collects the highest generation over its threshold, so cyclic collection only ever happens on the GUI thread. Reference counting is unchanged. | Low. Memory held in cycles is freed up to 500 ms later than before. |

---

## 3. App-owned log files

The apps' own logs stay where they always were.

- **Incident run log** (`<output>/logs/run-*.log`, `apps/incident_scraper/runlog.py`).
  It cannot contain a password. Sign-in is done by the suite's session broker, and
  the Incident code never logs a credential. Its records also reach the suite log
  (masked). It does contain incident titles, which are customer data; that is
  covered by S-16.
- **rmx `resource-matrix.log`** (`apps/rmx/gui/__main__.py`). This log is written only
  when rmx is started on its own, not inside the suite. It records start-up steps and
  uncaught exception tracebacks. A sign-in failure message could end up in it.
  Playwright's `fill` errors name the selector, not the typed value, so a password
  is not expected to appear, though this cannot be guaranteed. Not changed. Flagged for awareness.

---

## 4. HTTPS probe of the Reports portal

Command (run once, 2026-10-13):
`.venv/Scripts/python -c "import urllib.request,ssl; print(urllib.request.urlopen('https://reports.contoso.example', timeout=10).status)"`

Result, verbatim:

```
urllib.error.URLError: <urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate (_ssl.c:1010)>
```

- HTTP status: none. The TLS handshake was refused before any HTTP exchange.
- Certificate: **did not validate** against Python's default trust store (issuer chain incomplete or unknown).
- Redirect: none observed (no response was received).
- The network was reachable (the server answered the TLS handshake). This is a
  certificate-chain result, not a network or sandbox failure. The failure could mean
  the server is missing an intermediate certificate, or that the chain leads to a
  private CA that Python's store does not include. Chromium uses the Windows store
  and may behave differently, which is not tested here.
- **Default not switched.** Section 1, item 1 gives the recommendation.

---

## 5. Code audit (grep)

| Command | Hits in `apps/`, `reporting_suite/` | Disposition |
|---------|-------------------------------|-------------|
| `git grep -nE "(password\|secret\|token)\s*=\s*['\"][^'\"]+" -- apps reporting_suite` | none | No literal secrets in code. |
| `git grep -n "verify=False\|ignore_https_errors\|shell=True\|eval(\|exec("` | `ignore_https_errors`: only in a test asserting its absence (`tests/suite/test_adapter_incident.py:48`) and in docs. `exec(`: Qt `QDialog.exec()` / `QApplication.exec()` (event loops, not code execution) and `tests/apps/downloader/test_build_spec.py:111`, which executes the repo's own build spec in a test. | Justified. There is no `eval`, `shell=True` or `verify=False` anywhere. |
| `git grep -n "subprocess\|os.system\|startfile\|pickle\|yaml.load\|verify=False\|http://" -- apps reporting_suite` | `subprocess` and `pickle`: comments only (`apps/rmx/portal/browser.py:9,66`, `apps/wtr/portal/browser.py:56`, `apps/wtr/store/last_run.py:4`). `os.startfile`: `apps/incident_scraper/gui/main_window.py:69`, which is called only with the app's own fixed output files (`report.html`, `incidents.xlsx`) or folder resolved by `gui/lastreport.py`. `http://`: `reporting_suite/settings/store.py:7` (Reports default, S-01) and `apps/report_downloader/qt/panel.py:48` (a placeholder used only to validate form fields, never navigated). | Justified, except `http://` default, which is tracked as S-01. |

---

## 6. Remediation status

| Status | IDs |
|--------|-----|
| Fixed in the suite (earlier tasks) | S-02, S-04, S-05, S-06, S-07, S-08, S-09, S-10 (suite Settings and RD), S-11, S-12, S-13, S-14 |
| Fixed in this task | S-03 (redaction), S-28 (redacting suite log), S-29 (GC on the GUI thread), bundle-content guard (supports S-15, S-17, S-22, S-24) |
| Open: needs a decision | S-01 (HTTPS for Reports: confirm certificate, then switch), S-26 (code-signing certificate) |
| Open: action outside the code | S-15 (move original project data out of OneDrive), S-16 and S-17 (output and key location), S-22 and S-23 (dev scripts and settings) |
| Accepted / kept (functional) | S-18, S-19, S-21, S-24, S-25, S-27, S-10 residual (per-app option files), S-20 (recommended with HTTPS) |
