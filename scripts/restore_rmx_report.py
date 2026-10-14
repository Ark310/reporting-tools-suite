"""Dev-only, one-time: restore the deleted "Resource Matrix monthly v2 (fast)" custom report.

Signs in once (2FA via the suite's dialog), opens a VISIBLE browser on Reports ->
Custom Reports, checks whether the report already exists, and if it does not,
fills the New Report form (name + SQL) using the original project's proven
create_report.py form logic. It NEVER clicks Save — the user reviews the form in
the browser window and presses Save themselves. Never bundled.
"""
import importlib.util
import sys
import threading
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "apps")]
RMX_ORIG = ROOT.parent / "Projects to Compile" / "resource-matrix"
SQL_FILE = RMX_ORIG / "Resource Matrix monthly v2 (fast).txt"
NAME = "Resource Matrix monthly v2 (fast)"

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from reporting_suite.auth import portals, state  # noqa: E402
from reporting_suite.auth.code_prompt import GuiCodeProvider  # noqa: E402
from reporting_suite.settings import store  # noqa: E402
from reporting_suite.shell import theme  # noqa: E402


def _form_js() -> str:
    spec = importlib.util.spec_from_file_location("rmx_create_report", RMX_ORIG / "scripts" / "create_report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # The portal now captions the report's name field "Description *" (the
    # report list search matches it). Target that caption instead of "name".
    js = mod.JS.replace("named(i, 'name')",
                        "captionOf(i).toLowerCase().replace(/[\\s*]+$/, '') === 'description'")
    assert js != mod.JS, "create_report.py form logic changed; review before use"
    return js


class Bridge(QObject):
    say = Signal(str, str)


def work(sign_in, bridge: Bridge, release: threading.Event) -> None:
    from playwright.sync_api import sync_playwright
    from rmx.portal.scrape import LIST_MATCHING_ROWS, REPORTS_PATH, SEARCH_FOR_REPORT
    try:
        sql = SQL_FILE.read_text(encoding="utf-8")
        s = sign_in()
        base = store.load()["support_url"].rstrip("/")
        with sync_playwright() as pw:
            b = pw.chromium.launch(headless=False, args=["--start-maximized"])
            try:
                c = b.new_context(no_viewport=True)
                state.apply_sync(c, s)
                p = c.new_page()
                p.goto(base + REPORTS_PATH, wait_until="domcontentloaded")
                p.wait_for_timeout(4000)
                p.evaluate(SEARCH_FOR_REPORT, NAME)
                p.wait_for_timeout(2500)
                listed = p.evaluate(LIST_MATCHING_ROWS)
                named = NAME.casefold() in (listed.get("first") or "").casefold()
                print("search rows:", listed.get("count"), "| first row names it:", named, flush=True)
                if listed.get("count") and named:
                    bridge.say.emit("Report already exists",
                                    f"A report named “{NAME}” is already on the portal "
                                    f"({listed.get('count')} matching row(s)). Nothing was filled in.\n\n"
                                    "If only its SQL was blanked, tell Claude and it will use the edit path instead.\n\n"
                                    "Click OK to close the browser.")
                    release.wait()
                    return
                # Clear the search so the New Report button is the page's own.
                p.goto(base + REPORTS_PATH, wait_until="domcontentloaded")
                p.wait_for_timeout(4000)
                import json
                result = p.evaluate(f"({_form_js()})({json.dumps({'sql': sql, 'name': NAME})})")
                print("form result:", {k: v for k, v in (result or {}).items() if k != 'saveButtons'}, flush=True)
                if result.get("error"):
                    bridge.say.emit("Could not fill the form", f"{result['error']}\n\nNothing was saved. Click OK to close.")
                    release.wait()
                    return
                lines = sql.replace("\r", "").split("\n")
                if "--save" in sys.argv:
                    # User explicitly asked (2026-10-14) for the helper to press Save.
                    print("form buttons:", result.get("saveButtons"), flush=True)
                    clicked = p.evaluate("""() => {
                      const norm = s => (s || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                      const ok = ['save', 'save report', 'create', 'create report', 'submit', 'add report', 'save changes'];
                      const all = Array.from(document.querySelectorAll('button, input[type=submit]'))
                        .filter(x => x.offsetParent !== null);
                      const b = all.filter(x => ok.includes(norm(x.innerText || x.value)));
                      if (b.length !== 1) return 'found ' + b.length + ' save-type buttons; visible: '
                        + JSON.stringify(all.map(x => norm(x.innerText || x.value)).filter(Boolean));
                      const label = norm(b[0].innerText || b[0].value);
                      b[0].click(); return 'clicked "' + label + '"';
                    }""")
                    print("save:", clicked, flush=True)
                    p.wait_for_timeout(5000)
                    p.goto(base + REPORTS_PATH, wait_until="domcontentloaded")
                    p.wait_for_timeout(4000)
                    p.evaluate(SEARCH_FOR_REPORT, NAME)
                    p.wait_for_timeout(2500)
                    after = p.evaluate(LIST_MATCHING_ROWS)
                    ok = bool(after.get("count")) and NAME.casefold() in (after.get("first") or "").casefold()
                    print("verify rows:", after.get("count"), "| names it:", ok, flush=True)
                    bridge.say.emit(
                        "Saved ✔" if ok else "Save not confirmed",
                        (f"“{NAME}” is now on the portal ({after.get('count')} matching row).\n\n"
                         if ok else f"Save step: {clicked}. The report was not found afterwards.\n\n")
                        + "Click OK to close the browser.")
                    release.wait()
                    return
                bridge.say.emit(
                    "Review, then press Save in the browser",
                    f"The New Report form is filled in the browser window — NOT saved.\n\n"
                    f"Name: {result.get('nameSet')}\n"
                    f"SQL: {result.get('filledSql'):,} characters, {len(lines)} lines\n"
                    f"   (in the box labelled “{result.get('sqlBoxCaption')}”)\n\n"
                    f"First lines:\n" + "\n".join(lines[:5]) + "\n...\nLast lines:\n" + "\n".join(lines[-5:]) +
                    "\n\nIf it looks right, press the portal's Save button in the browser window yourself.\n"
                    "Click OK here only AFTER you have saved (or decided not to) — OK closes the browser.")
                release.wait()
                print("user closed the dialog; browser closing", flush=True)
            finally:
                b.close()
    except Exception as e:
        print("ERROR:", type(e).__name__, str(e)[:300], flush=True)
        bridge.say.emit("Error", f"{type(e).__name__}: {str(e)[:300]}\n\nNothing was saved.")
        release.wait()


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    theme.apply(app)
    bridge = Bridge()
    release = threading.Event()

    def show(title, text):
        QMessageBox.information(None, title, text)
        release.set()
        app.quit()

    bridge.say.connect(show)
    provider = GuiCodeProvider()
    t = threading.Thread(target=work, args=(portals.support_sign_in(provider), bridge, release), daemon=False)
    t.start()
    rc = app.exec()
    release.set()
    t.join(timeout=60)
    return rc


if __name__ == "__main__":
    sys.exit(main())
