# Live end-to-end smoke test (Task 18) — 2026-10-14/15

Run with `scripts/smoke_e2e.py` (dev-only) through the suite's shared sign-in; outputs written to a temp
folder and deleted. Counts only — no names or values recorded here.

| App | Result | Evidence |
|---|---|---|
| Resource Matrix | PASS | restored "Resource Matrix monthly v2 (fast)" + Time Ledger Review (YTD) exported; holidays 52, leave 1136, users 75; 825 employee rows, 0 problems |
| Weekly Time Ledger | PASS | last complete week xlsx + pdf written; credit row present |
| Incident Reports | PASS | 357 discovered, 0 failed (new 12 / updated 32 / unchanged 313); xlsx + html built; credit present (HTML-escaped) |
| Report Downloader | PASS | one client, Total Effort: pdf + xlsx; confirmed working by the user in the app |
| Shared sign-in | PASS | exactly 1 two-factor prompt per session |

## Portal changes found and fixed during the live run
1. **Leave dates** now arrive as `YYYY-MM-DD`; WTR only read `M/D/YYYY` and skipped them (absence under-counted). Fixed in the suite only (user-approved) — `8fc3c0d`.
2. **Incident detail deep links** now redirect to `/unauthorized`; in-app navigation still works. Scraper now opens each incident from the loaded list with a composite (Portal ID + created date + client) match guard — `5953ede`, `af4ca8b`.
3. **Empty incident fault table** now renders a "No detail rows… Add New" message row that was read as a real fault (would inflate fault/troublemaker metrics) and crashed the Excel change-log sheet. Treated as the old blank placeholder; non-scalar cells stringified — `1903176`.

The original standalone apps were not modified and are affected by 1–3.
