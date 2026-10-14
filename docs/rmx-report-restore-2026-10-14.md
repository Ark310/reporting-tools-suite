# Restore: "Resource Matrix monthly v2 (fast)" custom report (Task 19)

Date: 2026-10-14. Run by the user (one live 2FA code per attempt) with `scripts/restore_rmx_report.py --save`.

- Source SQL: `Projects to Compile/resource-matrix/Resource Matrix monthly v2 (fast).txt`
  (385 lines; identical to `sql/corrected-copy2.sql` apart from CRLF).
- Pre-check: report list search found **0** matching rows — the report was missing.
- Form filled: Description = `Resource Matrix monthly v2 (fast)`, SQL Query = 20,201 characters.
- Saved via the form's **Create** button (user explicitly asked for the helper to save).
- Verification: report list search now finds **1** row naming the report.

Notes: the portal now captions the report-name field "Description *" and the save button "Create";
the original `create_report.py` targeted "name" and left saving to a person, so the suite helper
adapts those two selectors without modifying the original script.
