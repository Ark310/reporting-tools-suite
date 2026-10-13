# Spike: support-portal session reuse (Task 6)

Date: 2026-10-13. Run by the user with one live 2FA code via `scripts/spike_session_reuse_gui.py`.

- Sign-in captured: 1 cookie (tradedesk domain), 5 localStorage keys on https://portal.contoso.example.
- A second, fresh browser context seeded with that state (cookies + localStorage init script) reached
  `/timeledger/incidents`, `/reports/custom`, `/admin/users`, `/timeledger/holidays` — all **ok**, no sign-in page.
- sessionStorage in the reuse context: 1 key (created by the app itself; not needed for reuse).

**Result: REUSE WORKS.** The spec §6 feasibility gate passes; no sessionStorage capture needed.

Note: `!`-prefixed console scripts cannot take typed input in this environment, so live steps use small GUI prompts.
