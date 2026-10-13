"""Dev-only live spike with windows instead of console input.

Asks for the support-portal sign-in (saved to Windows Credential Manager only),
signs in once with the branded 2FA dialog, then checks that a SECOND browser
context seeded with that session reaches portal pages without signing in again.
Prints counts and page paths only — never cookie, storage or password values.
"""
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "apps")]

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox,  # noqa: E402
                               QFormLayout, QLineEdit, QMessageBox)

from reporting_suite.auth import portals, state  # noqa: E402
from reporting_suite.auth.code_prompt import GuiCodeProvider  # noqa: E402
from reporting_suite.settings import secrets, store  # noqa: E402
from reporting_suite.shell import theme  # noqa: E402

PATHS = ("/timeledger/incidents", "/reports/custom", "/admin/users", "/timeledger/holidays")


def ask_credentials() -> bool:
    d = store.load()
    dlg = QDialog()
    dlg.setWindowTitle("Support portal sign-in (live test)")
    form = QFormLayout(dlg)
    user = QLineEdit(d.get("support_username", ""))
    pw = QLineEdit(); pw.setEchoMode(QLineEdit.Password)
    form.addRow("Username", user)
    form.addRow("Password", pw)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dlg.accept); buttons.rejected.connect(dlg.reject)
    form.addRow(buttons)
    dlg.resize(420, 140)
    if dlg.exec() != QDialog.Accepted or not user.text().strip() or not pw.text():
        return False
    d["support_username"] = user.text().strip()
    store.save(d)
    ok = secrets.save_password("support", d["support_username"], pw.text())
    print("Credential Manager save:", "Saved." if ok else "FAILED", flush=True)
    return ok


class Done(QObject):
    finished = Signal(str)


def probe(sign_in, done: Done) -> None:
    try:
        s = sign_in()
        cookies = s.get("cookies", [])
        print("cookies:", len(cookies), "| tradedesk cookies:",
              sum(1 for c in cookies if "tradedesk" in c.get("domain", "")), flush=True)
        print("localStorage key counts:",
              [(o["origin"], len(o.get("localStorage", []))) for o in s.get("origins", [])], flush=True)
        from playwright.sync_api import sync_playwright
        base = store.load()["support_url"]
        failed = []
        with sync_playwright() as pw:
            b = pw.chromium.launch(headless=True)
            try:
                c = b.new_context(); state.apply_sync(c, s); p = c.new_page()
                for path in PATHS:
                    try:
                        p.goto(base + path, wait_until="domcontentloaded"); p.wait_for_timeout(3000)
                        out = "/login" in p.url or "/2fa" in p.url
                        print(path, "->", "SIGN-IN PAGE" if out else "ok", flush=True)
                        if out:
                            failed.append(path)
                    except Exception as e:
                        print(path, "-> error:", e.__class__.__name__, flush=True); failed.append(path)
                print("sessionStorage keys (reuse context):",
                      p.evaluate("Object.keys(sessionStorage).length"), flush=True)
            finally:
                b.close()
        result = "RESULT: REUSE WORKS" if not failed else "RESULT: REUSE FAILED on " + ", ".join(failed)
    except Exception as e:
        result = f"RESULT: ERROR {e.__class__.__name__}: {e}"
    print(result, flush=True)
    done.finished.emit(result)


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    theme.apply(app)
    if not ask_credentials():
        print("RESULT: cancelled before sign-in", flush=True)
        return 1
    provider = GuiCodeProvider()
    done = Done()
    done.finished.connect(lambda r: (QMessageBox.information(None, "Live test", r), app.quit()))
    threading.Thread(target=probe, args=(portals.support_sign_in(provider), done), daemon=True).start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
