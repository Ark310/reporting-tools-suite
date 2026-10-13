"""Dev-only live spike: does the support portal accept reused storage_state?

Never bundled. Signs in once (2FA code is typed at the console), then opens a
second fresh browser context, applies the captured state and visits pages.
Prints counts only, never cookie or storage values.
"""
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]),
                str(Path(__file__).resolve().parents[1] / "apps")]

from playwright.sync_api import sync_playwright  # noqa: E402
from reporting_suite.auth import portals, state  # noqa: E402
from reporting_suite.settings import store  # noqa: E402

PATHS = ("/timeledger/incidents", "/reports/custom", "/admin/users", "/timeledger/holidays")


def _is_sign_in(url: str) -> bool:
    return "/login" in url or "/2fa" in url


def main() -> None:
    provider = lambda attempt, reason="": input(f"2FA code (attempt {attempt}) {reason}: ")  # noqa: E731
    s = portals.support_sign_in(provider)()

    cookies = s.get("cookies", [])
    fx_cookies = sum(1 for c in cookies if "tradedesk" in c.get("domain", ""))
    local_counts = [(o["origin"], len(o.get("localStorage", []))) for o in s.get("origins", [])]
    print("cookies:", len(cookies), "| cookies with 'tradedesk' domain:", fx_cookies)
    print("localStorage key counts per origin:", local_counts)
    print("sessionStorage: not captured by storage_state(); the sign-in context is closed,"
          " so its sessionStorage count is unavailable.")

    base = store.load()["support_url"]
    results: dict[str, bool] = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        try:
            c = b.new_context()
            state.apply_sync(c, s)
            p = c.new_page()
            for path in PATHS:
                try:
                    p.goto(base + path, wait_until="domcontentloaded")
                    p.wait_for_timeout(3000)
                    signed_out = _is_sign_in(p.url)
                    print(path, "->", p.url, "SIGN-IN PAGE" if signed_out else "ok")
                    results[path] = not signed_out
                except Exception as e:  # report and keep going through the other paths
                    print(path, "-> error:", e.__class__.__name__)
                    results[path] = False
            print("sessionStorage keys (reuse context):", p.evaluate("Object.keys(sessionStorage).length"))
        finally:
            b.close()

    failed = [path for path, ok in results.items() if not ok]
    if not failed:
        print("RESULT: REUSE WORKS")
    else:
        print("RESULT: REUSE FAILED on " + ", ".join(failed))


if __name__ == "__main__":
    main()
